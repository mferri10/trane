"""The writing bench: three records written under the rules of the new version, for Marco to read.

Run from the repo root:

    uv run python bench/writing/run.py pack [--reader flash|astra] [--record ID]   build the source packs
    uv run python bench/writing/run.py compare                                     the packs of the two readers, in numbers
    uv run python bench/writing/run.py write --round N [--reader flash] [--effort low] [--record ID]
    uv run python bench/writing/run.py pages --round N                             the reading pages of a round
    uv run python bench/writing/run.py cost                                        the ledger: per stage, per record

`records.yaml` names the records. A pack is `packs/<record>.<reader>.json`. A round is `rounds/<N>/`: one
`<record>.json` with the texts, and `rules.md`, the prompts that wrote them. Every model call writes one line in
`ledger.jsonl`. No call starts once the ledger holds CAP_USD.

The reading pages are generated files: `data/bench/writing/pages/round-<N>/` (git ignores them).
"""

import argparse
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from trane import content  # noqa: E402
from trane.ask import model  # noqa: E402
from trane.v2 import ledger as ledger_mod  # noqa: E402
from trane.v2 import pack as pack_mod  # noqa: E402
from trane.v2 import store, textcheck, write  # noqa: E402

PACKS = HERE / "packs"
ROUNDS = HERE / "rounds"
LEDGER = HERE / "ledger.jsonl"
PAGES = ROOT / "data" / "bench" / "writing" / "pages"
HEARING = HERE / "hearing"                             # the section maps of the hearing model (hear.py)
READS = ROOT / "data" / "bench" / "writing" / "reads"   # the verified claims of each reading, before the grouping
CAP_USD = 18.0   # 15 in the brief; Marco raised it by 3 on 2026-12-15, for the third round
# The readers of the bench. `flash` and `astra` are the two of the brief; `luna` and `haiku` are cheap models added
# after the first numbers: flash found a third of Astra's claims, and Astra cost 100 times more.
READERS = {"flash": "deepseek/deepseek-v4.1-flash", "astra": write.WRITER, "luna": "openai/gpt-6-luna", "haiku": "anthropic/claude-haiku-5.5",
           "terra": "openai/gpt-6.1-terra"}


def records() -> list:
    return yaml.safe_load((HERE / "records.yaml").read_text())["records"]


def spent() -> float:
    return sum(r.get("usd", 0.0) for r in ledger_mod.rows(LEDGER))


def capped_chat(*args, **kwargs):
    """The shared call, refused once the ledger holds the budget."""
    if spent() >= CAP_USD:
        raise model.ModelError(f"the bench budget of {CAP_USD} USD is spent: no call")
    return model.chat(*args, **kwargs)


def pack_path(record: str, reader: str) -> Path:
    return PACKS / f"{record}.{reader}.json"


def cmd_pack(args) -> None:
    conn = store.reader()
    for r in records():
        if args.record and r["id"] != args.record:
            continue
        out = pack_path(r["id"], args.reader)
        if out.exists() and not args.again:
            print(f"{out.name}: kept (use --again to build it again)")
            continue
        pack = pack_mod.build(r["id"], READERS[args.reader], LEDGER, args.effort, conn=conn, chat=capped_chat,
                              read_file=READS / f"{r['id']}.{args.reader}.json",
                              grouper=READERS[args.grouper] if args.grouper else None)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(pack, ensure_ascii=False, indent=1) + "\n")
        print(pack_mod.summary(pack), flush=True)


def _reader_cost(record: str, reader: str) -> dict:
    """The cost of one clean build of a pack: each reading batch and each grouping scope once, the newest call of each.

    The ledger keeps every call, also those of a run that was stopped or built again. `spent()` counts them all.
    """
    seen, mine = set(), []
    for r in reversed(ledger_mod.rows(LEDGER)):
        if r.get("record") != record or r.get("model") != READERS[reader] or r.get("what") not in ("read", "group") or r.get("error"):
            continue
        if r["what"] == "group" and "scope" not in r:
            continue  # the first form of the grouping: one call for all scopes, replaced
        key = (r["what"], r.get("batch") if r["what"] == "read" else r.get("scope"))
        if key not in seen:
            seen.add(key)
            mine.append(r)
    return ledger_mod.total(mine).get("all", {"calls": 0, "in": 0, "out": 0, "reasoning": 0, "usd": 0.0})


