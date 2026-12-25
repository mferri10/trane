"""The prompt of the linking texts against a truth set (trane-a105).

`readings-truth.json` holds linking texts of the store that a session labelled by hand (round 1 before the model read them, round 2 the faults of its first run, with controls):
the pair, the source, the relations that are right (more than one where a careful reader may waver), and the players
that the text places on a record. `PYTHONPATH=. uv run python bench/connections/readings_truth.py [--ledger FILE]` reads each with
the classifier of the setting TRANE_MODELS (or `--model`) and prints what differs. It writes nothing to the store; 72 calls cost about 0.11 USD.
"""

import argparse
import concurrent.futures
import json
from pathlib import Path

from trane.v2 import provider, store
from trane.v2.connect import classify
from trane.v2.connect.core import Library

HERE = Path(__file__).parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", type=Path, default=classify.LEDGER)
    ap.add_argument("--model", help="default: the classifier of the setting TRANE_MODELS")
    a = ap.parse_args()
    lib = Library(store.reader())
    items = {(t["a"], t["b"], t["ref"]): t for t in classify.pending(lib, set())}
    truth = json.loads((HERE / "readings-truth.json").read_text())
    gone = [t for t in truth if (t["a"], t["b"], t["ref"]) not in items]
    truth = [t for t in truth if t not in gone]
    before = classify.spent(a.ledger)

    def one(t):
        try:
            return t, classify.read_one(lib, items[(t["a"], t["b"], t["ref"])], a.model or provider.model_of("classifier"), a.ledger)
        except Exception as e:  # noqa: BLE001
            return t, {"relation": f"failed: {e}", "words": "", "said": "", "facts": []}

    with concurrent.futures.ThreadPoolExecutor(len(truth) or 1) as pool:
        got = list(pool.map(one, truth))
    good = 0
    for t, r in got:
        ok = r["relation"] in t["right"]
        good += ok
        players = sorted(f"{f['record']}: {f['value']}, {f['instrument']}" for f in r["facts"] if f["kind"] == "player")
        print(f"{'ok ' if ok else 'BAD'} {t['a']} | {t['b']} {t['ref']}: {r['relation']} (right: {'/'.join(t['right'])})\n      said: {r['said']}\n"
              f"      words: {r['words']}" + (f"\n      players: {'; '.join(players)}" if players else "") + (f"\n      refused: {r['refused']}" if r.get("refused") else ""))
    mis = [(t, r) for t, r in got if t["right"] == ["misread"]]
    print(f"\n{good} of {len(got)} right; misreads found {sum(r['relation'] == 'misread' for _, r in mis)} of {len(mis)}; "
          f"true links called a misread {sum(r['relation'] == 'misread' and 'misread' not in t['right'] for t, r in got)}; "
          f"{len(gone)} no longer in the store; {classify.spent(a.ledger) - before:.4f} USD")


if __name__ == "__main__":
    main()
