"""The Ask eval: bench/ask/questions.yaml on a few models. It spends OpenRouter credit.

Each answer lands in data/ask/eval-<date>.jsonl (ignored by git). The table prints to stdout, for docs/ask.md.
Measures per model: checked-citation rate (marks kept / marks written), grounded answers on the literature and
moment questions, checked time links on the moment questions, correct refusals on the questions the literature
cannot answer, cost and seconds per question. The numbers do not judge the prose: read the answers too.
"""

import asyncio
import datetime
import json
import re

import yaml

from trane import content
from trane.ask import agent

QUESTIONS = content.ROOT / "bench" / "ask" / "questions.yaml"
REFUSAL = agent.REFUSAL


def refused(ans: dict) -> bool:
    return not ans.get("grounded") or bool(REFUSAL.search(" ".join(ans.get("paragraphs", [])[:1])))


async def one(model_id: str, q: dict) -> dict:
    events = []
    rec = await agent.run(q["question"], q.get("context") or {}, events.append, model_id)
    end = events[-1] if events else {}
    ans = end if end.get("type") == "answer" else {}
    times = sum(len(re.findall(r"\]\(#/album/", p)) for p in ans.get("paragraphs", []))
    return {"model": model_id, "id": q["id"], "kind": q["kind"], "question": q["question"], "error": rec.get("error"),
            "grounded": bool(ans.get("grounded")), "refused": refused(ans) if ans else False, "kept": rec.get("kept", 0),
            "dropped": rec.get("dropped", 0), "times": times, "cost": rec["cost"], "seconds": rec["seconds"],
            "steps": len(rec["steps"]), "paragraphs": ans.get("paragraphs", []), "citations": ans.get("citations", []),
            "raw": rec.get("raw", "")}


async def model_run(model_id: str, qs: list) -> list:
    out = []
    for q in qs:
        r = await one(model_id, q)
        print(f"{model_id:32} {q['id']:22} {'ERR ' + r['error'] if r['error'] else ('grounded' if r['grounded'] else 'not grounded')}"
              f"  kept {r['kept']} dropped {r['dropped']}  {r['cost']:.4f} USD  {r['seconds']} s", flush=True)
        out.append(r)
    return out


def table(rows: list, models: list) -> str:
    lines = ["| Model | Checked-citation rate | Grounded (lit + moment) | Moment answers with a checked time | Correct refusals | "
             "Errors | Mean cost per question | Mean seconds |", "|---|---|---|---|---|---|---|---|"]
    for m in models:
        rs = [r for r in rows if r["model"] == m]
        kept, dropped = sum(r["kept"] for r in rs), sum(r["dropped"] for r in rs)
        answerable = [r for r in rs if r["kind"] != "none"]
        moment = [r for r in rs if r["kind"] == "moment"]
        none = [r for r in rs if r["kind"] == "none"]
        rate = f"{kept / (kept + dropped):.0%} ({kept}/{kept + dropped})" if kept + dropped else "n/a"
        lines.append(
            f"| {m} | {rate} | {sum(r['grounded'] for r in answerable)}/{len(answerable)} | "
            f"{sum(r['times'] > 0 for r in moment)}/{len(moment)} | {sum(r['refused'] and not r['error'] for r in none)}/{len(none)} | "
            f"{sum(bool(r['error']) for r in rs)} | {sum(r['cost'] for r in rs) / len(rs):.4f} USD | "
            f"{sum(r['seconds'] for r in rs) / len(rs):.1f} |")
    return "\n".join(lines)


def main(models: list, only: str | None = None):
    qs = yaml.safe_load(QUESTIONS.read_text())
    if only:
        qs = [q for q in qs if q["id"] == only]
    rows = [r for rs in asyncio.run(_all(models, qs)) for r in rs]
    out = agent.LOG.parent / f"eval-{datetime.date.today().isoformat()}.jsonl"
    with out.open("a") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print()
    print(table(rows, models))
    print(f"\nanswers: {out}")


async def _all(models, qs):
    return await asyncio.gather(*(model_run(m, qs) for m in models))