def compare_rows() -> list:
    out = []
    for r in records():
        for reader in READERS:
            p = pack_path(r["id"], reader)
            if not p.exists():
                continue
            pack = json.loads(p.read_text())
            s, cost = pack["stats"], _reader_cost(r["id"], reader)
            lifts = sum(1 for c in pack["claims"] for q in c["support"] if q["lift"])
            out.append({
                "record": r["id"], "reader": reader, "passages": s["passages"], "words": s["passage_words"],
                "read": s["claims_read"], "kept": s["claims_kept"], "dropped": sum(s["dropped"].values()),
                "claims": s["claims"], "repeated": s["repeated"], "top": max((c["weight"] for c in pack["claims"]), default=0),
                "sources": s["sources_used"], "track": sum(1 for c in pack["claims"] if c["about"] != "record"),
                "moment": sum(1 for c in pack["claims"] if c["about"] == "moment"), "lifts": lifts,
                "featured": pack["featured"], "failed": len(s["failed"]), "in": cost["in"], "out": cost["out"], "usd": cost["usd"],
            })
    return out


def cmd_compare(args) -> None:
    cols = ("record", "reader", "passages", "words", "read", "kept", "dropped", "claims", "repeated", "top", "sources",
            "track", "moment", "lifts", "failed", "in", "out", "usd", "featured")
    rows = compare_rows()
    print(" | ".join(cols))
    for r in rows:
        print(" | ".join(str(r[c]) for c in cols))


def cmd_write(args) -> None:
    folder = ROUNDS / str(args.round)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "rules.md").write_text(rules_text(args))
    for r in records():
        if args.record and r["id"] != args.record:
            continue
        pack = json.loads(pack_path(r["id"], args.reader).read_text())
        print(f"{r['id']}: round {args.round}, writer {args.model}, effort {args.effort}", flush=True)
        heard = HEARING / str(args.hearing) / f"{r['id']}.json"
        hearing = json.loads(heard.read_text()) if args.hearing and heard.exists() else None
        texts = write.write_record(pack, writer=args.model, effort=args.effort, ledger=LEDGER, chat=capped_chat,
                                   limits=limits(args), max_notes=args.max_notes, mark={"round": args.round}, only=args.only,
                                   hearing=hearing, max_form=args.max_form)
        texts["round"] = args.round
        texts["hearing"] = args.hearing if hearing else ""
        out = folder / f"{r['id']}.json"
        if args.only and out.exists():  # write some texts again and keep the others of the round
            old = json.loads(out.read_text())
            for k in ("essay", "featured"):
                texts[k] = texts[k] or old.get(k)
            texts["hearing"] = texts["hearing"] or old.get("hearing", "")
            texts["notes"] = old.get("notes", {}) | texts["notes"]
        out.write_text(json.dumps(texts, ensure_ascii=False, indent=1) + "\n")
    print(f"spent so far: {spent():.2f} USD of {CAP_USD}")


def limits(args) -> dict:
    return {"essay": args.essay, "featured": args.featured, "note": args.note}


def rules_text(args) -> str:
    kinds = "\n\n".join(f"## {k}\n\n{v}" for k, v in write.KINDS.items())
    return (f"# Round {args.round}\n\nWriter `{args.model}`, effort `{args.effort}`, reader `{args.reader}`. `{write.VERSION}`, `{pack_mod.VERSION}`.\n"
            f"Limits: essay {args.essay} words, featured track {args.featured}, a note {args.note}, {args.max_notes} notes a track.\n\n"
            f"## The rules the writer gets\n\n{write.RULES}\n\n{kinds}\n\n## The reader's instruction\n\n{pack_mod.READ_SYSTEM}\n")


