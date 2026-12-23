"""The bench of the curator (trane-a108): six records through both roles, for Marco to read before anything is stored.

    uv run python bench/connections/curator.py packs               the packs of the six records (no call)
    uv run python bench/connections/curator.py check               the check of every reading
    uv run python bench/connections/curator.py write [--again]     the writer on every kept pair (paid)
    uv run python bench/connections/curator.py api                 the api route of the interpreter on two records (paid)
    uv run python bench/connections/curator.py page --out DIR      the page: the lists of today beside the curated lists

The interpreter runs on the harness route between `packs` and `check`: a session gives each pack to an Opus subagent
with `trane/v2/curate_prompt.md`, and the subagent writes `<record>.reading.json`. Everything stays in
`bench/connections/curator/`; nothing is written to the store. Every paid call goes to `ledger.jsonl` there, and the
run stops before it crosses BUDGET.
"""

import argparse
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from trane.v2 import curate, store, write  # noqa: E402
from trane.v2 import ledger as ledger_mod  # noqa: E402
from trane.v2.connect.core import passes  # noqa: E402

HERE = Path(__file__).parent / "curator"
API = HERE / "api"
LEDGER = HERE / "ledger.jsonl"
TEXTS = HERE / "texts.json"
MARKS = HERE / "marks-session.json"   # the session's own verdict on each memory sentence
BUDGET = 3.0   # USD for the whole bench
HARNESS = "harness:claude-opus-5-6"

# Two with heavy literature, two with thin, two from the edges of the library.
RECORDS = ["kind-of-blue", "a-love-supreme", "lawrence-of-newark", "for-alto", "hot-fives-and-sevens", "ahmed-play-monk"]
WHY = {"kind-of-blue": "heavy literature", "a-love-supreme": "heavy literature", "lawrence-of-newark": "thin literature; an ingested record",
       "for-alto": "thin: one connection today", "hot-fives-and-sevens": "an edge: 1928, no connection today",
       "ahmed-play-monk": "an edge: 2025, newer than the model's memory"}
API_RECORDS = ["lawrence-of-newark", "a-love-supreme"]


def spent() -> float:
    rows = ledger_mod.rows(LEDGER)
    return ledger_mod.total(rows)["all"]["usd"] if rows else 0.0


def readings(folder: Path = HERE) -> dict:
    out = {}
    for rid in RECORDS:
        if (folder / f"{rid}.reading.json").exists() and (folder / f"{rid}.pack.json").exists():
            out[rid] = curate.load(rid, folder)
    return out


def pairs(got: dict) -> dict:
    """pair key -> the sides that keep it: [(pack, connection)], the earlier record of the bench first."""
    out = {}
    for rid, (pack, reading) in got.items():
        for c in reading["connections"]:
            out.setdefault("|".join(sorted([rid, c["other"]])), []).append(curate.side(pack, c))
    return out


def do_check() -> bool:
    ok = True
    for rid, (pack, reading) in readings().items():
        bad = curate.check_reading(pack, reading)
        ok = ok and not bad
        n = sum(len(c["points"]) for c in reading["connections"])
        mem = sum(1 for c in reading["connections"] for p in c["points"] if p["grounds"] == ["memory"])
        print(f"{rid:24} {len(reading['connections'])} connections, {n} points, {mem} from memory; {'ok' if not bad else f'{len(bad)} REFUSED'}")
        for b in bad:
            print("    " + b)
    return ok


TOLD = HERE / "texts-told.json"   # the second manner of the body, on the pairs of TOLD_RECORDS
TOLD_RECORDS = ["a-love-supreme", "hot-fives-and-sevens"]


def do_write(again: bool, manner: str = "plain") -> None:
    got = readings()
    file = TEXTS if manner == "plain" else TOLD
    texts = json.loads(file.read_text()) if file.exists() and not again else {}
    for key, sides in sorted(pairs(got).items()):
        if key in texts or (manner != "plain" and not any(x["record"] in TOLD_RECORDS for x in sides)):
            continue
        if spent() >= BUDGET - 0.1:
            sys.exit(f"budget reached: {spent():.2f} USD of {BUDGET}")
        st = curate.story(sides)
        out = write.write_connection(st, ledger=LEDGER, mark={"bench": "curator", "manner": manner}, manner=manner)
        texts[key] = out | {"story": st}
        file.write_text(json.dumps(texts, ensure_ascii=False, indent=1) + "\n")
        print(f"{key:52} {'ok' if out['ok'] else 'FAILED'} after {out['attempts']} call(s), {out.get('words', 0)} words, {out.get('memory', 0)} memory sentences")
        for p in out["problems"]:
            print(f"    {p['kind']}: {p['what']}")
    print(f"spent so far: {spent():.2f} USD")


