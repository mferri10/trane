"""The panel bench (trane-a93): tag packs and written panels for a sample of tags, for Marco to read.

    uv run python bench/panels/run.py packs   [--only TAG ...]   the pack of each tag (reads with the reader model)
    uv run python bench/panels/run.py write   [--only TAG ...]   the panel of each tag that `tags.due` admits
    uv run python bench/panels/run.py report                     round-1.md: the panels, their sources, the costs

Packs go to `bench/panels/packs/`, the reading of each pack to `bench/panels/reads/` (a second run reads nothing),
the panels to `bench/panels/round-1/`, every call to `bench/panels/ledger.jsonl`. The run stops before it crosses
BUDGET in that ledger and the tags ledger of the store together.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from trane.v2 import ledger as ledger_mod
from trane.v2 import pack, store, tags, write

HERE = Path(__file__).parent
LEDGER = HERE / "ledger.jsonl"
PACKS, READS, ROUND = HERE / "packs", HERE / "reads", HERE / "round-1"
BUDGET = 5.0   # USD, pre-brief 2026-12-17, with the classes of `trane.v2.tags`

SAMPLE = [
    # persons: leaders, sidemen on several records, a producer
    "person:thelonious-monk", "person:rashied-ali", "person:paul-chambers", "person:eric-dolphy", "person:elvin-jones",
    "person:jimmy-garrison", "person:alice-coltrane", "person:rudy-van-gelder",
    # labels
    "label:impulse", "label:blue-note", "label:riverside", "label:esp-disk",
    # styles
    "style:free-jazz", "style:avant-garde", "style:post-bop", "style:free-improvisation", "style:third-stream",
    # terms with no legacy text
    "term:rubato", "term:arco", "term:ostinato", "term:cadenza", "term:multiphonics", "term:tonal-centre",
    # tunes: outside the pre-brief rule at first; Marco added them after this bench
    "tune:round-midnight", "tune:my-favorite-things",
]


def spent() -> float:
    rows = ledger_mod.rows(LEDGER) + [r for f in store.DIR.glob("tags-ledger*.jsonl") for r in ledger_mod.rows(f)]
    return ledger_mod.total(rows)["all"]["usd"] if rows else 0.0


def name(tag: str) -> str:
    return tag.replace(":", "-") + ".json"


MARGIN = 0.35  # the most one tag has cost: the run stops while one more fits under the budget


def guard() -> None:
    if spent() >= BUDGET - MARGIN:
        sys.exit(f"budget reached: {spent():.2f} USD of {BUDGET}")


def packs(only: list) -> None:
    for tag in only or SAMPLE:
        guard()
        out = PACKS / name(tag)
        if out.exists():
            continue
        p = pack.build_tag(tag, ledger=LEDGER, read_file=READS / name(tag), log=print)
        if p["stats"]["failed"]:
            print(f"  {tag}: {len(p['stats']['failed'])} failed calls; the pack is not kept")
            continue
        PACKS.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(p, ensure_ascii=False, indent=1) + "\n")
        s = p["stats"]
        print(f"  {tag}: {s['claims']} claims, {s['independent']} independent sources; {spent():.3f} USD so far")


def write_all(only: list) -> None:
    conn = store.reader()
    ROUND.mkdir(parents=True, exist_ok=True)
    for tag in only or SAMPLE:
        guard()
        f = PACKS / name(tag)
        if not f.exists() or (ROUND / name(tag)).exists():
            continue
        p = json.loads(f.read_text())
        verdict, why = tags.due(conn, tag, p["stats"]["independent"])
        out = {"tag": tag, "verdict": verdict, "why": why}
        if verdict in ("write", "rewrite"):
            out |= write.write_panel(p, ledger=LEDGER, mark={"round": "1"})
        (ROUND / name(tag)).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
        print(f"  {tag}: {verdict} ({why})" + (f": {out.get('words')} words, {'ok' if out.get('ok') else 'FAILED'}" if "text" in out else "")
              + f"; {spent():.3f} USD so far")


def report() -> None:
    rows = ledger_mod.rows(LEDGER)
    by_tag: dict = {}
    for r in rows:
        by_tag.setdefault(r.get("record", ""), {"read": 0.0, "write": 0.0})["write" if r["what"] == "panel" else "read"] += r["usd"]
    lines = ["# Panel bench, round 1", "",
             f"Spent: {spent():.2f} USD of {BUDGET} (the classes of eras and styles included).", ""]
    for tag in SAMPLE:
        f, pk = ROUND / name(tag), PACKS / name(tag)
        if not f.exists():
            continue
        r, p = json.loads(f.read_text()), json.loads(pk.read_text())
        s, cost = p["stats"], by_tag.get(tag, {"read": 0, "write": 0})
        lines += [f"## {p['facts']['name']} ({tag})", "",
                  f"{r['verdict']}: {r['why']}. Pack: {s['passages']} passages from {s['sources_read']} texts, {s['claims']} claims, "
                  f"{s['independent']} independent sources. Cost: {cost['read']:.3f} USD reading, {cost['write']:.3f} USD writing.", ""]
        if r.get("text"):
            lines += [r["text"], "", "Sources: " + "; ".join(x["short"] for x in r.get("foot", [])), ""]
            if not r.get("ok"):
                lines += ["FAILED the check: " + "; ".join(x["what"] for x in r.get("problems", [])), ""]
    (HERE / "round-1.md").write_text("\n".join(lines) + "\n")
    print(f"round-1.md; {spent():.2f} USD")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["packs", "write", "report"])
    ap.add_argument("--only", nargs="*", default=[])
    a = ap.parse_args()
    {"packs": packs, "write": write_all, "report": lambda _: report()}[a.cmd](a.only)


if __name__ == "__main__":
    main()