# ---------------- cost ----------------


def record_cost(record: str, round_n: str | None = None, reader: str = "flash", hearing_version: str = "") -> dict:
    """Tokens and USD of one record: the reading (one reader) and the writing of one round (first calls and retries)."""
    out = {"reading": _reader_cost(record, reader)}
    seen, heard = set(), []
    for r in reversed(ledger_mod.rows(LEDGER)):  # the newest hearing of each track
        if (r.get("record") == record and r.get("what") == "hear" and not r.get("error") and r.get("track") not in seen
                and str(r.get("prompt", "1")) == (hearing_version or str(r.get("prompt", "1")))):
            seen.add(r.get("track"))
            heard.append(r)
    out["hearing"] = ledger_mod.total(heard).get("all", {"calls": 0, "in": 0, "out": 0, "reasoning": 0, "usd": 0.0})
    if round_n is not None:
        # The newest call of each text and attempt: a text written again in the same round replaces its first writing.
        seen, mine = set(), []
        for r in reversed(ledger_mod.rows(LEDGER)):
            key = (r.get("what"), r.get("track"), r.get("attempt"))
            if r.get("record") == record and r.get("what") in ("essay", "featured", "notes") and r.get("round") == round_n and key not in seen:
                seen.add(key)
                mine.append(r)
        out["writing"] = ledger_mod.total(mine).get("all", {"calls": 0, "in": 0, "out": 0, "reasoning": 0, "usd": 0.0})
    return out


def cmd_cost(args) -> None:
    rows = ledger_mod.rows(LEDGER)
    for by in ("what", "record", "model"):
        print(f"-- by {by}")
        for key, t in sorted(ledger_mod.total(rows, by).items()):
            print(f"  {key:36} {t['calls']:4} calls  in {t['in']:9,}  out {t['out']:8,}  (reasoning {t['reasoning']:8,})  {t['usd']:8.4f} USD")
    print(f"spent: {spent():.2f} USD of {CAP_USD}")


# ---------------- the reading pages ----------------

CSS = """
:root{--bg:#f6f3ec;--ink:#1c1b19;--soft:#6b665c;--line:#d8d2c4;--card:#fffdf8;--new:#1f4e8c;--old:#7a5c2e;--bad:#a12a2a}
@media (prefers-color-scheme: dark){:root{--bg:#161513;--ink:#e9e4d8;--soft:#a39c8c;--line:#3a372f;--card:#1e1c19;--new:#8fb6ec;--old:#d3b27c;--bad:#ef8d8d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.55 Georgia,'Iowan Old Style',serif}
main{max-width:1180px;margin:0 auto;padding:20px 16px 80px}
h1{font-size:1.6rem;margin:.2em 0 0}h2{font:600 .8rem/1.2 system-ui,sans-serif;letter-spacing:.09em;text-transform:uppercase;margin:2.4em 0 .6em;border-top:1px solid var(--line);padding-top:1em}
h3{font-size:1.05rem;margin:0 0 .4em}.meta,.foot,.tag,nav,table{font-family:system-ui,sans-serif}
.meta{color:var(--soft);font-size:.85rem}.cols{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:start}
@media (max-width:820px){.cols{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);padding:16px 18px}.card p{margin:0 0 .85em}.card p:last-child{margin-bottom:0}
.tag{display:inline-block;font-size:.7rem;font-weight:600;letter-spacing:.08em;text-transform:uppercase;margin-bottom:.7em}
.new .tag{color:var(--new)}.old .tag{color:var(--old)}.foot{color:var(--soft);font-size:.8rem;margin-top:1em;border-top:1px dotted var(--line);padding-top:.6em}
.note{margin:0 0 1.1em}.note .where{font:600 .8rem system-ui,sans-serif;color:var(--soft)}
.bad{color:var(--bad)}details{margin:.4em 0}summary{cursor:pointer;font:600 .85rem system-ui,sans-serif;color:var(--soft)}
table{border-collapse:collapse;font-size:.85rem;width:100%}td,th{border-bottom:1px solid var(--line);padding:5px 8px;text-align:right}td:first-child,th:first-child{text-align:left}
.why{font-weight:400;font-style:italic;margin-left:.6em}table.map td,table.map th{text-align:left;vertical-align:top;font-size:.8rem}
nav a{color:var(--new);margin-right:1em}a{color:var(--new)}.empty{color:var(--soft);font-style:italic}
"""


