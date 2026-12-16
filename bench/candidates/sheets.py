"""Picture sheets and text digests: what a model reads when it cannot hear.

Run from bench/: uv run python candidates/sheets.py [track-id ...]
Needs stems (candidates/stems.py), pred/stems (stem_lanes.py) and pred/beat_this.

For each clip window of candidates/audio_llm.windows() it writes, under data/bench/sheets/<track>/:
  <start>.png  spectrogram (0-4 kHz), one lane per stem, beat lines, bar lines, absolute seconds
  <start>.txt  one row per 2 s: time, bar count, active stems, bass note, loudness, local tempo
The windows match the audio-model clips, so the blind reader answers the same questions.
"""

import sys
from pathlib import Path

import librosa
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from candidates.audio_llm import windows  # noqa: E402
from common import DATA, SR, load_audio, load_pred, load_truth, tracks  # noqa: E402

OUT = DATA / "sheets"
LANES = ["horn", "piano", "bass", "drums"]
NOTE = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def bass_notes(tid: str, a: float, b: float):
    y = librosa.load(DATA / "stems" / "htdemucs_6s" / tid / "bass.flac", sr=SR, mono=True, offset=a, duration=b - a)[0]
    f0, v, _ = librosa.pyin(y, fmin=35, fmax=330, sr=SR, hop_length=512, frame_length=4096)
    t = a + librosa.times_like(f0, sr=SR, hop_length=512)
    return t, np.where(v, f0, np.nan)


def render(t: dict, start: float, dur: float) -> None:
    tid = t["id"]
    st, bt = load_pred("lanes@htdemucs_6s", tid), load_pred("beat_this", tid)
    y = load_audio(t)
    a, b = start, start + dur
    seg = y[int(a * SR):int(b * SR)]
    beats = np.array([x for x in bt["beats"] if a <= x <= b])
    down = np.array([x for x in bt["downbeats"] if a <= x <= b])
    all_down = np.array(bt["downbeats"])
    lanes = {k: np.array(st["lanes"][k]) for k in LANES}
    lt = np.arange(len(lanes["horn"])) * st["step"]
    m = (lt >= a) & (lt <= b)
    bt_t, bf0 = bass_notes(tid, a, b)

    fig, axes = plt.subplots(1 + len(LANES), 1, figsize=(14, 7), sharex=True,
                             gridspec_kw={"height_ratios": [3] + [0.6] * len(LANES)})
    S = librosa.amplitude_to_db(np.abs(librosa.stft(seg, n_fft=2048, hop_length=256)), ref=np.max)
    freqs = librosa.fft_frequencies(sr=SR, n_fft=2048)
    keep = freqs <= 4000
    axes[0].imshow(S[keep], origin="lower", aspect="auto", cmap="magma", vmin=-70,
                   extent=[a, b, 0, freqs[keep][-1]])
    axes[0].set_ylabel("Hz")
    axes[0].set_title(f"{tid}  {a:.0f}-{b:.0f} s   thin lines: beats   thick lines: bar 1 of each bar (beat_this)")
    for i, k in enumerate(LANES, start=1):
        axes[i].fill_between(lt[m], lanes[k][m], color="C%d" % i, step="mid")
        axes[i].set_ylim(0, 1)
        axes[i].set_ylabel(k, rotation=0, ha="right", va="center")
        axes[i].set_yticks([])
    for ax in axes:
        for x in beats:
            ax.axvline(x, color="w" if ax is axes[0] else "0.7", lw=0.4, alpha=0.6)
        for x in down:
            ax.axvline(x, color="cyan" if ax is axes[0] else "k", lw=1.2, alpha=0.8)
    axes[0].plot(bt_t, np.nan_to_num(bf0, nan=np.nan), color="lime", lw=1.5, label="bass pitch (bass stem)")
    axes[0].legend(loc="upper right", fontsize=8)
    axes[-1].set_xlabel("seconds (track time)")
    axes[-1].set_xticks(np.arange(np.ceil(a / 5) * 5, b + 0.1, 5))
    fig.tight_layout()
    dest = OUT / tid / f"{start:.1f}.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dest, dpi=80)
    plt.close(fig)

    # Text digest
    rms = librosa.feature.rms(y=y, hop_length=512)[0]
    rt = librosa.times_like(rms, sr=SR, hop_length=512)
    rows = [f"# {tid}, {a:.1f}-{b:.1f} s. One row per 2 s. bar = bar count from the track start (beat_this downbeats).",
            "# active = stems above half their own range. bass = most common bass-stem note. tempo = from beat_this beats.",
            "time   bar  active               bass  loud  tempo"]
    for x in np.arange(a, b, 2.0):
        k = (lt >= x) & (lt < x + 2)
        act = [s for s in LANES if k.any() and lanes[s][k].mean() > 0.5]
        bk = (bt_t >= x) & (bt_t < x + 2) & ~np.isnan(bf0)
        bn = NOTE[int(np.bincount((np.round(librosa.hz_to_midi(bf0[bk])) % 12).astype(int), minlength=12).argmax())] if bk.any() else "-"
        bar = int(np.searchsorted(all_down, x + 1e-3))
        lb = np.array([q for q in bt["beats"] if x - 3 <= q <= x + 5])
        tempo = f"{60 / np.median(np.diff(lb)):.0f}" if len(lb) > 3 else "-"
        loud = rms[(rt >= x) & (rt < x + 2)].mean() / (rms.max() + 1e-9)
        rows.append(f"{x:6.1f} {bar:4d}  {','.join(act) or '-':20s} {bn:>4s}  {loud:4.2f}  {tempo:>5s}")
    (OUT / tid / f"{start:.1f}.txt").write_text("\n".join(rows) + "\n")


def main(ids):
    for t in tracks():
        if ids and t["id"] not in ids:
            continue
        try:
            tr = load_truth(t["id"])
        except FileNotFoundError:
            continue
        if not load_pred("lanes@htdemucs_6s", t["id"]) or not load_pred("beat_this", t["id"]):
            print(f"{t['id']}: needs stems and beat_this first")
            continue
        for start, dur in windows(tr):
            render(t, start, dur)
            print(f"{t['id']} {start}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
