"""The page the model reads before it writes a note about a track.

    uv run python -m trane.listen <album>/<track> [--from s] [--to s] [--sheet] [--window s]

Prints a compact text digest: one row per bar where the track has a form, else one row per 2 s.
`--sheet` also renders PNG sheets (spectrogram, stem lanes, beat and bar lines, horn notes) per
window and prints their paths. The model opens them as images. It reads evidence only; the
stages run in `python -m trane.evidence`.
"""

import argparse
import sys
from pathlib import Path

import numpy as np

from trane.content import GRID_KINDS
from trane.evidence import core

ROW_S = 2.0
LANE_ORDER = ["horn", "piano", "bass", "drums"]
NOTE = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def note_name(midi: int) -> str:
    return f"{NOTE[midi % 12]}{midi // 12 - 1}"


def bar_starts(form: dict, beats: list, downbeats: list, meter: int | None) -> list[float]:
    """The same rule as barStarts() in app/src/app/core/viz.ts."""
    beats = np.asarray(beats)
    if not form or not len(beats):
        return []
    bpb = max(1, round(form.get("beatsPerBar") or 4))
    anchor = float(form["anchor"])
    if len(downbeats) and bpb == meter:
        d = np.asarray(downbeats)
        d0 = int(np.abs(d - anchor).argmin())
        idx = [int(np.abs(beats - x).argmin()) for x in d[d0:]]
        k = int(np.abs(beats - anchor).argmin()) - idx[0]
        return [anchor] + [float(beats[i + k]) for i in idx[1:] if 0 <= i + k < len(beats)]
    i0 = int(np.abs(beats - anchor).argmin())
    return [anchor] + beats[i0 + bpb::bpb].tolist()


def span_bars(spans: list, beats: list, downbeats: list, meter: int | None) -> list[tuple[dict, list[float]]]:
    """Bar starts per grid span, cut at the span's end. The same rule as spanBars() in app/src/app/core/viz.ts.

    Explicit `barTimes` win over the tracked beats. Spans without a grid (`break`, `free`, `rubato`) have no bars.
    """
    out = []
    for sp in spans:
        if sp["kind"] not in GRID_KINDS:
            continue
        end = sp["end"] if sp["end"] is not None else float("inf")
        st = list(sp["barTimes"]) if sp.get("barTimes") else bar_starts(sp, beats, downbeats, meter)
        out.append((sp, [x for x in st if x < end]))
    return out


def bar_label(sp: dict, i: int) -> str:
    """c<chorus>.<bar in chorus> in a chorus span, v.<bar> in a vamp span."""
    i += (sp.get("firstBar") or 1) - 1
    if sp["kind"] == "vamp":
        return f"v.{i + 1:02d}"
    n = sp["bars"]
    return f"c{i // n + 1}.{i % n + 1:02d}"


def rows_for(spans: list, bars: list[tuple[dict, list[float]]], a: float, b: float, duration: float) -> list[tuple[float, float, str]]:
    """(start, end, label) rows. A bar is a row. Outside the bars, rows are 2 s long and carry the span kind, or "-"."""
    segs = []
    for sp, st in bars:
        end = min(sp["end"] if sp["end"] is not None else duration, duration)
        for i, x in enumerate(st):
            segs.append((x, st[i + 1] if i + 1 < len(st) else end, bar_label(sp, i)))
    segs.sort()

    def kind_at(x):
        k = "-"
        for sp in spans:
            if sp["start"] <= x:
                k = "-" if sp["kind"] in GRID_KINDS else sp["kind"]
        return k

    out, x = [], a
    for s, e, lbl in segs + [(duration, duration, None)]:
        while x < min(s, b) - 1e-6:
            y = min(x + ROW_S, s, b)
            out.append((float(x), float(y), kind_at(x)))
            x = y
        if lbl is None:
            break
        if e > a and s < b:
            out.append((float(s), float(e), lbl))
        x = max(x, e)
    return out