def _md(text: str) -> str:
    """Paragraphs and *italics* of a stored text, escaped."""
    out = []
    for para in re.split(r"\n\s*\n", (text or "").strip()):
        p = html.escape(para.strip())
        p = re.sub(r"\*([^*\n]+)\*", r"<em>\1</em>", p)
        out.append(f"<p>{p}</p>")
    return "\n".join(out)


def _foot(item: dict, pack: dict) -> str:
    foot = write.foot(pack, item.get("used", []), item.get("lifts", []))  # built again: the rule of the foot may change after a round
    if not foot:
        return ""
    names = " · ".join(f'<a href="{html.escape(s["url"])}">{html.escape(s["short"])}</a>' if s.get("url") else html.escape(s["short"])
                       for s in foot)
    return f'<div class="foot">Sources: {names}</div>'


def _problems(item: dict, label: str) -> str:
    rows = []
    if item.get("error"):
        rows.append(f'<p class="bad">{label}: the call failed: {html.escape(item["error"])}</p>')
    if item.get("first_problems"):
        lines = "".join(f"<li>{html.escape(p['kind'])}: {html.escape(p['what'])}</li>" for p in item["first_problems"])
        state = "passed on the second call" if item.get("ok") else "FAILED again on the second call"
        rows.append(f"<details><summary>{label}: the check rejected the first text ({len(item['first_problems'])} misses); {state}</summary><ul>{lines}</ul></details>")
    for f in item.get("failed", []):
        lines = "".join(f"<li>{html.escape(p['kind'])}: {html.escape(p['what'])}</li>" for p in f["problems"])
        rows.append(f'<details><summary class="bad">{label}: a note failed the check twice and is not shown as a note</summary>'
                    f"<p>{html.escape(f['text'])}</p><ul>{lines}</ul></details>")
    if not item.get("ok") and item.get("problems"):
        lines = "".join(f"<li>{html.escape(p['kind'])}: {html.escape(p['what'])}</li>" for p in item["problems"])
        rows.append(f'<p class="bad">{label}: this text FAILED the check twice. It is shown as written.</p><ul class="bad">{lines}</ul>')
    return "\n".join(rows)


def _clock(t) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}" if isinstance(t, (int, float)) else ""


REASONS = {("source", True): "a source, placed by the audio", ("source", False): "a source", ("form", True): "the audio: the form turns here"}


def _note_head(n: dict) -> str:
    head = " · ".join(x for x in (n.get("clock") or "", n.get("where", "")) if x)
    why = REASONS.get((n.get("reason"), n.get("section") is not None), "")
    return html.escape(head) + (f' <span class="why">{html.escape(why)}</span>' if why else "")


def _map_html(sections: list | None) -> str:
    if not sections:
        return ""
    rows = "".join(
        f"<tr><td>{write.clock(s['start'])}</td><td>{html.escape('; '.join(x for x in (s.get('kind', ''), s.get('lead', ''), s.get('pulse', '')) if x))}"
        f"{' · <b>turn</b>' if turn else ''}</td><td>{html.escape(s.get('what', ''))}</td></tr>"
        for s, turn in zip(sections, write.turns(sections)))
    return (f'<details><summary>What the hearing model heard ({len(sections)} sections)</summary>'
            f'<table class="map"><tr><th>At</th><th>Section</th><th>Heard</th></tr>{rows}</table></details>')


