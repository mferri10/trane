"""The claims of the literature, put together (trane-a107): which of them make the same point, how many independent voices
stand behind it, and which contradict each other. `trane.v2.claims` holds how a claim is read and checked.

Readers (subagents of a session) do the judging, code does the counting:

    sheets()   writes the claims as plain lists: one set of sheets by subject, one for the disputes between subjects
    docket()   writes the disputes that they found as one more sheet, for a last, stricter reader
    apply()    reads what the readers hand in, refuses a set that cannot be one, counts the voices, keeps the disputes

A voice is the person quoted, else the author of the text (`trane.v2.pack.family`): two books that quote the same
interview are one voice, and so are two books by one author.
"""

import collections
import json
import math
import re
import unicodedata

from trane import sources
from trane.v2 import store
from trane.v2.pack import family
from trane.v2.textcheck import COMMON, ordinary

SHEET = 900              # claims on one sheet: what one reader compares
FIRSTS = 3300            # lines on a sheet of firsts: more does not fit one reader (trane-a100)
DOCKET = "disputes"      # the last sheets, and what their readers hand in
TOP = 8                  # what the pane of a tag shows before a tap
WHOLE = set("off staff stuff riff cliff sniff stiff puff bluff buff cuff scoff fluff gruff whiff tariff sheriff".split())   # no half of a word
HEADS = ("first", "brought", "break", "from", "against")


def surname(name: str) -> str:
    ws = [w for w in sources.norm(name).split() if w not in ("jr", "sr", "ii", "iii")]
    return ws[-1] if ws else ""


def voice(c, catalogue: dict) -> str:
    return f"speaker:{sources.norm(c['speaker'])}" if c["speaker"] else family(c["source"], catalogue, {})


# ---------------- for the readers ----------------


def _line(c, catalogue: dict) -> str:
    s = catalogue.get(c["source"]) or {}
    who = c["speaker"] or s.get("author") or s.get("in") or c["source"]
    return f"{c['id']} | {c['relation']} | {c['subject']} > {c['object']} | {c['line']} | {who}, {s.get('year') or 'n.d.'}"


def _listed(work, kind: str) -> tuple[set, int]:
    """(the claims that the sheets of this kind hold, the number of the last sheet): what an earlier round compared."""
    ids, last = set(), 0
    for f in (work / "sheets").glob(f"{kind}-*.txt"):
        last = max(last, int(f.stem.rsplit("-", 1)[1]))
        ids |= set(re.findall(r"^([0-9a-f]{12}) \|", f.read_text(), re.M))
    return ids, last


