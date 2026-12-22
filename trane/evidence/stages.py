"""The evidence stages. Each returns the JSON that `core.run` writes to <stage>.json.

stems   six parts from one mix: BS-RoFormer SW, made on the machine with the graphics card and taken from
        TRANE_STEMS_FROM, or the separator that TRANE_SEPARATOR names (htdemucs_6s runs at home, in the ML venv).
        Six mono Opus files under stems/. The WAV is deleted.
beats   beat_this beats and downbeats (ML venv), plus tempo and meter.
curves  librosa on the mix: waveform peaks, energy, pulse clarity, local tempo, percussive share.
lanes   who plays: activity 0..1 per stem family in 0.5 s steps, and a leader hint.
levels  how loud each stem family is, in dB: it tells a part that plays from the leak of the separation.
notes   basic-pitch on the horn stem, one line. Approximate.
truth   imported dataset truth for the few tracks a dataset covers (bench/truth), with the
        hand-transcribed solo notes (WJazzD), aligned to our audio.
phase   candidate bar-1 phases per span from a known chord chart. See phase.py.
hearing the section map of a hearing model: where the music changes, who leads, what is heard. See hearing.py.
        A paid stage: one model call per track. It runs only when it is named, with a budget in
        TRANE_HEARING_BUDGET_USD.
features the measured features: named measures that a listener can hear, each as one value and a curve, with its
        method and its source. Only the measures that the bench proved. See features.py.
embed   one embedding of the mix and of each family of stems (ML venv). Its own file. See _ml.py.
"""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import librosa
import numpy as np
import yaml

from trane import content
from trane.content import ROOT
from trane.evidence import phase as phase_mod
from trane.evidence import core as core_mod
from trane.evidence.core import Track, load, ml, stage

SR = 22050
HOP = 512
PEAK_BINS = 1600
CURVE_STEP = 0.5  # seconds per point for the slow curves
LANE_STEP = 0.5
STEM_NAMES = ["drums", "bass", "piano", "guitar", "vocals", "other"]
LANES = ["horn", "piano", "bass", "drums"]
BENCH = ROOT / "bench"


def _resample_curve(values, frame_times, duration):
    grid = np.arange(0, duration, CURVE_STEP)
    return np.interp(grid, frame_times, values).round(3).tolist()


def load_mix(t: Track, sr: int = SR) -> np.ndarray:
    """The audio of the track, mono. A file that the reader gives up on (an mp3 with a damaged frame) goes
    through ffmpeg first, which skips the damage."""
    try:
        return librosa.load(t.audio, sr=sr, mono=True)[0]
    except Exception:  # noqa: BLE001  (libsndfile and audioread raise their own kinds)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(t.audio), "-vn", "-ac", "1", f"{tmp}/track.wav"], check=True)
            return librosa.load(f"{tmp}/track.wav", sr=sr, mono=True)[0]


def stem_file(t: Track, name: str) -> Path:
    return t.dir / "stems" / f"{name}.opus"


# The separator since trane-a87 (Marco, 2026-12-16: "let's use ayler, that's what it's there for"). It needs a
# graphics card, so its stems come from that machine (TRANE_STEMS_FROM). TRANE_SEPARATOR=htdemucs_6s goes back to
# Demucs, which runs at home on the processor.
SEPARATOR = "bs-roformer-sw"


def separator() -> str:
    return os.environ.get("TRANE_SEPARATOR", SEPARATOR)


def stems_from(t: Track) -> Path | None:
    """The folder with stems of this track that another machine made (TRANE_STEMS_FROM/<track key>/), if any.
    The stems of a separator that needs a graphics card come this way: bench/candidates/stems.py makes them on
    that machine, and its run.json names the separator."""
    root = os.environ.get("TRANE_STEMS_FROM")
    d = Path(root) / t.key if root else None
    return d if d and (d / "run.json").exists() and all(list(d.glob(f"{n}.*")) for n in STEM_NAMES) else None