def page(record: dict, texts: dict, pack: dict, album: dict, cost: dict, nav: str, hearing: dict | None = None) -> str:
    hearing = hearing or {}
    f = pack["facts"]
    title_of = {t["slug"]: t["title"] for t in f["tracks"]}
    old_tracks = {t["id"]: t for t in album.get("tracks", [])}
    essay, feat = texts.get("essay") or {}, texts.get("featured") or {}
    new_words = essay.get("words", 0) + feat.get("words", 0) + sum(n["words"] for t in texts["notes"].values() for n in t.get("notes", []))
    new_notes = sum(len(t.get("notes", [])) for t in texts["notes"].values())
    old_notes = sum(len(t.get("notes", [])) for t in album.get("tracks", []))
    old_words = len((album.get("intro") or "").split()) + sum(
        len((n.get("text") or "").split()) for t in album.get("tracks", []) for n in t.get("notes", [])) + sum(
        len((t.get("summary") or "").split()) for t in album.get("tracks", []))
    w, rd = cost.get("writing", {}), cost["reading"]
    parts = [f"<nav>{nav}</nav>", f"<h1>{html.escape(f['title'])}</h1>",
             f'<div class="meta">{html.escape(f["artist"])} · {html.escape(f["recorded"])}<br>'
             f'Round {texts.get("round", "")} · literature: {html.escape(record["literature"])} · writer {html.escape(texts["writer"])} ({html.escape(texts["effort"])}) · '
             f'reader {html.escape(texts["reader"])}</div>',
             "<table><tr><th></th><th>new</th><th>present</th></tr>"
             f"<tr><td>Written words</td><td>{new_words:,}</td><td>{old_words:,}</td></tr>"
             f"<tr><td>Notes</td><td>{new_notes}</td><td>{old_notes}</td></tr>"
             f"<tr><td>Reading: tokens in / out, USD</td><td>{rd['in']:,} / {rd['out']:,} · {rd['usd']:.3f}</td><td></td></tr>"
             f"<tr><td>Writing: tokens in / out, USD</td><td>{w.get('in', 0):,} / {w.get('out', 0):,} · {w.get('usd', 0):.3f}</td><td></td></tr>"
             + (f"<tr><td>Hearing: tokens in / out, USD</td><td>{cost['hearing']['in']:,} / {cost['hearing']['out']:,} · {cost['hearing']['usd']:.3f}</td><td></td></tr>"
                if texts.get("hearing") else "") +
             f"<tr><td>Pack</td><td>{pack['stats']['claims']} claims from {pack['stats']['sources_used']} sources; "
             f"{pack['stats']['repeated']} repeated by independent sources</td><td></td></tr></table>"]

    parts.append("<h2>The essay</h2>")
    parts.append('<div class="cols">'
                 f'<div class="card new"><span class="tag">New · {essay.get("words", 0)} words</span>{_md(essay.get("text", ""))}{_foot(essay, pack)}</div>'
                 f'<div class="card old"><span class="tag">Present · {len((album.get("intro") or "").split())} words</span>{_md(album.get("intro", ""))}</div></div>')
    parts.append(_problems(essay, "Essay"))

    if feat:
        slug = feat.get("track")
        old = old_tracks.get(slug, {})
        parts.append(f"<h2>The featured track: {html.escape(title_of.get(slug, slug or ''))}</h2>")
        parts.append('<div class="cols">'
                     f'<div class="card new"><span class="tag">New · {feat.get("words", 0)} words</span>{_md(feat.get("text", ""))}{_foot(feat, pack)}</div>'
                     f'<div class="card old"><span class="tag">Present · the track summary</span>{_md(old.get("summary", "")) or "<p class=empty>No summary.</p>"}</div></div>')
        parts.append(_problems(feat, "Featured track"))

    parts.append("<h2>The notes</h2>")
    for t in f["tracks"]:
        slug = t["slug"]
        mine = texts["notes"].get(slug, {})
        old = old_tracks.get(slug, {})
        new_html = "".join(
            f'<div class="note"><div class="where">{_note_head(n)}</div>{_md(n["text"])}{_foot(n, pack)}</div>'
            for n in sorted(mine.get("notes", []), key=lambda n: (n.get("t") is None, n.get("t") or 0))
        ) or '<p class="empty">No note: nothing to tell on this track.</p>'
        new_html += _map_html((hearing.get(slug) or {}).get("sections"))
        old_list = old.get("notes", [])
        old_html = "".join(
            f'<div class="note"><div class="where">{_clock(n.get("t"))} · {html.escape(n.get("title", ""))}</div>{_md(n.get("text", ""))}</div>'
            for n in old_list) or '<p class="empty">No note.</p>'
        parts.append(f"<h3>{html.escape(t['title'])}" + (" (featured)" if slug == pack.get("featured") else "") + "</h3>")
        parts.append('<div class="cols">'
                     f'<div class="card new"><span class="tag">New · {len(mine.get("notes", []))} notes</span>{new_html}</div>'
                     f'<div class="card old"><span class="tag">Present · {len(old_list)} notes</span>'
                     f"<details><summary>Show the {len(old_list)} present notes</summary>{old_html}</details></div></div>")
        parts.append(_problems(mine, f"Notes of {t['title']}"))

    top = "".join(f"<tr><td>{html.escape(c['text'])}</td><td>{html.escape(c['track'] or 'record')}</td><td>{c['weight']}</td></tr>"
                  for c in pack["claims"][:25])
    parts.append("<h2>What the pack counts</h2><p class=meta>The 25 heaviest claims. The weight is the number of independent sources that state the claim.</p>"
                 f"<table><tr><th>Claim</th><th>About</th><th>Weight</th></tr>{top}</table>")
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{html.escape(f['title'])} · round {texts.get('round', '')}</title><style>{CSS}</style></head><body><main>" + "\n".join(parts) + "</main></body></html>")


