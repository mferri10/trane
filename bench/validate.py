"""Check each WJazzD alignment against chance and print the bar-phase agreements.

The note score at the chosen offset is compared with the scores at 400 wrong offsets
(5 to 60 s away). A real match stands many standard deviations above them.
"""

import sys

import numpy as np

import truth as T
from common import load_audio, load_truth, track, tracks


def main(ids):
    for tid in ids:
        t = track(tid)
        if "wjazzd" not in t:
            continue
        tr = load_truth(tid)
        S = T.salience(load_audio(t))
        fps = T.SR / T.HOP
        Smax = np.maximum(S, np.maximum(np.roll(S, 1, 0), np.roll(S, -1, 0)))
        for m in tr["maps"]["wjazzd"]:
            notes = T.wj_solo(m["melid"])["notes"]
            keep = (notes[:, 1] >= T.FMIN_MIDI) & (notes[:, 1] < T.FMIN_MIDI + T.N_SEMI)
            on, p = notes[keep, 0], notes[keep, 1]
            rows = np.clip(np.round((p - 12 * np.log2(m["a"]) - T.FMIN_MIDI) * T.BINS_PER_SEMI).astype(int), 0, S.shape[0] - 1)

            def score(b):
                f = np.round((m["a"] * on + b) * fps).astype(int)
                ok = (f >= 0) & (f < S.shape[1])
                return Smax[rows[ok], f[ok]].mean()

            rng = np.random.default_rng(0)
            null = [score(m["b"] + s * d) for s, d in zip(rng.choice([-1, 1], 400), rng.uniform(5, 60, 400))]
            z = (score(m["b"]) - np.mean(null)) / np.std(null)
            print(f"{tid:12s} {m['melid']:4d} score {score(m['b']):.2f}  null {np.mean(null):.2f}±{np.std(null):.2f}  z={z:.1f}")
        print(f"{tid:12s} bar phase: {tr['maps'].get('bar_phase')}")


if __name__ == "__main__":
    main(sys.argv[1:] or [t["id"] for t in tracks()])