@stage("stems", 2)
def stems(t: Track) -> dict:
    """Version 2 (trane-a87): the audio is decoded once, by ffmpeg, before the separator reads it. The stems of
    version 1 came 25 ms after the audio on every mp3 file."""
    made = stems_from(t)
    if made:
        src, model = made, json.loads((made / "run.json").read_text())["separator"]
    else:
        src, model = t.dir / "stems-wav", separator()
        ml("stems", str(t.audio), str(src), model)
    dest = t.dir / "stems"
    dest.mkdir(parents=True, exist_ok=True)
    for name in STEM_NAMES:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(next(src.glob(f"{name}.*"))),
                        "-ac", "1", "-c:a", "libopus", "-b:a", "40k", str(stem_file(t, name))], check=True)
    if not made:
        shutil.rmtree(src)
    return {"model": model, "stems": STEM_NAMES, "format": "opus mono 40k", "decode": "ffmpeg"}


def tempo_meter(beats: list[float], downbeats: list[float]) -> tuple[float | None, int | None]:
    b = np.asarray(beats)
    tempo = round(float(60 / np.median(np.diff(b))), 1) if len(b) > 2 else None
    if len(downbeats) < 3:
        return tempo, None
    per_bar = [int(((b >= x) & (b < y)).sum()) for x, y in zip(downbeats, downbeats[1:])]
    return tempo, int(np.median(per_bar))


@stage("beats", 1)
def beats(t: Track) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".json") as f:
        ml("beats", str(t.audio), f.name)
        d = json.loads(Path(f.name).read_text())
    d["tempo"], d["meter"] = tempo_meter(d["beats"], d["downbeats"])
    d["source"] = "beat_this"
    return d


