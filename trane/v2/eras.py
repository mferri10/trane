"""The eras of jazz (trane-a120): one home per record, and a filer that files a record or founds an era.

An era is a stretch of the history: a name, two years, a scope that says what belongs and what does not. It is no tag:
the legacy eras (`content/eras.yaml`, the `era:*` tags) stay as they are, and an era here names the tags it stands for.
Every record has one home (`era_records`, the record is the key). The names that critics use beside the home are no part
of it: the bundle shows them (`also`).

The filer is one call of the `curator` of `trane.v2.provider`. It reads the pack of one record (`pack`, `view`): the
facts, the names that critics give it, the claims of the books, its kept connections with their homes, every era with its
scope and its records. It answers with an era and a reason, or with a new era. `problems` is the check of that answer.
A critic's name is a hint, never a vote (Marco, pre-brief 2026-12-27): the home can stand against it, and the reason says why.

A new era may move older records (Marco, `op2` of trane-p11): each move keeps the home before it, its own reason and the
day. A home that Marco set (`filed_by` = marco) never moves, and no move empties an era.

    uv run python -m trane.v2.eras list                                    the eras, their records, and the records with no home
    uv run python -m trane.v2.eras load                                    the first eras and homes (`eras_first.yaml`), once
    uv run python -m trane.v2.eras try <record> … --budget USD             what the filer would say; stores nothing
    uv run python -m trane.v2.eras file [<record> …] --budget USD          file the records with no home
    uv run python -m trane.v2.eras move <record> <era> --reason "…" [--by marco] [--memory]
"""

import argparse
import collections
import datetime
import json
import re
import sys
from pathlib import Path

from trane import content
from trane.v2 import claim_sets, ledger as ledger_mod, pack as pack_mod, provider, store, textcheck
from trane.v2.import_legacy import slug
from trane.v2.openai_batch import OutOfCredit

VERSION = "eras-1"
PROMPT = Path(__file__).with_name("eras_prompt.md")
FIRST = Path(__file__).with_name("eras_first.yaml")
LEDGER = store.DIR / "eras-ledger.jsonl"
EFFORT = "medium"
TIMEOUT = 600

MARCO, SESSION = "marco", "session"
FACTS = "facts"
REASON_WORDS = 40
SCOPE_WORDS = 60
WHY_WORDS = 60
SPAN_MOST = 40           # years of a new era
JAZZ_FROM = 1890
# What the pack shows of what the store holds.
NAMES_MOST = 16          # critics' names for the record: one per name and author
CLAIMS_MOST = 8          # claims of the books about the record
QUOTE_WORDS = 60         # the words of a critic around the name


class Taken(ValueError):
    """The store moved between the answer and the write: the era or the home is not free any more."""


def _today() -> str:
    return datetime.date.today().isoformat()


# ---------------------------------------------------------------- what the store holds

def stored(conn) -> list:
    """The eras by their years, each with its records by session date."""
    homes = collections.defaultdict(list)
    for r in conn.execute("SELECT h.*, r.title, r.artist, r.year, r.recorded_on FROM era_records h JOIN records r ON r.id = h.record "
                          "ORDER BY coalesce(r.recorded_on, r.year || '-12-31'), r.title"):
        homes[r["era"]].append(dict(r) | {"refs": json.loads(r["refs"])})
    return [dict(e) | {"tags": json.loads(e["tags"]), "founded": json.loads(e["founded"]), "records": homes[e["id"]]}
            for e in conn.execute("SELECT * FROM eras ORDER BY year_from, year_to, id")]


def homeless(conn) -> list:
    return [r[0] for r in conn.execute("SELECT id FROM records WHERE id NOT IN (SELECT record FROM era_records) "
                                       "ORDER BY coalesce(recorded_on, year || '-12-31'), id")]


# ---------------------------------------------------------------- the pack