def cmd_pages(args) -> None:
    folder = ROUNDS / str(args.round)
    out = PAGES / f"round-{args.round}"
    out.mkdir(parents=True, exist_ok=True)
    albums = content.load_albums()
    recs = [r for r in records() if (folder / f"{r['id']}.json").exists()]
    nav = '<a href="index.html">Round ' + str(args.round) + "</a>" + "".join(f'<a href="{r["id"]}.html">{html.escape(r["title"])}</a>' for r in recs)
    rows = []
    for r in recs:
        texts = json.loads((folder / f"{r['id']}.json").read_text())
        reader = next(k for k, v in READERS.items() if v == texts["reader"])
        pack = json.loads(pack_path(r["id"], reader).read_text())
        hv = "1" if texts.get("hearing") is True else str(texts.get("hearing") or "")
        cost = record_cost(r["id"], args.round, reader, hv)
        version = "1" if texts.get("hearing") is True else str(texts.get("hearing") or "")   # round 2 wrote `true`
        heard = HEARING / version / f"{r['id']}.json"
        hearing = json.loads(heard.read_text()) if version and heard.exists() else {}
        (out / f"{r['id']}.html").write_text(page(r, texts, pack, albums.get(r["id"], {}), cost, nav, hearing))
        w, rd = cost.get("writing", {}), cost["reading"]
        rows.append(f'<tr><td><a href="{r["id"]}.html">{html.escape(r["title"])}</a> ({html.escape(r["literature"])})</td>'
                    f"<td>{rd['in']:,} / {rd['out']:,}</td><td>{rd['usd']:.3f}</td><td>{w.get('in', 0):,} / {w.get('out', 0):,}</td><td>{w.get('usd', 0):.3f}</td>"
                    f"<td>{rd['usd'] + w.get('usd', 0):.3f}</td></tr>")
    index = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
             f"<title>Writing bench · round {args.round}</title><style>{CSS}</style></head><body><main><h1>Writing bench · round {args.round}</h1>"
             '<p class="meta">New texts on the left, present texts on the right. Tokens are in / out; the cost is in USD.</p>'
             "<table><tr><th>Record</th><th>Reading tokens</th><th>Reading USD</th><th>Writing tokens</th><th>Writing USD</th><th>Record USD</th></tr>"
             + "".join(rows) + "</table>" + _readers_table() + "</main></body></html>")
    (out / "index.html").write_text(index)
    rounds = sorted(p.name for p in PAGES.iterdir() if p.is_dir() and (p / "index.html").exists())
    (PAGES / "index.html").write_text(
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Writing bench</title><style>{CSS}</style></head><body><main><h1>Writing bench</h1><nav>"
        + "".join(f'<p><a href="{r}/index.html">{html.escape(r)}</a></p>' for r in rounds) + "</nav></main></body></html>")
    print(out)


