"""Ask more, from the command line.

    uv run python -m trane.ask index                       Build or update data/ask/index.sqlite from data/sources/
    uv run python -m trane.ask chapters [<source>]          The chapters of one source, or how those of each long text were found
    uv run python -m trane.ask search <query>               BM25 hits, as the model sees them
    uv run python -m trane.ask ask <question> [--album a --track t --at s] [--model m]
    uv run python -m trane.ask eval [--models m1,m2] [--only id]   Run bench/ask/questions.yaml; write a report

`ask` and `eval` spend OpenRouter credit (OPENROUTER_API_KEY in .env).
"""

import argparse
import asyncio
import json
import sys

from trane import content
from trane.ask import agent, index


def _print_answer(ev):
    if ev["type"] == "step":
        print(f"  · {ev['tool']} {ev['arg']}{'' if ev['ok'] else '  (error)'}", flush=True)
    elif ev["type"] == "answer":
        print()
        for p in ev["paragraphs"]:
            print(p, "\n")
        for c in ev["citations"]:
            print(f"  [{c['n']}] {c['cite']}{', ' + c['pages'] if c['pages'] else ''}  {c['href']}")
        print(f"\n({'grounded' if ev['grounded'] else 'not grounded'}; {ev['model']}; {ev['cost']:.4f} USD; {ev['seconds']} s)")
    elif ev["type"] == "error":
        print(f"\nERROR {ev['message']} ({ev['cost']:.4f} USD)")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="trane.ask", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("index")
    p = sub.add_parser("chapters")
    p.add_argument("source", nargs="?")
    p = sub.add_parser("search")
    p.add_argument("query", nargs="+")
    p.add_argument("-k", type=int, default=6)
    p = sub.add_parser("ask")
    p.add_argument("question", nargs="+")
    p.add_argument("--album")
    p.add_argument("--track")
    p.add_argument("--at", type=float)
    p.add_argument("--route")
    p.add_argument("--model", default=agent.DEFAULT_MODEL)
    p = sub.add_parser("eval")
    p.add_argument("--models", default=",".join(EVAL_MODELS))
    p.add_argument("--only")
    a = ap.parse_args(argv)

    if a.cmd == "index":
        index.build()
    elif a.cmd == "chapters":
        db = index.connect()
        if a.source:
            for c in index.chapters(db, a.source):
                print(f"{c['chapter'] or '-':>4}  #{c['first']}-{c['last']}  {c['title']}")
        else:
            for r in index.report(db):
                print(f"{r['how']:14s} {r['chapters']:4d} chapters {r['chunks']:5d} chunks  {r['source']}")
    elif a.cmd == "search":
        if index.stale():
            print("warning: the index is missing or older than data/sources (run `index`)", file=sys.stderr)
        db = index.connect()
        catalogue = content.load_sources()
        print(agent.tool_search(db, agent.Seen(), catalogue, " ".join(a.query), a.k))
    elif a.cmd == "ask":
        ctx = {"route": a.route or ("track" if a.track else "album" if a.album else None), "album": a.album, "track": a.track,
               "player": {"album": a.album, "track": a.track, "t": a.at} if a.track and a.at is not None else {}}
        rec = asyncio.run(agent.run(" ".join(a.question), ctx, _print_answer, a.model))
        if rec.get("error"):
            sys.exit(1)
    elif a.cmd == "eval":
        from trane.ask import evaluate

        evaluate.main(a.models.split(","), a.only)


EVAL_MODELS = ["deepseek/deepseek-v4.1-flash", "z-ai/glm-5.3-flash", "google/gemini-3.8-flash"]

if __name__ == "__main__":
    main()