def _around(quote: str, name: str, most: int = QUOTE_WORDS) -> str:
    """The words of a quote around the name: a stored quote can open with the menu of a web page."""
    words = claim_sets.readable(quote).split()
    if len(words) <= most:
        return " ".join(words)
    key = re.split(r"[\s-]", name.lower())[0]
    at = next((i for i, w in enumerate(words) if key in w.lower()), 0)
    a = max(0, min(at - most // 2, len(words) - most))
    return ("… " if a else "") + " ".join(words[a:a + most]) + (" …" if a + most < len(words) else "")


def pack(conn, rid: str) -> dict:
    """What the filer reads about one record. A present home of the record is left out, so a trial is a fair one."""
    refs: dict = {}
    names, claims, links = [], [], []

    seen = set()
    for g in conn.execute(
            "SELECT g.tag, g.track, g.named_by, g.dissent, t.name, q.id, q.quote, q.source, s.author, s.venue, s.year FROM taggings g "
            "JOIN tags t ON t.id = g.tag JOIN quotes q ON g.origin_ref = 'quote:' || q.id JOIN sources s ON s.id = q.source "
            "WHERE g.record = ? AND g.origin = 'quote' AND q.found = 1 AND t.type IN ('era', 'style') "
            "ORDER BY g.track IS NOT NULL, g.tag, q.id", (rid,)):
        key = (g["tag"], g["dissent"], (content._author_key(g["author"] or "") or g["source"]).lower())
        if key in seen or len(names) >= NAMES_MOST:
            continue
        seen.add(key)
        i = f"T{len(names) + 1}"
        track = conn.execute("SELECT title FROM tracks WHERE id = ?", (g["track"],)).fetchone() if g["track"] else None
        refs[i] = {"id": i, "ref": f"quote:{g['id']}", "tag": g["tag"], "name": g["name"], "track": track[0] if track else None,
                   "named_by": g["named_by"], "dissent": g["dissent"], "who": g["author"] or g["venue"] or g["source"], "year": g["year"],
                   "words": _around(g["quote"], g["name"])}
        names.append(i)

    for c in conn.execute("SELECT c.*, s.author, s.venue, s.year FROM claims c JOIN sources s ON s.id = c.source WHERE c.id = c.grp "
                          "AND (c.subject_record = ? OR c.object_record = ?) ORDER BY c.voices DESC, c.weight DESC, c.id LIMIT ?", (rid, rid, CLAIMS_MOST)):
        i = f"C{len(claims) + 1}"
        refs[i] = {"id": i, "ref": f"claim:{c['id']}", "who": c["speaker"] or c["author"] or c["venue"] or c["source"], "year": c["year"], "words": c["line"]}
        claims.append(i)

    all_eras = stored(conn)
    home = {h["record"]: e for e in all_eras for h in e["records"]}
    titles = {r["id"]: r for r in conn.execute("SELECT id, title, artist, year FROM records")}
    heads = {(t["a"], t["b"]): t["head"] for t in conn.execute("SELECT a, b, head FROM texts WHERE kind = 'connection'")}
    # Its own lists first; then the records that keep it in theirs.
    rows = conn.execute("SELECT other, list FROM curated WHERE record = ? ORDER BY list, position", (rid,)).fetchall()
    rows += conn.execute("SELECT record AS other, list FROM curated WHERE other = ? AND record NOT IN (SELECT other FROM curated WHERE record = ?) "
                         "ORDER BY list, record", (rid, rid)).fetchall()
    for k in rows:
        if k["other"] not in titles:
            continue
        o, e, i = titles[k["other"]], home.get(k["other"]), f"K{len(links) + 1}"
        refs[i] = {"id": i, "ref": f"record:{k['other']}", "list": k["list"], "title": o["title"], "artist": o["artist"], "year": o["year"],
                   "era": e["id"] if e else None, "head": heads.get(tuple(sorted((rid, k["other"])))) or ""}
        links.append(i)

    return {"version": VERSION, "record": rid, "facts": pack_mod.facts(conn, rid), "names": names, "claims": claims, "links": links, "refs": refs,
            "eras": [{k: e[k] for k in ("id", "name", "year_from", "year_to", "scope", "tags")} |
                     {"records": [{k: h[k] for k in ("record", "title", "artist", "year", "filed_by")} for h in e["records"] if h["record"] != rid]}
                     for e in all_eras],
            "tags": [dict(t) for t in conn.execute("SELECT id, name FROM tags WHERE type IN ('era', 'style') ORDER BY id")]}


def _facts_lines(f: dict) -> list:
    out = [f"{f['title']} — {f['artist']} ({f['year'] or 'n.d.'}) [{f['id']}]",
           f"  Recorded: {f['recorded'] or f['recorded_on'] or 'unknown'}. Label: {f['label'] or 'unknown'}."]
    out.append("  Players: " + ("; ".join(p["name"] + (f" ({'; '.join(p['roles'][:2])})" if p["roles"] else "") for p in f["players"][:16]) or "the store holds none"))
    titles = [f"“{t['title']}”" for t in f["tracks"]]
    out.append("  Tracks: " + "; ".join(titles[:14]) + (f" and {len(titles) - 14} more" if len(titles) > 14 else ""))
    return out


def view(p: dict) -> str:
    """The pack as text: what the filer reads."""
    refs = p["refs"]
    by = lambda r: f"{r['who']}, {r['year'] or 'n.d.'}"  # noqa: E731
    out = ["THE RECORD", *_facts_lines(p["facts"]), "", "WHAT CRITICS CALL IT"]
    for i in p["names"]:
        r = refs[i]
        does = "refuses the name" if r["dissent"] else "says"
        out.append(f"[{i}] {by(r)} {does} {r['name']}" + (f", of the track “{r['track']}” only" if r["track"] else "") +
                   (" (the artist speaks)" if r["named_by"] == "artist" else "") + f": “{r['words']}”")
    if not p["names"]:
        out.append("(no stored critic gives it the name of an era or a style)")
    out += ["", "CLAIMS OF THE BOOKS ABOUT IT", *([f"[{i}] {by(refs[i])}: {refs[i]['words']}" for i in p["claims"]] or ["(none)"])]
    out += ["", "ITS KEPT CONNECTIONS"]
    for i in p["links"]:
        r = refs[i]
        out.append(f"[{i}] {r['list']}: {r['title']} — {r['artist']} ({r['year'] or 'n.d.'}), era {r['era'] or 'none yet'}" + (f" — {r['head']}" if r["head"] else ""))
    if not p["links"]:
        out.append("(none)")
    out += ["", f"THE ERAS ({len(p['eras'])})"]
    for e in p["eras"]:
        out += ["", f"=== {e['id']}: {e['name']}, {e['year_from']} to {e['year_to']}", f"  Scope: {e['scope']}",
                "  Its tags: " + (", ".join(e["tags"]) or "none")]
        out += [f"  [{r['record']}] {r['title']} — {r['artist']} ({r['year'] or 'n.d.'})" + (" FIXED" if r["filed_by"] == MARCO else "") for r in e["records"]]
    out += ["", "THE TAGS", ", ".join(f"{t['id']} ({t['name']})" for t in p["tags"])]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- the check of an answer

def corpus(p: dict) -> textcheck.Corpus:
    """Every word the pack holds: what a reason with no memory may name."""
    texts = pack_mod.facts_corpus(p["facts"])
    for r in p["refs"].values():
        texts += [str(r.get(k) or "") for k in ("name", "track", "who", "year", "words", "title", "artist", "head")]
    for e in p["eras"]:
        texts += [e["name"], e["scope"], str(e["year_from"]), str(e["year_to"])]
        for r in e["records"]:
            texts += [r["title"], r["artist"], str(r["year"] or "")]
    return textcheck.Corpus(texts + [t["name"] for t in p["tags"]])


def _strange(text: str, held: textcheck.Corpus) -> list:
    return [w for kind, w in textcheck.held(text.replace("’", "'"), held) if kind == "number" or w.lower() not in held.lower]


def _year(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and JAZZ_FROM <= v <= datetime.date.today().year


def _line(text, where: str, most: int) -> list:
    if not isinstance(text, str) or not text.strip():
        return [f"{where} is empty"]
    n, bad = textcheck.words(text), []
    if "\n" in text.strip():
        bad.append(f"{where} is more than one line")
    if n > most:
        bad.append(f"{where} has {n} words; the most is {most}")
    if re.search(r"\[?\b[TCK]\d+\b\]?", text):
        bad.append(f"{where} holds the id of a ref: use `refs`")
    return bad


def problems(p: dict, answer: dict) -> list:
    """What code refuses in an answer of the filer. Each line names one miss."""
    if not isinstance(answer, dict) or ("era" in answer) == ("new" in answer):
        return ["the answer names one present era (`era`) or one new era (`new`), never both and never none"]
    eras = {e["id"]: e for e in p["eras"]}
    held, bad = corpus(p), _line(answer.get("reason"), "the reason", REASON_WORDS)

    def memory(x: dict, where: str) -> None:
        if not isinstance(x.get("memory"), bool):
            bad.append(f"{where}: `memory` is true or false")
        elif not x["memory"] and isinstance(x.get("reason"), str):
            strange = _strange(x["reason"], held)
            if strange:
                bad.append(f"{where} names what the pack does not hold ({', '.join(strange)}): take it out, or set `memory` to true")

    memory(answer, "the reason")
    refs = answer.get("refs")
    if not isinstance(refs, list) or any(not isinstance(r, str) for r in refs):
        bad.append("`refs` is a list of ref ids")
    else:
        bad += [f"no ref {r} in the pack" for r in refs if r != FACTS and r not in p["refs"]]
        if not refs and answer.get("memory") is False:
            bad.append("a reason with no ref rests on memory: name its refs, or set `memory` to true")

    if "era" in answer:
        if answer["era"] not in eras:
            bad.append(f"no era {answer['era']!r}: one of {', '.join(eras) or 'none, so found one'}")
        return bad

    new = answer["new"]
    if not isinstance(new, dict):
        return bad + ["`new` is an object with name, from, to, scope and tags"]
    name = new.get("name")
    if not isinstance(name, str) or not re.search(r"[^\W\d_]", name) or textcheck.words(name) > 8:
        bad.append("the new era needs a name of 1 to 8 words")
    else:
        if slug(name) in eras or slug(name) in {slug(e["name"]) for e in eras.values()}:
            bad.append(f"an era has the name {name!r} already")
    bad += _line(new.get("scope"), "the scope", SCOPE_WORDS)
    known = {t["id"] for t in p["tags"]}
    if not isinstance(new.get("tags"), list):
        bad.append("`tags` of the new era is a list")
    else:
        bad += [f"no era or style tag {t!r}" for t in new["tags"] if t not in known]
    span = new.get("from"), new.get("to")
    sane = all(_year(y) for y in span) and span[0] <= span[1] <= span[0] + SPAN_MOST
    year = p["facts"]["year"]
    if not sane:
        bad.append(f"the years of the new era are two whole years from {JAZZ_FROM} to today, {SPAN_MOST} years apart at most")
    elif year and not span[0] <= year <= span[1]:
        bad.append(f"the record is of {year}, outside the new era {span[0]} to {span[1]}")

    near = answer.get("nearest")
    near = near if isinstance(near, list) and all(isinstance(n, dict) for n in near) else []
    need = min(2, len(eras))
    if len({n.get("era") for n in near} & set(eras)) != need or len(near) != need:
        bad.append(f"`nearest` names the {need} present eras that come nearest, each once, and why each does not fit")
    for n in near:
        bad += _line(n.get("why"), f"the word on the nearest era {n.get('era')}", WHY_WORDS)
    around = [i for i, e in eras.items() if year and e["year_from"] <= year <= e["year_to"]]
    if around and near and not {n.get("era") for n in near} & set(around):
        bad.append(f"`nearest` leaves out every era of the year {year}: {', '.join(around)}")

    moves = answer.get("moves", [])
    if not isinstance(moves, list) or any(not isinstance(m, dict) for m in moves):
        return bad + ["`moves` is a list of objects"]
    where = {r["record"]: (e, r) for e in eras.values() for r in e["records"]}
    left = collections.Counter({i: len(e["records"]) for i, e in eras.items()})
    done = set()
    for m in moves:
        rid = m.get("record")
        if rid not in where or rid in done:
            bad.append(f"move {rid!r}: " + ("it stands twice" if rid in done else "no record with a home has this id"))
            continue
        done.add(rid)
        e, r = where[rid]
        left[e["id"]] -= 1
        if r["filed_by"] == MARCO:
            bad.append(f"move {rid}: its home is FIXED")
        if sane and r["year"] and not span[0] <= r["year"] <= span[1]:
            bad.append(f"move {rid}: the record is of {r['year']}, outside the new era")
        bad += _line(m.get("reason"), f"the reason of the move {rid}", REASON_WORDS)
        memory(m, f"the reason of the move {rid}")
    bad += [f"the moves leave the era {i} with no record" for i, n in left.items() if n == 0 and eras[i]["records"]]
    return bad


# ---------------------------------------------------------------- the filer

def messages(p: dict) -> list:
    return [{"role": "system", "content": PROMPT.read_text()}, {"role": "user", "content": view(p)}]


def ask(p: dict, *, model_id: str | None = None, effort: str = EFFORT, ledger: Path | None = None, chat=None, mark: dict | None = None) -> dict:
    """The answer of the filer on one pack: one call, the check, one more call that names the misses. An answer that
    still fails keeps `problems`; `apply` refuses it."""
    model_id = model_id or provider.model_of("curator")
    msgs, answer, bad = messages(p), {}, []
    for attempt in (1, 2):
        answer = ledger_mod.call(model_id, msgs, ledger=ledger, what="eras", record=p["record"], effort=effort, timeout=TIMEOUT, chat=chat,
                                 attempt=attempt, **(mark or {}))
        bad = problems(p, answer)
        if not bad:
            break
        msgs = msgs + [{"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)},
                       {"role": "user", "content": "Code refused this answer. Each line names one miss:\n" + "\n".join(f"- {b}" for b in bad) +
                        "\n\nSend the whole answer again in the same JSON shape. Keep what was right."}]
    return answer | {"made_by": model_id, "problems": bad}


def set_home(conn, record: str, era: str, reason: str, refs: list, memory: bool, by: str, day: str | None = None) -> str | None:
    """One home, written. A record that has another home moves: the row keeps the home before. Returns that home."""
    old = conn.execute("SELECT era, moved_from FROM era_records WHERE record = ?", (record,)).fetchone()
    before = None if old is None else old["era"] if old["era"] != era else old["moved_from"]
    conn.execute("INSERT INTO era_records (record, era, reason, refs, memory, filed_by, filed_on, moved_from) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                 "ON CONFLICT(record) DO UPDATE SET era = excluded.era, reason = excluded.reason, refs = excluded.refs, memory = excluded.memory, "
                 "filed_by = excluded.filed_by, filed_on = excluded.filed_on, moved_from = excluded.moved_from",
                 (record, era, reason.strip(), json.dumps(refs), int(memory), by, day or _today(), before))
    return before


def apply(conn, p: dict, answer: dict, by: str | None = None) -> dict:
    """Store an answer that passed the check: the home of the record, and with a new era its row and its moves. Runs inside
    the writer of the caller. Returns {era, founded, moved}."""
    bad = answer.get("problems") or problems(p, answer)
    if bad:
        raise ValueError("; ".join(bad))
    rid, by, day = p["record"], by or answer.get("made_by") or SESSION, _today()
    if conn.execute("SELECT 1 FROM era_records WHERE record = ?", (rid,)).fetchone():
        raise Taken(f"{rid} has a home already")
    refs = [r if r == FACTS else p["refs"][r]["ref"] for r in dict.fromkeys(answer["refs"])]
    era, moved = answer.get("era"), []
    if era is None:
        new = answer["new"]
        era = slug(new["name"])
        if conn.execute("SELECT 1 FROM eras WHERE id = ? OR name = ?", (era, new["name"].strip())).fetchone():
            raise Taken(f"the era {era} exists already")
        conn.execute("INSERT INTO eras (id, name, year_from, year_to, scope, tags, founded, made_by, made_on, changed_on) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (era, new["name"].strip(), new["from"], new["to"], new["scope"].strip(), json.dumps(new["tags"]),
                      json.dumps({"record": rid, "reason": answer["reason"], "nearest": [{"era": n["era"], "why": n["why"]} for n in answer["nearest"]]},
                                 ensure_ascii=False), by, day, day))
        for m in answer.get("moves") or []:
            set_home(conn, m["record"], era, m["reason"], [], m["memory"], by, day)
            moved.append(m["record"])
    elif not conn.execute("SELECT 1 FROM eras WHERE id = ?", (era,)).fetchone():
        raise Taken(f"the era {era} is gone")
    set_home(conn, rid, era, answer["reason"], refs, answer["memory"], by, day)
    return {"record": rid, "era": era, "founded": "new" in answer, "moved": moved}


def file(records: list | None = None, *, budget: float, least: float = 0.0, ledger: Path | None = None, db_path=None, chat=None,
         mark: dict | None = None, log=print) -> dict:
    """File the records with no home, one after the other: an era that one record founds stands in the pack of the next.
    A record that has a home stays there. A failure leaves its record with no home. The run stops when `budget` USD has
    less than `least` left."""
    ledger = ledger or LEDGER
    out = {"filed": [], "founded": [], "moved": [], "failed": [], "left": []}
    conn = store.reader(db_path)
    try:
        todo = [r for r in homeless(conn) if records is None or r in records]
        if records is not None:   # in the order asked
            todo.sort(key=records.index)
    finally:
        conn.close()
    start = _spent(ledger)
    for n, rid in enumerate(todo):
        if budget - (_spent(ledger) - start) < max(least, 0.0001):
            out["left"] = todo[n:]
            log(f"eras: the budget leaves no room for {len(todo) - n} more")
            break
        try:
            conn = store.reader(db_path)
            try:
                p = pack(conn, rid)
            finally:
                conn.close()
            answer = ask(p, ledger=ledger, chat=chat, mark=mark)
            if answer["problems"]:
                raise ValueError("; ".join(answer["problems"]))
            with store.writer(db_path) as wconn:
                got = apply(wconn, p, answer)
        except (ledger_mod.Pending, OutOfCredit):
            raise
        except Exception as e:  # noqa: BLE001  a record with no home is a small harm: the next run files it
            out["failed"].append({"record": rid, "why": f"{type(e).__name__}: {e}"[:300]})
            log(f"eras: {rid} has no home yet: {type(e).__name__}: {str(e)[:300]}")
            continue
        out["filed"].append({"record": rid, "era": got["era"]})
        log(f"eras: {rid} -> {got['era']}" + (" (a new era)" if got["founded"] else "") + f": {answer['reason']}")
        if got["founded"]:
            out["founded"].append(got["era"])
        for m in answer.get("moves") or [] if got["founded"] else []:
            out["moved"].append(m["record"])
            log(f"eras: {m['record']} moved to {got['era']}: {m['reason']}")
    return out


def _spent(ledger: Path) -> float:
    return sum(r.get("usd", 0.0) for r in ledger_mod.rows(ledger))


def move(conn, record: str, era: str, reason: str, by: str = SESSION, memory: bool = False) -> str | None:
    """Move a record by hand. Returns the home before."""
    if not conn.execute("SELECT 1 FROM records WHERE id = ?", (record,)).fetchone():
        raise ValueError(f"no record {record}")
    if not conn.execute("SELECT 1 FROM eras WHERE id = ?", (era,)).fetchone():
        raise ValueError(f"no era {era}")
    bad = _line(reason, "the reason", REASON_WORDS)
    if bad:
        raise ValueError("; ".join(bad))
    return set_home(conn, record, era, reason, [], memory, by)


# ---------------------------------------------------------------- the first eras

def load(conn, path: Path | None = None, day: str | None = None) -> dict:
    """The first eras and the first homes, from `eras_first.yaml`: once, into a store with no era. A record of the file that
    the store lacks is left out; a record of the store that the file lacks stays with no home, for the filer."""
    import yaml

    if conn.execute("SELECT 1 FROM eras").fetchone():
        raise ValueError("the store has eras already: the first load runs once")
    data = yaml.safe_load((path or FIRST).read_text())
    day = day or str(data["day"])
    known = {r[0] for r in conn.execute("SELECT id FROM tags WHERE type IN ('era', 'style')")}
    have = {r[0] for r in conn.execute("SELECT id FROM records")}
    skipped = []
    for e in data["eras"]:
        lost = [t for t in e["tags"] if t not in known]
        if lost:
            raise ValueError(f"era {e['id']}: no tag {', '.join(lost)}")
        conn.execute("INSERT INTO eras (id, name, year_from, year_to, scope, tags, made_by, made_on, changed_on) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (e["id"], e["name"], e["from"], e["to"], e["scope"].strip(), json.dumps(e["tags"]), SESSION, day, day))
        for rid, h in e["records"].items():
            if rid not in have:
                skipped.append(rid)
                continue
            if conn.execute("SELECT 1 FROM era_records WHERE record = ?", (rid,)).fetchone():
                raise ValueError(f"{rid} has two homes in the file")
            bad = _line(h["why"], f"the reason of {rid}", REASON_WORDS)
            if bad:
                raise ValueError("; ".join(bad))
            set_home(conn, rid, e["id"], h["why"], h.get("refs") or [], bool(h.get("memory")), SESSION, day)
    return {"eras": len(data["eras"]), "homes": conn.execute("SELECT count(*) FROM era_records").fetchone()[0], "skipped": skipped,
            "homeless": homeless(conn)}


# ---------------------------------------------------------------- the bundle and the check

def views(conn, also: dict, texts: dict | None = None) -> dict:
    """`eras.json`. `also`: record -> the names that critics use, `[{tag, name, sources, record}]`, from the build: the ones
    that the home does not stand for show beside it. `texts`: the text of each era (`era_texts.views`)."""
    tag_names = {t["id"]: t["name"] for t in conn.execute("SELECT id, name FROM tags WHERE type IN ('era', 'style')")}
    eras, homes = [], {}
    for e in stored(conn):
        eras.append({"id": e["id"], "name": e["name"], "from": e["year_from"], "to": e["year_to"], "scope": e["scope"],
                     "tags": [{"id": t, "name": tag_names.get(t, t)} for t in e["tags"]], "founded": e["founded"] or None,
                     "made_by": e["made_by"], "made_on": e["made_on"], "records": [h["record"] for h in e["records"]],
                     "text": (texts or {}).get(e["id"])})
        for h in e["records"]:
            homes[h["record"]] = {"era": e["id"], "reason": h["reason"], "refs": h["refs"], "memory": bool(h["memory"]), "filed_by": h["filed_by"],
                                  "filed_on": h["filed_on"], "moved_from": h["moved_from"],
                                  "also": [x for x in also.get(h["record"], []) if x["tag"] not in e["tags"]]}
    return {"eras": eras, "records": homes, "unfiled": homeless(conn)}


def check(conn, refs) -> tuple[list, list]:
    """(problems, warnings) of the eras, for `trane.v2.check`. The table allows one home per record; the rest is here."""
    errs, warns = [], []
    known = {r[0] for r in conn.execute("SELECT id FROM tags WHERE type IN ('era', 'style')")}
    eras = {e["id"]: e for e in conn.execute("SELECT * FROM eras")}
    for e in eras.values():
        errs += [f"era {e['id']}: no era or style tag {t}" for t in json.loads(e["tags"]) if t not in known]
        if e["year_from"] > e["year_to"]:
            errs.append(f"era {e['id']}: its years run backwards")
    count = collections.Counter()
    for h in conn.execute("SELECT * FROM era_records"):
        count[h["record"]] += 1
        where = f"home of {h['record']}"
        if h["era"] not in eras:
            errs.append(f"{where}: no era {h['era']}")
        if h["record"] not in refs.records:
            errs.append(f"{where}: no such record")
        for r in json.loads(h["refs"]):
            why = None if r == FACTS else refs.problem(r)
            if why:   # the literature of a record can be read again: the home stands, its ground is gone
                warns.append(f"{where}: {r}: {why}")
    errs += [f"record {r}: {n} homes" for r, n in count.items() if n > 1]
    if eras:
        warns += [f"record {r}: no era" for r in homeless(conn)]
    return errs, warns


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, default=None)
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("list", help="the eras, their records, and the records with no home")
    sub.add_parser("load", help="the first eras and homes, once")
    for name, words in (("try", "what the filer would say; stores nothing"), ("file", "file the records with no home")):
        f = sub.add_parser(name, help=words)
        f.add_argument("records", nargs="+" if name == "try" else "*")
        f.add_argument("--budget", type=float, required=True, help="USD: no call starts once this run has spent it")
        f.add_argument("--ledger", type=Path, default=LEDGER)
    m = sub.add_parser("move", help="give a record another home")
    m.add_argument("record")
    m.add_argument("era")
    m.add_argument("--reason", required=True)
    m.add_argument("--by", choices=(SESSION, MARCO), default=SESSION, help="marco: his word; no ingest moves the record after it")
    m.add_argument("--memory", action="store_true", help="the reason rests on memory")
    args = ap.parse_args(argv)
    if args.do == "list":
        conn = store.reader(args.db)
        for e in stored(conn):
            print(f"{e['id']}: {e['name']}, {e['year_from']}–{e['year_to']}, {len(e['records'])} records")
            for h in e["records"]:
                print(f"  {h['record']} ({h['year']}){' [memory]' if h['memory'] else ''}{' from ' + h['moved_from'] if h['moved_from'] else ''}: {h['reason']}")
        print("no home: " + (", ".join(homeless(conn)) or "none"))
    elif args.do == "load":
        with store.writer(args.db) as conn:
            print(load(conn))
    elif args.do == "file":
        got = file(args.records or None, budget=args.budget, ledger=args.ledger, db_path=args.db)
        sys.exit(1 if got["failed"] else 0)
    elif args.do == "try":
        start = _spent(args.ledger)
        for rid in args.records:
            if _spent(args.ledger) - start >= args.budget:
                sys.exit(f"budget reached before {rid}")
            conn = store.reader(args.db)
            here = conn.execute("SELECT era FROM era_records WHERE record = ?", (rid,)).fetchone()
            answer = ask(pack(conn, rid), ledger=args.ledger)
            print(f"{rid}: home {here[0] if here else 'none'}\n{json.dumps(answer, ensure_ascii=False, indent=1)}")
        print(f"{_spent(args.ledger) - start:.3f} USD")
    elif args.do == "move":
        with store.writer(args.db) as conn:
            print(f"{args.record}: {move(conn, args.record, args.era, args.reason, args.by, args.memory) or 'no home'} -> {args.era}")


if __name__ == "__main__":
    main()