def do_api() -> None:
    API.mkdir(exist_ok=True)
    for rid in API_RECORDS:
        if (API / f"{rid}.reading.json").exists():
            continue
        if spent() >= BUDGET - 0.6:
            sys.exit(f"budget reached: {spent():.2f} USD of {BUDGET}")
        pack, _ = curate.load(rid, HERE)
        (API / f"{rid}.pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=1) + "\n")
        reading = curate.read(pack, ledger=LEDGER, mark={"bench": "curator-api"})
        (API / f"{rid}.reading.json").write_text(json.dumps(reading, ensure_ascii=False, indent=1) + "\n")
        print(f"{rid}: {len(reading['connections'])} connections" + (f"; {len(reading['problems'])} problems left" if reading["problems"] else ""))
    rows = [r for r in ledger_mod.rows(LEDGER) if r.get("what") == "curate"]
    for r in rows:
        print(f"  {r['record']:24} attempt {r.get('attempt')}: in {r['in']:,} out {r['out']:,} (reasoning {r['reasoning']:,}) {r['usd']:.3f} USD")


# ---------------------------------------------------------------- the page

CSS = """
:root{--paper:#efe9da;--card:#f8f4e9;--face:#fff;--ink:#121210;--cyan:#12a5c4;--deep:#0a7c95;--off:#77736a;--mem:#ffe9a8}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 "Iosevka Aile","IBM Plex Sans",system-ui,sans-serif}
main{max-width:1280px;margin:0 auto;padding:24px 20px 80px}h1{font-size:26px;margin:0 0 4px}h2{font-size:21px;margin:44px 0 2px;border-top:2px solid var(--ink);padding-top:14px}
h3{font-size:12px;letter-spacing:.09em;text-transform:uppercase;margin:18px 0 8px}p{margin:6px 0}.lead{max-width:860px}
.why{color:var(--off);font-size:13px}.cols{display:grid;grid-template-columns:minmax(260px,1fr) minmax(0,2fr);gap:28px;align-items:start}
@media(max-width:900px){.cols{grid-template-columns:1fr}}
.today{font-size:13px}.today li{margin:0 0 7px;list-style:none}.today ul{padding:0;margin:0}.today b{font-weight:600}.today .l{color:var(--off);display:block;font-weight:400}
.kept{font-weight:700}.gone{color:var(--off)}
.card{background:var(--face);border:1px solid var(--ink);padding:12px 14px;margin:0 0 12px}.card .to{font-size:13px;color:var(--off)}
.card .to b{color:var(--ink);font-size:15px}.head{font-weight:700;font-size:17px;margin:4px 0 2px}.body{font-size:16px;line-height:1.55;max-width:66ch}
.mem{background:var(--mem);box-shadow:0 0 0 2px var(--mem)}.tag{display:inline-block;font-size:11px;letter-spacing:.06em;text-transform:uppercase;border:1px solid var(--ink);padding:0 5px;margin-right:6px;vertical-align:1px}
.tag.m{background:var(--mem)}.tag.c{background:var(--cyan);color:#fff;border-color:var(--deep)}.tag.x{background:var(--ink);color:#fff}
.tracks{font-size:13px;margin-top:6px}.tracks span{border:1px solid var(--ink);padding:0 6px;margin-right:6px;display:inline-block}
details{margin-top:8px;font-size:13px}summary{cursor:pointer;color:var(--deep)}.pt{margin:6px 0 2px}.gr{color:var(--off);margin:0 0 0 18px}
.fail{border:2px dashed #b3261e}.fail .head{color:#b3261e}.verdict{font-size:12px;color:var(--off)}.verdict.bad{color:#b3261e;font-weight:600}
table{border-collapse:collapse;font-size:14px;margin:8px 0}td,th{border:1px solid var(--ink);padding:4px 9px;text-align:left;vertical-align:top;overflow-wrap:anywhere}table{max-width:100%}
.tracks span{max-width:100%;margin-bottom:4px}.tag{white-space:normal}th{background:var(--card)}
.alt{margin-top:10px;padding-top:8px;border-top:1px dashed var(--off);font-size:15px;line-height:1.5;max-width:70ch}
.legend span{margin-right:14px}.left{font-size:13px;color:var(--off);max-width:80ch}
"""


def esc(x) -> str:
    return html.escape(str(x or ""))


def md(text: str) -> str:
    """*Title* as italics."""
    import re
    return re.sub(r"\*([^*]+)\*", r"<i>\1</i>", esc(text))


def today(conn, rid: str, titles: dict) -> dict:
    """The lists of the page as it is today: every connection above a floor (`groups` of the app)."""
    out = {"Alike": [], "Apart": [], "More by the leader": []}
    for c in conn.execute("SELECT * FROM connections WHERE grain = 'record' AND (a = ? OR b = ?)", (rid, rid)):
        other = c["b"] if c["a"] == rid else c["a"]
        layers, lines = json.loads(c["layers"]), json.loads(c["lines"])
        best = max((k for k in layers if k != "historical"), key=lambda k: layers[k]["aligned"] + layers[k]["oppositional"], default=None)
        line = curate._plain(lines.get(best, "")) if best else ""
        if passes("record", "aligned", c["aligned"], layers):
            out["More by the leader" if c["same_leader"] else "Alike"].append((c["aligned"], other, line))
        if passes("record", "oppositional", c["oppositional"], layers):
            out["Apart"].append((c["oppositional"], other, curate._plain(lines.get("sound", line))))
    return {k: sorted(v, reverse=True) for k, v in out.items()}


def ground_line(pack: dict, g: str) -> str:
    if g == "memory":
        return "memory: no stored source carries it"
    if g == "facts":
        return "the facts of the two records"
    return curate._ref_line(pack["refs"][g])


def card(pack: dict, c: dict, text: dict | None, titles: dict, marks: dict, key: str, told: dict | None = None) -> str:
    o = titles[c["other"]]
    base = curate.basis(pack, c)
    cand = curate._candidate(pack, c["other"])
    tags = ""
    if cand is None:
        tags += '<span class="tag x">proposed from memory: no candidate</span>'
    elif base == "memory":
        tags += '<span class="tag m">rests on memory alone</span>'
    if cand and "engine" not in cand["why"]:
        tags += '<span class="tag c">not in the engine: ' + esc(" and ".join(cand["why"])) + "</span>"
    if cand and cand["same_leader"]:
        tags += '<span class="tag">one leader</span>'
    out = [f'<div class="card{"" if text and text["ok"] else " fail"}">', f'<div class="to">{tags}<b>{esc(o["title"])}</b> — {esc(o["artist"])}, {esc(o["year"])}</div>']
    if text and text.get("sentences"):
        out.append(f'<div class="head">{md(text["head"])}</div><div class="body">')
        for i, s in enumerate(text["sentences"]):
            verdict = (marks.get(key) or {}).get(str(i))
            note = f' <span class="verdict{" bad" if verdict and verdict["mark"] != "true" else ""}">[session: {esc(verdict["mark"])}{": " + esc(verdict["why"]) if verdict.get("why") else ""}]</span>' if verdict else ""
            out.append(f'<span class="{"mem" if s["memory"] else ""}">{md(s["text"])}</span>{note} ')
        out.append("</div>")
        if not text["ok"]:
            out.append('<p class="verdict bad">The check refused this text twice. The curator drops the connection: ' +
                       esc("; ".join(p["what"] for p in text["problems"][:4])) + "</p>")
        elif text["attempts"] > 1:
            out.append('<p class="verdict">Passed on the second call. First miss: ' + esc("; ".join(p["what"] for p in text["first_problems"][:2])) + "</p>")
    else:
        out.append('<p class="verdict bad">No text.</p>')
    if told and told.get("ok"):
        out.append(f'<div class="alt"><span class="tag">manner B: told</span> <b>{md(told["head"])}.</b> ' +
                   " ".join(f'<span class="{"mem" if s["memory"] else ""}">{md(s["text"])}</span>' for s in told["sentences"]) + "</div>")
    if c.get("tracks"):
        out.append('<div class="tracks">A/B clips: ' + "".join(
            f'<span>“{esc(pack["refs"][t]["titles"][0])}” ↔ “{esc(pack["refs"][t]["titles"][1])}”</span>' for t in c["tracks"]) + "</div>")
    out.append(f"<details><summary>The interpreter's points ({len(c['points'])}) and their grounds</summary>")
    for p in c["points"]:
        mem = p["grounds"] == ["memory"]
        out.append(f'<p class="pt">{"<span class=tag m>memory</span>".replace("tag m", "\'tag m\'") if mem else ""}{esc(p["text"])}</p>')
        if not mem:
            out += [f'<p class="gr">{esc(ground_line(pack, g))}</p>' for g in p["grounds"]]
    out.append("</details></div>")
    return "\n".join(out)


def do_page(out_dir: Path) -> None:
    got = readings()
    texts = json.loads(TEXTS.read_text()) if TEXTS.exists() else {}
    marks = json.loads(MARKS.read_text())["marks"] if MARKS.exists() else {}
    told = json.loads(TOLD.read_text()) if TOLD.exists() else {}
    conn = store.reader()
    titles = {r["id"]: dict(r) for r in conn.execute("SELECT id, title, artist, year FROM records")}
    rows = ledger_mod.rows(LEDGER)
    by = ledger_mod.total(rows, "what") if rows else {}
    sent = [s for t in texts.values() if t.get("ok") for s in t["sentences"]]
    kept = sum(len(r["connections"]) for _, r in got.values())
    only = sum(1 for p, r in got.values() for c in r["connections"] if curate.basis(p, c) == "memory")
    failed = [k for k, t in texts.items() if not t["ok"]]
    judged = [v for m in marks.values() for v in m.values()]
    body = ["<main>", "<h1>The curator: a bench on six records</h1>",
            '<p class="lead">trane-a108. The left column is the record page of today: every connection of the engine above a floor. The right column is '
            "the curated list: five alike and two apart at most. An Opus subagent of this session chose each connection and stated its story as points "
            "(the interpreter). Astra wrote each text of 80 words from those points and saw nothing else (the writer). Code checked every name and number. "
            "Nothing here is in the store, and nothing plays.</p>",
            '<p class="legend"><span><span class="mem">A sentence on yellow</span> rests on the model\'s memory: no stored source carries it.</span>'
            '<span><span class="tag m">rests on memory alone</span> no point of the story has a stored ground.</span>'
            '<span><span class="tag x">proposed from memory</span> the interpreter named a record that was no candidate.</span>'
            '<span><span class="tag c">not in the engine</span> a chapter or a claim of the books brought the pair in.</span>'
            '<span><span class="tag">manner B: told</span> the same story from the same points, as one paragraph (two records only).</span></p>',
            "<h3>The numbers</h3><table>",
            f"<tr><th>Records</th><td>{len(got)} of {len(RECORDS)}</td></tr>",
            f"<tr><th>Connections kept</th><td>{kept} on {len(pairs(got))} pairs; {only} rest on memory alone</td></tr>",
            f"<tr><th>Texts</th><td>{sum(1 for t in texts.values() if t['ok'])} passed the check, {len(failed)} failed twice"
            f"{' (' + ', '.join(failed) + ')' if failed else ''}; {sum(1 for t in texts.values() if t['ok'] and t['attempts'] > 1)} needed the second call</td></tr>",
            f"<tr><th>Sentences</th><td>{len(sent)} in the texts that passed; {sum(1 for s in sent if s['memory'])} rest on memory</td></tr>"]
    if judged:
        tally = {m: sum(1 for v in judged if v["mark"] == m) for m in sorted({v["mark"] for v in judged}, key=lambda m: (m != "true", m))}
        body.append("<tr><th>The session's verdict on the memory sentences</th><td>" + "; ".join(f"{n} {m}" for m, n in tally.items()) +
                    ". The session judged from its own knowledge; the verdict stands beside each yellow sentence.</td></tr>")
    body.append("<tr><th>Cost</th><td>" + "; ".join(f"{k}: {v['calls']} calls, {v['usd']:.2f} USD" for k, v in sorted(by.items())) +
                f"; total {spent():.2f} USD. The interpreter on the harness route costs no API money.</td></tr></table>")
    for rid in RECORDS:
        if rid not in got:
            continue
        pack, reading = got[rid]
        r = titles[rid]
        now = today(conn, rid, titles)
        keep = {c["other"] for c in reading["connections"]}
        body.append(f'<h2 id="{rid}">{esc(r["title"])} — {esc(r["artist"])}, {esc(r["year"])}</h2><p class="why">{esc(WHY[rid])}. '
                    f'{len(pack["candidates"])} candidates in the pack.</p><div class="cols"><div class="today">')
        body.append(f"<h3>Today: the engine ({sum(len(v) for v in now.values())} rows)</h3>")
        for name, items in now.items():
            if not items:
                continue
            body.append(f"<p><b>{name} ({len(items)})</b></p><ul>")
            for score, other, line in items:
                body.append(f'<li class="{"kept" if other in keep else "gone"}">{esc(titles[other]["title"])} <span class="l">{esc(line)}</span></li>')
            body.append("</ul>")
        if not any(now.values()):
            body.append("<p>No connection: the page of this record lists nothing.</p>")
        body.append('<p class="why">Bold: the curator keeps it.</p></div><div>')
        for name in curate.LISTS:
            mine = [c for c in reading["connections"] if c["list"] == name]
            body.append(f"<h3>Curated: {name} ({len(mine)} of {curate.CAP[name]})</h3>")
            for c in mine:
                key = "|".join(sorted([rid, c["other"]]))
                body.append(card(pack, c, texts.get(key), titles, marks, key, told.get(key)))
            if not mine:
                body.append('<p class="why">None kept.</p>')
        if reading.get("left_out"):
            body.append(f'<p class="left"><b>Left out, in the interpreter\'s words:</b> {esc(reading["left_out"])}</p>')
        body.append("</div></div>")
    api = {rid: curate.load(rid, API) for rid in API_RECORDS if (API / f"{rid}.reading.json").exists()}
    if api:
        body.append('<h2 id="routes">The two routes of the interpreter</h2><p class="lead">The same instructions and the same pack, once through a subagent of the '
                    "session (no API cost) and once through the API with no session, as an ingest does it.</p><table><tr><th>Record</th><th>Harness route</th><th>API route</th><th>Both keep</th><th>API cost</th></tr>")
        for rid, (pack, reading) in api.items():
            def lists(rd):
                return "<br>".join(f"<b>{n}</b>: " + ", ".join(esc(titles[c["other"]]["title"]) for c in rd["connections"] if c["list"] == n) for n in curate.LISTS)
            h = got[rid][1] if rid in got else {"connections": []}
            both = {c["other"] for c in h["connections"]} & {c["other"] for c in reading["connections"]}
            cost = sum(x["usd"] for x in rows if x.get("what") == "curate" and x.get("record") == rid)
            calls = [x for x in rows if x.get("what") == "curate" and x.get("record") == rid]
            body.append(f"<tr><td>{esc(titles[rid]['title'])}</td><td>{lists(h)}</td><td>{lists(reading)}"
                        f"{'<br><i>' + str(len(reading['problems'])) + ' problems left after two calls</i>' if reading.get('problems') else ''}</td>"
                        f"<td>{len(both)} of {len(h['connections'])} and {len(reading['connections'])}</td>"
                        f"<td>{cost:.2f} USD, {len(calls)} call(s), {sum(x['in'] for x in calls):,} tokens in, {sum(x['out'] for x in calls):,} out</td></tr>")
        body.append("</table>")
    body.append("</main>")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                        f"<title>The curator: a bench · trane-a108</title><style>{CSS}</style>" + "\n".join(body) + "</html>\n")
    print(out_dir / "index.html")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("packs")
    sub.add_parser("check")
    w = sub.add_parser("write")
    w.add_argument("--again", action="store_true")
    w.add_argument("--manner", default="plain", choices=list(write.CONNECTION_MANNER))
    sub.add_parser("api")
    p = sub.add_parser("page")
    p.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.do == "packs":
        if any(HERE.glob("*.reading.json")):
            sys.exit("the bench is read: a new pack has other ref ids and takes its reading away. Its packs stay as they are.")
        curate.plan(RECORDS, HERE)
    elif a.do == "check":
        sys.exit(0 if do_check() else 1)
    elif a.do == "write":
        do_write(a.again, a.manner)
    elif a.do == "api":
        do_api()
    else:
        do_page(a.out)


if __name__ == "__main__":
    main()