def digest(t: core.Track, a: float = 0.0, b: float | None = None) -> str:
    beats, curves = core.load(t, "beats"), core.load(t, "curves")
    if not curves:
        raise SystemExit(f"no evidence for {t.key}: run `uv run python -m trane.evidence {t.key}`")
    lanes, notes = core.load(t, "lanes"), core.load(t, "notes")
    truth, phase = core.load(t, "truth") or {}, core.load(t, "phase") or {}
    duration = curves["duration"]
    b = min(b if b is not None else duration, duration)
    spans = t.form
    bt = beats["beats"] if beats else []
    bars = span_bars(spans, bt, beats["downbeats"], beats["meter"]) if beats else []

    head = [f"# {t.key}  {a:.1f}-{b:.1f} s of {duration:.1f} s"]
    if beats:
        head.append(f"# beats: beat_this, tempo {beats['tempo']} bpm, meter {beats['meter']}.")
        if np.mean(curves["pulse"] or [0]) < 0.5:
            head.append("# warning: the pulse is weak over the track (free or rubato?). Tempo, meter and bars are unreliable; nothing here is verified.")
    else:
        head.append("# beats: none (run the beats stage). Rows are 2 s.")
    if spans:
        head.append("# form spans (content). bar = c<chorus>.<bar in chorus> from the span's anchor, v.<bar> in a vamp. "
                    "Each span re-anchors; rows outside a grid are 2 s and carry the span kind.")
        for sp in spans:
            end = f"{sp['end']}" if sp["end"] is not None else "end"
            grid = (f" {sp.get('bars', '')} bars, bar {sp.get('firstBar') or 1} at {sp['anchor']} s" if sp["kind"] in GRID_KINDS else "")
            by = f", anchor by {sp['anchorBy']}" if sp.get("anchorBy") else ""
            head.append(f"#   {sp['id']} {sp['start']}-{end}: {sp['kind']}{grid}{by}")
    else:
        head.append("# form: none. Rows are 2 s.")
    head.append("# active: stem families above half their own range (the separated stems). Family, not role: a head and a sax solo look alike; stems bleed.")
    head.append("# lead: a plain hint from the lanes, merged over 8 s. energy, pulse: 0..1 (pulse = steadiness of the beat).")
    if notes:
        head.append("# notes: horn-stem notes in the row (basic-pitch, approximate: about 3 in 5 match a hand transcription).")
    if truth.get("covered"):
        head.append(f"# marks: D = dataset truth ({', '.join(truth.get('sources') or [])}); S = a section start in content.")
    else:
        head.append("# marks: S = a section start in content. No dataset covers this track.")
    for sp in (phase.get("spans") or []):
        if sp["end"] is None or sp["end"] > a and sp["start"] < b:
            head.append(f"# chart phase {sp['start']}-{sp['end']}: bar 1 at {sp['bar1']} (score {sp['score']}, margin {sp['margin']}). A candidate, not checked.")

    lt = np.arange(len(lanes["lanes"]["horn"])) * lanes["step"] if lanes else None
    cstep = curves["curveStep"]
    btarr = np.asarray(bt)
    leader = (lanes or {}).get("leader", [])
    marks = [(s["start"], "S:" + (s.get("label") or s.get("kind") or s["id"])) for s in t.sections]
    if truth.get("covered"):
        marks += [(x, "D:chorus") for x in truth.get("chorus_starts") or []]
        marks += [(s["start"], "D:" + (s.get("kind") or "?")) for s in truth.get("sections") or []]

    rows = ["time    bar     lead   active               energy pulse tempo  notes         marks"]
    for s, e, label in rows_for(spans, bars, a, b, duration):
        act = "-"
        if lanes:
            m = (lt >= s) & (lt < max(e, s + lanes["step"]))
            act = ",".join(k for k in LANE_ORDER if m.any() and np.mean(np.asarray(lanes["lanes"][k])[m]) > 0.5) or "-"
        lead = next((x["kind"] for x in reversed(leader) if x["start"] <= s + 1e-6), "-")
        ci = slice(int(s / cstep), max(int(s / cstep) + 1, int(e / cstep)))
        en, pu = np.mean(curves["energy"][ci] or [0]), np.mean(curves["pulse"][ci] or [0])
        lb = btarr[(btarr >= s - 3) & (btarr <= e + 3)]
        tempo = f"{60 / np.median(np.diff(lb)):.0f}" if len(lb) > 3 else "-"
        nn = "-"
        if notes:
            ps = [n["pitch"] for n in notes["notes"] if s <= n["t"] < e]
            if ps:
                nn = f"{len(ps)} {note_name(min(ps))}-{note_name(max(ps))}"
        mk = " ".join(f"{lbl}@{x:.1f}" for x, lbl in sorted(marks) if s <= x < e)
        rows.append(f"{s:7.1f} {label:7s} {lead:6s} {act:20s} {en:6.2f} {pu:5.2f} {tempo:>5s}  {nn:13s} {mk}".rstrip())
    return "\n".join(head + rows) + "\n"