@stage("curves", 1)
def curves(t: Track) -> dict:
    """The original librosa analysis, minus the grid. Its librosa beats stay as a fallback."""
    y = load_mix(t)
    sr = SR
    duration = len(y) / sr

    # Waveform peaks (max abs per bin), normalised to the loudest bin.
    bins = np.array_split(np.abs(y), PEAK_BINS)
    peaks = np.array([b.max() if len(b) else 0.0 for b in bins])
    peaks = (peaks / (peaks.max() or 1)).round(3).tolist()

    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    frame_times = librosa.frames_to_time(np.arange(len(onset_env)), sr=sr, hop_length=HOP)

    tempo, beat_frames = librosa.beat.beat_track(
        onset_envelope=onset_env, sr=sr, hop_length=HOP, tightness=120
    )
    lbeats = librosa.frames_to_time(beat_frames, sr=sr, hop_length=HOP).round(3).tolist()

    # Local tempo from a sliding tempogram (6 s windows).
    win = int(6 * sr / HOP)
    tg = librosa.feature.tempogram(onset_envelope=onset_env, sr=sr, hop_length=HOP, win_length=win)
    local_tempo = librosa.feature.tempo(
        onset_envelope=onset_env, sr=sr, hop_length=HOP, aggregate=None, ac_size=8
    )

    # Pulse steadiness: does the dominant tempo stay put? Take the strongest
    # tempogram lag per frame, fold octaves (so half/double time count as the same
    # pulse), and measure how concentrated that phase is over a 12 s window.
    # Calibrated on this library: Rollins swing ~0.95-1.0, Ayler ~0.4, drum solos
    # that play across the beat dip in between.
    lags_bpm = librosa.tempo_frequencies(tg.shape[0], sr=sr, hop_length=HOP)
    band = (lags_bpm > 60) & (lags_bpm < 300)
    dominant = lags_bpm[band][tg[band].argmax(axis=0)]
    ph = np.exp(2j * np.pi * (np.log2(dominant) % 1))
    w = int(12 * sr / HOP)
    resultant = np.abs(np.convolve(ph, np.ones(w) / w, mode="same"))
    clarity = np.clip((resultant - 0.3) / 0.65, 0, 1)

    # Texture: share of energy in the percussive layer (drum solos spike here).
    S = np.abs(librosa.stft(y, hop_length=HOP))
    H, P = librosa.decompose.hpss(S)
    h_e, p_e = (H**2).sum(axis=0), (P**2).sum(axis=0)
    perc = p_e / (h_e + p_e + 1e-9)
    perc = np.convolve(perc, np.ones(43) / 43, mode="same")
    rms = librosa.feature.rms(S=S, hop_length=HOP)[0]
    rms = np.convolve(rms, np.ones(43) / 43, mode="same")
    rms = rms / (rms.max() or 1)

    # Candidate section boundaries: novelty on a beat-free MFCC self-similarity.
    mfcc = librosa.feature.mfcc(y=y, sr=sr, hop_length=HOP, n_mfcc=13)
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP)
    feats = np.vstack([librosa.util.normalize(mfcc, axis=1), chroma])
    pooled = librosa.util.sync(feats, np.arange(0, feats.shape[1], int(2 * sr / HOP)))
    k = max(4, int(duration // 35))
    bounds = librosa.segment.agglomerative(pooled, k)
    bound_times = (bounds * 2.0).round(1).tolist()

    tt = frame_times[: len(clarity)]
    return {
        "duration": round(duration, 3),
        "peaks": peaks,
        "curveStep": CURVE_STEP,
        "localTempo": _resample_curve(local_tempo[: len(tt)], tt, duration),
        "pulse": _resample_curve(clarity, tt, duration),
        "percussive": _resample_curve(perc[: len(tt)], tt, duration),
        "energy": _resample_curve(rms[: len(tt)], tt, duration),
        "boundaries": [b for b in bound_times if b > 0],
        "librosaTempo": round(float(np.atleast_1d(tempo)[0]), 1),
        "librosaBeats": lbeats,
    }


def stem_rms(t: Track) -> dict[str, np.ndarray]:
    hop = int(LANE_STEP * SR)
    out = {}
    for name in STEM_NAMES:
        y = librosa.load(stem_file(t, name), sr=SR, mono=True)[0]
        out[name] = librosa.feature.rms(y=y, frame_length=2 * hop, hop_length=hop)[0]
    n = min(len(v) for v in out.values())
    out = {k: v[:n] for k, v in out.items()}
    out["horn"] = np.sqrt(out.pop("other") ** 2 + out.pop("vocals") ** 2 + out.pop("guitar") ** 2)
    return out


def activity(rms: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Activity 0..1 per stem: loudness in dB between the stem's 10th and 95th percentile."""
    act = {}
    for k, v in rms.items():
        db = 20 * np.log10(v + 1e-6)
        lo, hi = np.percentile(db, 10), np.percentile(db, 95)
        act[k] = np.clip((db - lo) / (hi - lo + 1e-6), 0, 1)
    return act


def leader(act: dict[str, np.ndarray], step: float = LANE_STEP) -> list[dict]:
    """A plain hint, not a label: a horn above half its range leads, else the piano, else the
    louder of bass and drums. Runs shorter than 8 s merge into a neighbour."""
    from scipy.ndimage import median_filter

    sm = {k: median_filter(v, size=9) for k, v in act.items()}  # 4.5 s smoothing
    n = len(sm["horn"])
    lead = []
    for i in range(n):
        if sm["horn"][i] > 0.55:
            lead.append("horn")
        elif sm["piano"][i] > 0.55:
            lead.append("piano")
        elif sm["drums"][i] > sm["bass"][i]:
            lead.append("drums")
        else:
            lead.append("bass")
    runs, start = [], 0
    for i in range(1, n + 1):
        if i == n or lead[i] != lead[start]:
            runs.append([start, i, lead[start]])
            start = i
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for j, (a, b, k) in enumerate(runs):
            if (b - a) * step < 8:
                tgt = j - 1 if j > 0 else j + 1
                runs[tgt][0], runs[tgt][1] = min(runs[tgt][0], a), max(runs[tgt][1], b)
                runs.pop(j)
                changed = True
                break
        merged = []
        for r in runs:
            if merged and merged[-1][2] == r[2]:
                merged[-1][1] = r[1]
            else:
                merged.append(r)
        runs = merged
    return [{"start": round(a * step, 2), "kind": k} for a, b, k in runs]


def made_by(t: Track) -> str:
    """The separator that made the stems of this track: "demucs" as before trane-a87, or the name of the other model."""
    model = (load(t, "stems") or {}).get("model") or "htdemucs_6s"
    return "demucs" if model.startswith("htdemucs") else model


@stage("lanes", 1, needs=("stems",))
def lanes(t: Track) -> dict:
    act = activity(stem_rms(t))
    return {"step": LANE_STEP, "lanes": {k: np.round(act[k], 2).tolist() for k in LANES},
            "leader": leader(act), "source": made_by(t)}


LEVEL_SR = 8000


def loudness(y: np.ndarray, sr: int = LEVEL_SR) -> float:
    """The loudness of the loud moments: the 95th percentile of the RMS of half a second, in dB. -120 is silence."""
    n = max(1, len(y) // int(LANE_STEP * sr))
    y = np.resize(y, int(LANE_STEP * sr)) if len(y) < int(LANE_STEP * sr) else y[: n * int(LANE_STEP * sr)]
    rms = np.sqrt((y.reshape(n, -1).astype(np.float64) ** 2).mean(axis=1) + 1e-12)
    return round(float(20 * np.log10(np.percentile(rms, 95))), 1)


@stage("levels", 1, needs=("stems",))
def levels(t: Track) -> dict:
    """The loudness of each family. A lane is scaled to its own loudest moment, so a stem that holds only the leak of
    the separation draws as a full part; its level says that nothing plays (trane-a110)."""
    db = {}
    for name in STEM_NAMES:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-threads", "1", "-i", str(stem_file(t, name)), "-ac", "1", "-ar", str(LEVEL_SR),
                              "-f", "f32le", "-"], check=True, capture_output=True).stdout
        db[name] = loudness(np.frombuffer(raw, np.float32))
    db["horn"] = max(db.pop("other"), db.pop("vocals"), db.pop("guitar"))
    return {"levels": {k: db[k] for k in LANES}, "source": made_by(t)}


@stage("notes", 1, needs=("stems",))
def notes(t: Track) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".json") as f:
        ml("notes", f.name, str(stem_file(t, "other")), str(stem_file(t, "vocals")))
        d = json.loads(Path(f.name).read_text())
    return {**d, "source": "basic-pitch", "approximate": True}


def bench_id(t: Track) -> str | None:
    """The bench truth id whose audio is this track's file, if any."""
    try:
        rel = str(t.audio.relative_to(content.MUSIC_ROOT))
    except ValueError:
        return None
    for b in yaml.safe_load((BENCH / "tracks.yaml").read_text())["tracks"]:
        if b["audio"] == rel and not b.get("no_truth") and (BENCH / "truth" / f"{b['id']}.json").exists():
            return b["id"]
    return None


TRUTH_KEYS = ["sources", "beats", "downbeats", "chorus_starts", "sections", "solos", "solo_notes", "bars", "disputed",
              "downbeat_uncertain"]


@stage("truth", 2)
def truth(t: Track) -> dict:
    bid = bench_id(t)
    if not bid:
        return {"covered": False}
    tr = json.loads((BENCH / "truth" / f"{bid}.json").read_text())
    return {"covered": True, "source": "dataset", "bench": bid, **{k: tr.get(k) for k in TRUTH_KEYS}}


@stage("phase", 2, needs=("beats",))
def phase(t: Track) -> dict:
    """Bar-1 candidates for each chorus span with a chart of one chord per bar. Content edits to the
    spans do not make this stage stale: re-run it with `--stages phase --force` after a span moves.

    When the span's beats per bar equals the tracked meter, the bar grid is the tracked downbeats and
    the chart picks only which downbeat is bar 1. That keeps the candidate on the app's bar rule."""
    spans = [s for s in t.form if s["kind"] == "chorus" and s.get("chords") and len(s["chords"]) == s.get("bars")]
    if not spans:
        return {"applicable": False, "reason": "no chorus span with a chord chart of one chord per bar"}
    b = load(t, "beats")
    chroma, ct = phase_mod.bar_chroma_source(load_mix(t), SR)
    out = []
    for sp in spans:
        end = sp["end"] if sp["end"] is not None else float("inf")
        on_downbeats = bool(b["downbeats"]) and round(sp["beatsPerBar"]) == b["meter"]
        grid, meter = (b["downbeats"], 1) if on_downbeats else (b["beats"], round(sp["beatsPerBar"]))
        for c in phase_mod.candidates(chroma, ct, grid, meter, sp["chords"], [(sp["start"], end)]):
            out.append({"span": sp["id"], "grid": "downbeats" if on_downbeats else "beats", **c})
    return {"applicable": True, "source": "chart-chroma", "spans": out}


@stage("hearing", 1, paid=True)
def hearing(t: Track) -> dict:
    """One call to the hearing reader for the section map of the whole track. The instrument list comes from the
    credits of the store of the new version. The call writes a line in data/evidence/hearing-ledger.jsonl, and no
    call starts once that ledger holds the budget."""
    from trane.evidence import core, hearing as H
    from trane.v2 import store

    cap = H.budget()
    if cap <= 0:
        raise core.Stop("the hearing stage costs money: set TRANE_HEARING_BUDGET_USD to its budget in USD")
    return H.hear(t.audio, H.audio_seconds(t.audio), H.track_instruments(store.reader(), t.key), ledger=H.ledger_path(), cap=cap, key=t.key)


FAMILY_STEMS = {"horn": ("other", "vocals", "guitar"), "piano": ("piano",), "bass": ("bass",), "drums": ("drums",)}


def families(t: Track) -> dict[str, np.ndarray]:
    """The four families of stems as signals at the sample rate of the measures."""
    from trane.evidence import features as F

    out = {}
    for fam, names in FAMILY_STEMS.items():
        ys = [librosa.load(stem_file(t, n), sr=F.SR, mono=True)[0] for n in names]
        n = min(len(y) for y in ys)
        out[fam] = sum(y[:n] for y in ys)
    return out


@stage("features", 1, needs=("stems", "beats"), wants=("hearing", "notes"))
def features(t: Track) -> dict:
    """The measures of trane/evidence/features.py that the bench proved (`features.PROVEN`). The section map of
    the `hearing` stage gives the lead shares, when it is there; without it they are absent. A value that cannot
    be measured is absent with its reason, never zero."""
    from trane.evidence import features as F

    mix = load_mix(t, F.SR)
    fam = families(t)
    n = min([len(mix)] + [len(y) for y in fam.values()])
    mix, fam = mix[:n], {k: y[:n] for k, y in fam.items()}
    hear, notes, b = load(t, "hearing"), load(t, "notes"), load(t, "beats")
    m = F.measures(fam, mix, np.array(b["beats"]), n / F.SR, sections=(hear or {}).get("sections"),
                   horn_notes=[x["t"] for x in notes["notes"]] if notes else None)
    if "lead_share" not in m:
        m["lead_share"] = {"value": None, "absent": "no section map: the hearing stage did not run"}
    return {"duration": round(n / F.SR, 2), "separator": (load(t, "stems") or {}).get("model"), "sr": F.SR,
            "measures": {k: F.shipped(k, v) for k, v in m.items() if F.proven(k)}}


def embedder() -> str:
    from trane.evidence import features as F

    return os.environ.get("TRANE_EMBEDDER", F.EMBEDDER)


@stage("embed", 1, needs=("stems",))
def embed(t: Track) -> dict:
    """One vector for the mix and one for each family of stems, from the open music model that the bench chose
    (`features.EMBEDDER`; TRANE_EMBEDDER names another one of _ml.EMBEDDERS). A family that is silent on the
    whole track has no vector. On the processor the model runs about 10 times faster than the music plays, over
    five parts. TRANE_EMBED_FROM names a folder of vectors that a machine with a graphics card made from the same
    stems (`<track key>.json`); the stage takes a track from there when it is there."""
    import soundfile as sf

    made = os.environ.get("TRANE_EMBED_FROM")
    if made and (Path(made) / f"{t.key}.json").exists():  # bench/candidates/embed.py --evidence, on a graphics card
        d = json.loads((Path(made) / f"{t.key}.json").read_text())
        if d.get("model") == embedder():
            return d
    with tempfile.TemporaryDirectory() as tmp:
        args = [f"mix={t.audio}"]
        for fam, y in families(t).items():
            sf.write(f"{tmp}/{fam}.wav", y, 22050)
            args.append(f"{fam}={tmp}/{fam}.wav")
        out = Path(tmp) / "embed.json"
        ml("embed", embedder(), str(out), *args, python=core_mod.ML_EMBED_PYTHON)
        return json.loads(out.read_text())