def sheets(conn, work, size: int = SHEET) -> list:
    """`subject-NN.txt` (a subject is never cut in two) and `firsts-NN.txt`: every `first` about the music on each of the
    five sheets, with a fifth of the `brought`, and every `first` about the business on a sixth. A subject with one
    claim needs no reader.

    A later round (trane-a100) takes only what new claims touch, and leaves the sheets and the sets of the rounds
    before as they are: the subjects with a new claim, whole; every `first` with the new `brought`, and the new
    `first` with every `brought`, cut where one reader could not hold the list. A new claim is marked NEW at the end of its line. The numbers go on."""
    catalogue = store.catalogue()
    rows = conn.execute("SELECT * FROM claims ORDER BY id").fetchall()
    folder = work / "sheets"
    folder.mkdir(parents=True, exist_ok=True)
    old = {kind: _listed(work, kind) for kind in ("subject", "firsts")}
    later = any(last for _, last in old.values())
    mark = lambda c, kind: " | NEW" if later and c["id"] not in old[kind][0] else ""  # noqa: E731
    by = collections.defaultdict(list)
    for c in rows:
        by[c["subject_tag"] or c["subject_record"] or (surname(c["subject"]) if c["subject_kind"] == "person" else sources.norm(c["subject"]))].append(c)
    out, now = [], []

    def close(kind):
        if now:
            name = f"{kind}-{old[kind][1] + sum(n.startswith(kind) for n in out) + 1:02d}"
            (folder / f"{name}.txt").write_text("\n".join(now) + "\n")
            out.append(name)
            now.clear()

    for key in sorted(by):
        cs = by[key]
        if len(cs) < 2 or all(c["id"] in old["subject"][0] for c in cs):
            continue
        if len(now) + len(cs) > size:
            close("subject")
        now.append(f"\n## {key} ({len(cs)})")
        now += [_line(c, catalogue) + mark(c, "subject") for c in sorted(cs, key=lambda c: (HEADS.index(c["relation"]), sources.norm(c["object"])))]
    close("subject")
    order = lambda c: (c["object_tag"] or "", sources.norm(c["object"]))  # noqa: E731
    first = sorted((c for c in rows if c["relation"] == "first"), key=order)
    brought = sorted((c for c in rows if c["relation"] == "brought" and c["side"] == "music"), key=order)
    music, business = [c for c in first if c["side"] == "music"], [c for c in first if c["side"] != "music"]
    short = lambda c: f"{c['id']} | {c['subject']} > {c['object']} | {c['line']}" + mark(c, "firsts")  # noqa: E731
    new = lambda cs: [c for c in cs if c["id"] not in old["firsts"][0]]  # noqa: E731
    if later:
        pairs = [(music, new(brought))] if new(music) or new(brought) else []
        pairs += [(new(music), brought)] if new(music) else []
        pairs = [(a, b[k::n]) for a, b in pairs for n in [max(1, math.ceil(len(b) / max(FIRSTS - len(a), FIRSTS // 6)))] for k in range(n)]
        business = business if new(business) else []
    else:
        pairs = [(music, brought[k::5]) for k in range(5)]
    for a, b in pairs:
        now += ["## first"] + [short(c) for c in a] + ["", "## brought"] + [short(c) for c in b]
        close("firsts")
    if business or not later:
        now += ["## first"] + [short(c) for c in business]
        close("firsts")
    return out


# ---------------- what they hand in ----------------


def refusals(conn, work, name: str) -> list:
    """Why a set or a dispute of one sheet cannot stand."""
    if name.startswith(DOCKET):
        known = {r[0] for r in conn.execute("SELECT id FROM claims")}
        return [f"{d}: two ids or more that exist, and a point of 12 words at most" for d in json.loads((work / "sets" / f"{name}.json").read_text())["keep"]
                if len(set(d["ids"]) & known) < 2 or not set(d["ids"]) <= known or not 0 < len(str(d.get("point") or "").split()) <= 12]
    rel = dict(conn.execute("SELECT id, relation FROM claims").fetchall())
    got = json.loads((work / "sets" / f"{name}.json").read_text())
    out = []
    for kind in ("same", "disputes"):
        for ids in got.get(kind) or []:
            lost = [i for i in ids if i not in rel]
            kinds = {rel[i] for i in ids if i in rel}
            if lost:
                out.append(f"{kind} {ids}: no such claim: {', '.join(lost)}")
            elif len(set(ids)) < 2:
                out.append(f"{kind} {ids}: fewer than two claims")
            elif kind == "same" and len(kinds) > 1 and not kinds <= {"first", "brought"}:
                out.append(f"{kind} {ids}: the relations differ: {', '.join(sorted(kinds))}")
    return out


def _groups(rows: dict, work) -> tuple[dict, int]:
    """({claim: the claims of its set, by its first}, how many sets were refused). A set holds together only when its
    claims share the relation, or are `first` and `brought`."""
    parent = {i: i for i in rows}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    refused = 0
    for f in _sheets_read(work):
        for ids in json.loads(f.read_text()).get("same") or []:
            ids = [i for i in ids if i in rows]
            kinds = {rows[i]["relation"] for i in ids}
            if len(ids) < 2 or not (len(kinds) == 1 or kinds <= {"first", "brought"}):
                refused += 1
                continue
            for i in ids[1:]:
                parent[root(i)] = root(ids[0])
    return {i: root(i) for i in rows}, refused


def _sheets_read(work) -> list:
    return [f for f in sorted((work / "sets").glob("*.json")) if not f.stem.startswith(DOCKET)]


def docket(conn, work, size: int = 250) -> int:
    """Every dispute that the sheets gave and no docket holds yet, once per pair of groups: `sheets/disputes-NN.txt`,
    `size` on each. Returns how many."""
    catalogue = store.catalogue()
    rows = {c["id"]: c for c in conn.execute("SELECT * FROM claims").fetchall()}
    group, _ = _groups(rows, work)
    # The disputes of an earlier docket are judged: a later one holds the new ones only (trane-a100).
    seen, out, last = set(), [], _listed(work, DOCKET)[1]
    for f in (work / "sheets").glob(f"{DOCKET}-*.txt"):
        for block in re.split(r"^## \d+$", f.read_text(), flags=re.M)[1:]:
            seen.add(tuple(sorted({group[i] for i in re.findall(r"^([0-9a-f]{12}) \|", block, re.M) if i in rows})))
    judged = len(seen)
    for f in _sheets_read(work):
        for ids in json.loads(f.read_text()).get("disputes") or []:
            ids = [i for i in ids if i in rows]
            key = tuple(sorted({group[i] for i in ids}))
            if len(key) < 2 or key in seen:
                continue
            seen.add(key)
            out.append("\n".join([f"\n## {len(out) + 1}"] + [_line(rows[i], catalogue) + f"\n    “{rows[i]['quote']}”" for i in ids]))
    for k in range(0, len(out), size):
        (work / "sheets" / f"{DOCKET}-{last + k // size + 1:02d}.txt").write_text("\n".join(out[k:k + size]) + "\n")
    return len(seen) - judged


def apply(conn, work, log=print) -> dict:
    """Reads the sets of the sheets and the disputes of the docket ({"keep": [{"ids": [id, id], "point": "…"}, …]}), and
    writes `grp`, `voices` and the table `claim_disputes`."""
    catalogue = store.catalogue()
    rows = {c["id"]: c for c in conn.execute("SELECT * FROM claims").fetchall()}
    group, refused = _groups(rows, work)
    sets = collections.defaultdict(list)
    for i, g in group.items():
        sets[g].append(i)
    head, repeated = {}, 0
    for ids in sets.values():
        # The plainest claim speaks for the set: the heaviest, then the shortest line.
        h = min(ids, key=lambda i: (-rows[i]["weight"], len(rows[i]["line"]), i))
        n = len({voice(rows[i], catalogue) for i in ids})
        repeated += n > 1
        for i in ids:
            head[i] = h
            conn.execute("UPDATE claims SET grp = ?, voices = ? WHERE id = ?", (h, n, i))
    conn.execute("DELETE FROM claim_disputes")
    for d in (d for f in sorted((work / "sets").glob(f"{DOCKET}*.json")) for d in json.loads(f.read_text())["keep"]):
        sides = sorted({head[i] for i in d["ids"] if i in rows})
        if len(sides) < 2 or not (d.get("point") or "").strip():
            refused += 1
            continue
        for x, a in enumerate(sides):
            for b in sides[x + 1:]:
                conn.execute("INSERT OR IGNORE INTO claim_disputes (a, b, point) VALUES (?, ?, ?)", (a, b, d["point"].strip()))
    done = {"claims": len(rows), "groups": len(sets), "repeated": repeated,
            "disputes": conn.execute("SELECT count(*) FROM claim_disputes").fetchone()[0], "refused": refused}
    log(done)
    return done


# ---------------- for the pack and the bundle ----------------


def rank(c, disputed: bool = False, tag: str = "") -> tuple:
    """What the pane shows first: the music before the business, then what is disputed or said by several, then weight.
    Between equals: what the tag did itself, then a first and a break before a debt."""
    return (c["side"] != "music", -(2 * disputed + min(c["voices"], 5)), -c["weight"], bool(tag) and c["subject_tag"] != tag,
            HEADS.index(c["relation"]), c["id"])


def disputes(conn) -> dict:
    """{group: [(the other group, the point)]}."""
    out = collections.defaultdict(list)
    for d in conn.execute("SELECT * FROM claim_disputes ORDER BY a, b"):
        out[d["a"]].append((d["b"], d["point"]))
        out[d["b"]].append((d["a"], d["point"]))
    return out


def of_tag(conn, tag: str) -> list:
    """The claims that name the tag, as subject or as object."""
    return conn.execute("SELECT * FROM claims WHERE subject_tag = ? OR object_tag = ?", (tag, tag)).fetchall()


def spread(items: list, most: int, kind) -> list:
    """The first `most` of a ranked list, with no kind of claim more than a third of them while others wait."""
    room, first, late = -(-most // 3), [], []
    count = collections.Counter()
    for x in items:
        if len(first) < most and count[kind(x)] < room:
            count[kind(x)] += 1
            first.append(x)
        else:
            late.append(x)
    return (first + late)[:most]


def of_record(conn, record: str) -> list:
    """The claims that name the record, as subject or as object."""
    return conn.execute("SELECT * FROM claims WHERE subject_record = ? OR object_record = ?", (record, record)).fetchall()


def for_pack(conn, tag: str, most: int = 60, rows: list | None = None) -> list:
    """The claims of a tag in the shape of `trane.v2.pack`, the first `most` groups: the pack counts them again among its own.
    `rows` gives the claims of a record instead (`of_record`): the essay reads them too (trane-a100)."""
    groups, against = collections.defaultdict(list), disputes(conn)
    for c in sorted(of_tag(conn, tag) if rows is None else rows, key=lambda c: rank(c, c["grp"] in against, tag)):
        groups[c["grp"]].append(c)
    lines = {c["id"]: c["line"] for c in conn.execute("SELECT id, line FROM claims WHERE id IN (SELECT a FROM claim_disputes UNION SELECT b FROM claim_disputes)")}
    return [{"text": c["line"], "relation": c["relation"], "disputed": [f"{point}: {lines[o]}" for o, point in against.get(c["grp"], [])[:1]],
             "about": "record", "track": None, "moment": None, "topic": "history" if c["side"] == "music" else "society",
             "kind": "judgement", "speaker": c["speaker"] or None, "quote": c["quote"], "passage": f"claim:{c['id']}", "source": c["source"],
             "pages": c["pages"], "lift": False}
            for cs in spread(list(groups.values()), most, lambda cs: cs[0]["relation"]) for c in cs]


def readable(quote: str) -> str:
    """The quote without the damage of the scan, for the eye only: the store keeps the words as the text has them. It
    mends signs, never words: ligatures ("ﬁ rst", "inºuence"), a soft hyphen, a lost apostrophe, a loose accent."""
    q = quote.replace("\u200b", "").replace("ı´", "í").replace("ı ´", "í")
    q = re.sub(r"\u00ad\s*|¬\s+(?=[^\W\d_])|¬", "", q)
    q = re.sub(r"ª(?=[^\W\d_])", "fi", q)
    q = re.sub(r"º(?=[^\W\d_])", "fl", q)
    q = re.sub("[\ufb00-\ufb06]", lambda m: unicodedata.normalize("NFKC", m.group()), q)
    q = unicodedata.normalize("NFC", re.sub(r"([aeiouAEIOU]) ?´", "\\1\u0301", re.sub(r"´([aeiou])", "\\1\u0301", q)))
    q = re.sub(r"(?<=\w)\ufffd(?=\w)", "’", q)
    q = re.sub(r"(?:(?<=^)|(?<=[\s(]))\ufffd", "“", q).replace("\ufffd", "”")

    def joined(m):
        left, right = m.groups()
        whole = (left + right).lower()
        return left + right if left == "Th" or ((whole in ordinary() or whole in COMMON) and left.lower() not in WHOLE) else m.group()

    return re.sub(r"\b([^\W\d_]*(?:Th|ff|fi|fl|Fi|Fl)) ([a-z]+)", joined, q)


def views(conn, cite) -> dict:
    """{tag: [one entry per group, best first]} for the bundle: the first `TOP` are what the pane shows. `cite(source,
    pages)` gives {short, cite, href}."""
    rows = [dict(c) for c in conn.execute("SELECT * FROM claims").fetchall()]
    groups, against = collections.defaultdict(list), disputes(conn)
    for c in rows:
        groups[c["grp"]].append(c)

    def said(c):
        return {"quote": readable(c["quote"]), "speaker": c["speaker"]} | cite(c["source"], c["pages"])

    entry = {}
    for g, cs in groups.items():
        cs.sort(key=lambda c: (c["id"] != g, -c["weight"], c["id"]))
        head = cs[0]
        entry[g] = {"id": g, "relation": head["relation"], "side": head["side"], "weight": head["weight"], "line": head["line"],
                    "subject": head["subject_tag"], "object": head["object_tag"], "voices": head["voices"], "said": [said(c) for c in cs]}
    for g, others in against.items():
        # One side per point, the one with the most voices: three books that each name another first are one dispute.
        best = {}
        for o, point in sorted(others, key=lambda x: (-entry[x[0]]["voices"], x[0])):
            best.setdefault(point, o)
        entry[g]["against"] = [{"point": point, "line": entry[o]["line"], "voices": entry[o]["voices"], "said": entry[o]["said"][:1]}
                               for point, o in best.items()]
    tags = collections.defaultdict(dict)
    for c in rows:
        for t in {c["subject_tag"], c["object_tag"]} - {None}:
            r = rank(c, c["grp"] in against, t)
            tags[t][c["grp"]] = min(r, tags[t].get(c["grp"], r))
    out = {}
    for t, gs in tags.items():
        order = [entry[g] for g in sorted(gs, key=gs.get)]
        top = spread(order, TOP, lambda e: e["relation"])
        shown = {e["id"] for e in top}
        out[t] = top + [e for e in order if e["id"] not in shown]
    return out