def _readers_table() -> str:
    """The packs of every reader, in numbers: what each reader found in the same passages, and what it cost."""
    rows = "".join(
        f"<tr><td>{html.escape(r['record'])}</td><td>{html.escape(r['reader'])}</td><td>{r['words']:,}</td><td>{r['kept']}</td><td>{r['dropped']}</td>"
        f"<td>{r['claims']}</td><td>{r['repeated']}</td><td>{r['top']}</td><td>{r['track']}</td><td>{r['moment']}</td><td>{r['sources']}</td>"
        f"<td>{r['in']:,} / {r['out']:,}</td><td>{r['usd']:.2f}</td></tr>" for r in compare_rows())
    return ("<h2>The readers</h2><p class=meta>Each reader read the same passages. Kept: claims whose quote code found in the passage. "
            "Dropped: claims with a quote that is not there, or with a name or number from outside the passage. Points: claims after "
            "grouping. Repeated: points that two or more independent sources make. Top: the most sources behind one point.</p>"
            "<table><tr><th>Record</th><th>Reader</th><th>Words read</th><th>Kept</th><th>Dropped</th><th>Points</th><th>Repeated</th>"
            "<th>Top</th><th>On a track</th><th>On a moment</th><th>Sources used</th><th>Tokens in / out</th><th>USD</th></tr>" + rows + "</table>")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack")
    p.add_argument("--reader", choices=list(READERS), default="flash")
    p.add_argument("--effort", default="low")
    p.add_argument("--record")
    p.add_argument("--again", action="store_true")
    p.add_argument("--grouper", choices=list(READERS), help="the model that groups the claims (default: the reader)")
    p.set_defaults(fn=cmd_pack)
    sub.add_parser("compare").set_defaults(fn=cmd_compare)
    p = sub.add_parser("write")
    p.add_argument("--round", required=True, help="a label: 1, 2, 1-astra")
    p.add_argument("--reader", choices=list(READERS), default="flash")
    p.add_argument("--model", default=write.WRITER)
    p.add_argument("--effort", default="low")
    p.add_argument("--record")
    p.add_argument("--essay", type=int, default=write.LIMITS["essay"])
    p.add_argument("--featured", type=int, default=write.LIMITS["featured"])
    p.add_argument("--note", type=int, default=write.LIMITS["note"])
    p.add_argument("--max-notes", type=int, default=write.MAX_NOTES)
    p.add_argument("--only", nargs="*", choices=["essay", "featured", "notes"], help="write only these texts again; the round keeps the others")
    p.add_argument("--hearing", default="", help="give the notes the section maps of hearing/<version>/<record>.json: 1 or 2")
    p.add_argument("--max-form", type=int, default=write.MAX_FORM, help="notes of one track from the audio alone, at most")
    p.set_defaults(fn=cmd_write)
    p = sub.add_parser("pages")
    p.add_argument("--round", required=True)
    p.set_defaults(fn=cmd_pages)
    sub.add_parser("cost").set_defaults(fn=cmd_cost)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
