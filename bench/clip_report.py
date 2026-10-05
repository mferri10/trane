"""Summarise the clip results: one row per model or reader, averaged over its windows.

Run: uv run python clip_report.py
"""

import json
from collections import defaultdict

import numpy as np

from common import DATA

KEYS = ["who_acc", "change_hit3s", "change_err_s", "false_changes", "tempo_ok", "tempo_ok_octave", "bar1_hit"]


def main():
    res = json.loads((DATA / "llm" / "clip_results.json").read_text())
    rows = defaultdict(lambda: defaultdict(list))
    fails = defaultdict(int)
    for key, r in res.items():
        who = key.split("|")[0]
        if "score" not in r:
            fails[who] += 1
            continue
        rows[who]["n"].append(1)
        for k in KEYS:
            v = r["score"].get(k)
            if v is not None:
                rows[who][k].append(float(v))
    spend = defaultdict(float)
    led = DATA / "llm" / "spend.jsonl"
    for l in led.read_text().splitlines() if led.exists() else []:
        j = json.loads(l)
        spend[j["model"].split("/")[-1]] += j.get("cost") or 0
    print(f"{'who':22s} {'n':>3s} " + " ".join(f"{k:>15s}" for k in KEYS) + "  fails  usd")
    for who, d in sorted(rows.items()):
        cells = [f"{np.median(d[k]) if k == 'change_err_s' else np.mean(d[k]):15.2f}" if d[k] else f"{'':>15s}" for k in KEYS]
        print(f"{who:22s} {len(d['n']):3d} " + " ".join(cells) + f"  {fails[who]:5d}  {spend.get(who, 0):.3f}")
    print(f"total spend: {sum(spend.values()):.3f} USD")


if __name__ == "__main__":
    main()