def sheet(t: core.Track, a: float, b: float) -> Path:
    """One PNG for the window [a, b]."""
    import librosa
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from trane.evidence.stages import SR, stem_file

    beats, lanes, notes = core.load(t, "beats"), core.load(t, "lanes"), core.load(t, "notes")
    y = librosa.load(t.audio, sr=SR, mono=True, offset=a, duration=b - a)[0]
    rows = [l for l in LANE_ORDER if lanes]
    fig, axes = plt.subplots(1 + len(rows), 1, figsize=(14, 3 + 0.6 * len(rows)), sharex=True, squeeze=False,
                             gridspec_kw={"height_ratios": [3] + [0.6] * len(rows)})
    axes = axes[:, 0]
    S = librosa.amplitude_to_db(np.abs(librosa.stft(y, n_fft=2048, hop_length=256)), ref=np.max)
    freqs = librosa.fft_frequencies(sr=SR, n_fft=2048)
    keep = freqs <= 4000
    axes[0].imshow(S[keep], origin="lower", aspect="auto", cmap="magma", vmin=-70, extent=[a, b, 0, freqs[keep][-1]])
    axes[0].set_ylabel("Hz")
    title = f"{t.key}  {a:.0f}-{b:.0f} s"
    if beats:
        title += "   thin: beats   thick: downbeats (beat_this)"
    if t.form and beats:
        title += "   green: bar 1 of a chorus (content form spans)"
    axes[0].set_title(title)
    if lanes:
        lt = np.arange(len(lanes["lanes"]["horn"])) * lanes["step"]
        m = (lt >= a) & (lt <= b)
        for i, k in enumerate(rows, start=1):
            axes[i].fill_between(lt[m], np.asarray(lanes["lanes"][k])[m], color=f"C{i}", step="mid")
            axes[i].set_ylim(0, 1)
            axes[i].set_ylabel(k, rotation=0, ha="right", va="center")
            axes[i].set_yticks([])
    if beats:
        bx = [x for x in beats["beats"] if a <= x <= b]
        dx = [x for x in beats["downbeats"] if a <= x <= b]
        cx = []
        for sp, st in span_bars(t.form, beats["beats"], beats["downbeats"], beats["meter"]):
            n, f = sp.get("bars") or 4, sp.get("firstBar") or 1
            cx += [x for i, x in enumerate(st) if (i + f - 1) % n == 0 and a <= x <= b]
        for ax in axes:
            top = ax is axes[0]
            for x in bx:
                ax.axvline(x, color="w" if top else "0.7", lw=0.4, alpha=0.6)
            for x in dx:
                ax.axvline(x, color="cyan" if top else "k", lw=1.2, alpha=0.8)
            for x in cx:
                ax.axvline(x, color="lime", lw=2.5, alpha=0.9)
    if (t.dir / "stems" / "bass.opus").exists():
        yb = librosa.load(stem_file(t, "bass"), sr=SR, mono=True, offset=a, duration=b - a)[0]
        f0, v, _ = librosa.pyin(yb, fmin=35, fmax=330, sr=SR, hop_length=512, frame_length=4096)
        axes[0].plot(a + librosa.times_like(f0, sr=SR, hop_length=512), np.where(v, f0, np.nan),
                     color="lime", lw=1.5, label="bass pitch (bass stem)")
    if notes:
        for n in notes["notes"]:
            if a <= n["t"] <= b:
                hz = librosa.midi_to_hz(n["pitch"])
                axes[0].plot([n["t"], n["t"] + n["dur"]], [hz, hz], color="white", lw=2)
        axes[0].plot([], [], color="white", lw=2, label="horn notes (approximate)")
    if axes[0].get_legend_handles_labels()[0]:
        axes[0].legend(loc="upper right", fontsize=8)
    axes[-1].set_xlabel("seconds (track time)")
    axes[-1].set_xticks(np.arange(np.ceil(a / 5) * 5, b + 0.1, 5))
    fig.tight_layout()
    dest = t.dir / "sheets" / f"{a:07.1f}-{b:07.1f}.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dest, dpi=80)
    plt.close(fig)
    return dest


def main(argv=None):
    p = argparse.ArgumentParser(prog="trane.listen")
    p.add_argument("track", help="<album>/<track>")
    p.add_argument("--from", dest="a", type=float, default=0.0)
    p.add_argument("--to", dest="b", type=float)
    p.add_argument("--sheet", action="store_true", help="also render PNG sheets per window")
    p.add_argument("--window", type=float, default=30.0, help="sheet window in seconds (default 30)")
    o = p.parse_args(argv)
    album, _, track = o.track.partition("/")
    try:
        t = core.track(album, track)
    except (KeyError, StopIteration):
        sys.exit(f"unknown track {o.track}")
    sys.stdout.write(digest(t, o.a, o.b))
    if o.sheet:
        dur = core.load(t, "curves")["duration"]
        b = min(o.b or dur, dur)
        for x in np.arange(o.a, b, o.window):
            print(sheet(t, float(x), float(min(x + o.window, b))))


if __name__ == "__main__":
    main()
