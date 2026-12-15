"""The clip set of the listening bench: what every reader hears, and the truth of each clip.

Run from bench/: uv run python clips.py            (needs the ML venv for the Demucs mutes)
                 uv run python clips.py full       (whole tracks, for the section map and the form)

Three kinds of track (tracks.yaml):
  dataset  the five tracks with dataset truth (bench/truth): three 60 s clips each
  samba    JazzSAMBA songs, mixed here from their stems: two 60 s clips each. Truth by construction
  free     Ghosts, Brilliant Corners and the two free tracks: two 60 s clips each, no truth

The first clip of every track also gets the four edits of doctor.py:
  cut    the first 10 s removed          swap   the two halves swapped
  speed  5 % faster (resampled)          mute   one instrument silent from 20 s to 50 s
A mute on a JazzSAMBA song subtracts the true stem. A mute on a record subtracts a Demucs stem.

Writes data/bench/clips/: <clip>.wav (what the code reads), <clip>.mp3 (64 kb/s mono, what a model
hears), <clip>.json (the truth, on the clip's own timeline) and manifest.json. `full` writes
<track>.full.mp3, its truth (with chorus_bars and form) and full.json.

A truth holds (absent when nobody knows it):
  dur, lineup, pulse, meter
  lead        [{start, end, kind}]   kind: head, sax, trumpet, piano, bass, drums, trade
  disputed    [[a, b]]               spans where the leader is not scored
  playing     {instrument: [[a, b]]} when each instrument sounds (JazzSAMBA only: from its stem)
  beats, chords [{t, chord}], bass_notes [{t, pitch}] (hand-transcribed, WJazzD only)
  edit        what doctor.py changed
"""

import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
import yaml

import doctor
from common import BENCH, DATA, DATASETS, MUSIC, load_truth, write_json

CLIPS = DATA / "clips"
SAMBA = DATASETS / "jazzsamba" / "JazzSAMBA"
SR = doctor.SR
DUR = 60.0
CUT_S, SPEED, SWAP_AT, MUTE = 10.0, 1.05, 30.0, (20.0, 50.0)
ML_PYTHON = Path(os.environ.get("TRANE_ML_PYTHON", Path.home() / ".local/share/trane/ml/bin/python"))
GENTLE = ["nice", "-n", "19", "taskset", "-c", "0-9"]  # leave the machine usable

WJ_CODES = {"ts": "sax", "as": "sax", "ss": "sax", "bs": "sax", "tp": "trumpet", "tb": "trombone", "p": "piano",
            "b": "bass", "dr": "drums", "g": "guitar", "vib": "vibes", "cl": "clarinet", "fl": "flute"}


def catalogue() -> dict:
    return yaml.safe_load((BENCH / "tracks.yaml").read_text())


def _r(x) -> float:
    return round(float(x), 3)


# ------------------------------------------------------------------ audio

def decode(src: Path, start: float, dur: float) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
           "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, check=True, capture_output=True).stdout, dtype=np.float32).copy()


def write_clip(cid: str, y: np.ndarray) -> None:
    CLIPS.mkdir(parents=True, exist_ok=True)
    wav = CLIPS / f"{cid}.wav"
    sf.write(wav, np.clip(y, -1, 1), SR, subtype="PCM_16")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-ac", "1", "-b:a", "64k",
                    "-map_metadata", "-1", str(CLIPS / f"{cid}.mp3")], check=True)


def demucs_stem(y: np.ndarray, name: str, cid: str) -> np.ndarray:
    """One Demucs htdemucs_6s stem of a clip, mono, cached."""
    cache = CLIPS / "stems" / cid
    if not (cache / f"{name}.wav").exists():
        with tempfile.TemporaryDirectory() as tmp:
            sf.write(f"{tmp}/in.wav", y, SR)
            subprocess.run([*GENTLE, str(ML_PYTHON), "-m", "demucs", "-n", "htdemucs_6s", "-d", "cpu",
                            "-o", tmp, "--filename", "{stem}.{ext}", f"{tmp}/in.wav"], check=True, capture_output=True)
            cache.mkdir(parents=True, exist_ok=True)
            for f in Path(tmp, "htdemucs_6s").glob("*.wav"):
                s, sr = sf.read(f, dtype="float32", always_2d=True)
                assert sr == SR
                sf.write(cache / f.name, s.mean(axis=1), SR)
    return sf.read(cache / f"{name}.wav", dtype="float32")[0]


# ------------------------------------------------------------------ windows

def change_windows(lead: list[dict], disputed, total: float, n: int) -> list[float]:
    """Clip starts: each 20 s before a change of leader, spread over the track."""
    bounds, prev = [], None
    for s in lead:
        if prev is not None and s["kind"] != prev and 25 < s["start"] < total - 45:
            if not any(a <= s["start"] <= b for a, b in disputed):
                bounds.append(s["start"])
        prev = s["kind"]
    if len(bounds) > n:
        bounds = [bounds[i] for i in np.linspace(0, len(bounds) - 1, n).round().astype(int)]
    return [round(b - 20, 1) for b in bounds]


def _spans_in(spans, a, b):
    return [[_r(max(s, a) - a), _r(min(e, b) - a)] for s, e in spans if min(e, b) > max(s, a)]


def window_truth(full: dict, start: float, dur: float) -> dict:
    """Cut a track truth down to one window and move it to the window's timeline."""
    a, b = start, start + dur
    t = {"dur": dur, "lineup": full["lineup"], "pulse": full.get("pulse"), "meter": full.get("meter")}
    t["lead"] = [{"start": _r(max(s["start"], a) - a), "end": _r(min(s["end"], b) - a), "kind": s["kind"]}
                 for s in full.get("lead", []) if min(s["end"], b) > max(s["start"], a)]
    t["disputed"] = _spans_in(full.get("disputed", []), a, b)
    if full.get("playing"):
        t["playing"] = {k: _spans_in(v, a, b) for k, v in full["playing"].items()}
    for key in ("beats",):
        if full.get(key):
            t[key] = [_r(x - a) for x in full[key] if a <= x < b]
    for key in ("chords", "bass_notes"):
        if full.get(key):
            t[key] = [{**row, "t": _r(row["t"] - a)} for row in full[key] if a <= row["t"] < b]
    # Beats, chords and bass notes are exhaustive only inside these spans.
    for key in ("beat_spans", "bass_spans"):
        if full.get(key):
            t[key] = _spans_in(full[key], a, b)
    return t


# ------------------------------------------------------------------ the three kinds of track

def dataset_track(t: dict) -> dict:
    tr = load_truth(t["id"])
    lineup = sorted({WJ_CODES[c] for c in re.findall(r"\((\w+)\)", tr["lineup_wjazzd"]) if c in WJ_CODES})
    secs = sorted(tr["sections"], key=lambda s: s["start"])
    lead = [{"start": s["start"], "end": (secs[i + 1]["start"] if i + 1 < len(secs) else tr["duration"]), "kind": s["kind"]}
            for i, s in enumerate(secs)]
    full = {"lineup": lineup, "pulse": "steady", "meter": 4, "lead": lead, "disputed": tr.get("disputed", []),
            "beats": tr["beats"], "beat_spans": tr["beat_spans"], "chords": tr["chords"],
            "bass_notes": tr["bass"], "bass_spans": [[s["start"], s["end"]] for s in tr["solos"]]}
    return {"full": full, "total": tr["duration"], "src": MUSIC / t["audio"],
            "starts": change_windows(lead, full["disputed"], tr["duration"], 3)}


def samba_stems(d: Path) -> dict[str, list[tuple[Path, float]]]:
    """Instrument -> its stem files with the gain each has in the mono mix."""
    out = {}
    for f in sorted(d.glob("*.flac")):
        if f.stem == "mixture" or ".derived" in f.name:
            continue
        pair = f.stem.endswith(("_left", "_right"))
        name = f.stem.rsplit("_", 1)[0] if pair else f.stem
        name = "sax" if name.startswith("saxophone") else name
        out.setdefault(name, []).append((f, 0.5 if pair else 1.0))
    return out


def samba_stem_audio(files, start: float, dur: float) -> np.ndarray:
    import librosa

    y = None
    for f, gain in files:
        info = sf.info(f)
        with sf.SoundFile(f) as fh:
            fh.seek(int(start * info.samplerate))
            x = fh.read(int(dur * info.samplerate), dtype="float32", always_2d=True)[:, 0] * gain
        y = x if y is None else y + x
    return librosa.resample(y, orig_sr=info.samplerate, target_sr=SR, res_type="soxr_hq")


def active_spans(files) -> list[list[float]]:
    """When a close-mic stem sounds: frame level above -48 dBFS. Gaps under 1.5 s are closed."""
    y = sum(sf.read(f, dtype="float32")[0] * g for f, g in files)
    sr = sf.info(files[0][0]).samplerate
    hop = sr // 4
    fr = y[: len(y) // hop * hop].reshape(-1, hop)
    on = 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-7) > -48
    spans = []
    for i, v in enumerate(on):
        if v:
            if spans and i * 0.25 - spans[-1][1] <= 1.5:
                spans[-1][1] = (i + 1) * 0.25
            else:
                spans.append([i * 0.25, (i + 1) * 0.25])
    return [[_r(a), _r(b)] for a, b in spans if b - a >= 0.5]


def samba_track(t: dict) -> dict:
    d = SAMBA / "async" / "songs" / t["dir"] / "preferred"
    rows = lambda name: list(csv.DictReader((d / "annotations" / f"{name}.csv").open()))
    song = next(r for r in csv.DictReader((SAMBA / "songs.csv").open()) if r["song_subdir_basename"] == t["dir"])
    num = int(song["time_signature_numerator"])
    stems = samba_stems(d)
    lead, disputed = [], []
    for s in rows("sections"):
        a, b = float(s["start_time"]), float(s["end_time"])
        if s["is_solo"] == "True":
            k = s["soloist"]
            kind = "sax" if k.startswith("saxophone") else k
        elif s["is_head"] == "True":
            kind = "head"
        else:
            kind = "head"  # an intro or an outro: nobody scores who leads it
            disputed.append([a, b])
        if lead and lead[-1]["kind"] == kind and abs(lead[-1]["end"] - a) < 0.01:
            lead[-1]["end"] = b
        else:
            lead.append({"start": a, "end": b, "kind": kind})
    bars = [(float(r["start_time"]), float(r["end_time"])) for r in rows("bars")]
    beats = [_r(a + k * (b - a) / num) for a, b in bars for k in range(num)]
    chords = [{"t": float(r["start_time"]), "chord": "N" if r["is_no_chord"] == "True" else r["chord"]} for r in rows("chords")]
    total = sf.info(d / "mixture.flac").duration
    full = {"lineup": sorted(stems), "pulse": "steady", "meter": num, "lead": lead, "disputed": disputed,
            "playing": {k: active_spans(v) for k, v in stems.items()},
            "beats": beats, "beat_spans": [[bars[0][0], bars[-1][1]]], "chords": chords}
    head = [x for x in rows("sections") if x["is_head_in"] == "True"]
    meta = {"title": song["title"], "genre": song["genre"], "form": song["form"], "bpm": float(song["bpm"]),
            "chorus_bars": sum(int(x["end_bar"]) - int(x["start_bar"]) for x in head), "mixture": d / "mixture.flac"}
    return {"full": full, "total": total, "stems": stems, "meta": meta,
            "starts": change_windows(lead, disputed, total, 2)}


def free_track(t: dict) -> dict:
    src = MUSIC / t["audio"]
    total = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                                 check=True, capture_output=True, text=True).stdout)
    return {"full": {"lineup": t["lineup"]}, "total": total, "src": src,
            "starts": [round(total * 0.2, 1), round(total * 0.6, 1)]}


# ------------------------------------------------------------------ build

def build() -> None:
    cat = catalogue()
    todo = [(t, "dataset") for t in cat["tracks"] if not t.get("no_truth")]
    todo += [(t, "samba") for t in cat["samba"]]
    todo += [(t, "free") for t in cat["tracks"] if t.get("no_truth")] + [(t, "free") for t in cat["free"]]
    manifest = []
    for t, kind in todo:
        info = {"dataset": dataset_track, "samba": samba_track, "free": free_track}[kind](t)
        for w, start in enumerate(info["starts"]):
            base_id = f"{t['id']}.{w}"
            if kind == "samba":
                parts = {k: samba_stem_audio(v, start, DUR) for k, v in info["stems"].items()}
                y = sum(parts.values())
            else:
                y = decode(info["src"], start, DUR)
            truth = window_truth(info["full"], start, DUR)
            entry = {"track": t["id"], "kind": kind, "start": start, "title": t.get("title"), "base": base_id}
            made = [(base_id, "base", y, truth)]
            if w == 0:
                inst = t["mute"]
                stem = parts[inst] if kind == "samba" else demucs_stem(y, inst, base_id)
                made += [
                    (f"{base_id}.cut", "cut", doctor.cut(y, CUT_S), doctor.cut_truth(truth, CUT_S)),
                    (f"{base_id}.speed", "speed", doctor.speed(y, SPEED), doctor.speed_truth(truth, SPEED)),
                    (f"{base_id}.swap", "swap", doctor.swap(y, SWAP_AT), doctor.swap_truth(truth, SWAP_AT)),
                    (f"{base_id}.mute", "mute", doctor.mute(y, stem, *MUTE),
                     doctor.mute_truth(truth, inst, *MUTE, exact=kind == "samba")),
                ]
            for cid, edit, audio, tr in made:
                tr["dur"] = _r(len(audio) / SR)
                write_clip(cid, audio)
                write_json(CLIPS / f"{cid}.json", tr)
                manifest.append({"id": cid, "edit": edit, "dur": tr["dur"], **entry})
            print(f"{t['id']}: clip {w} at {start} s, {len(made)} files", flush=True)
    write_json(CLIPS / "manifest.json", manifest)
    print(f"{len(manifest)} clips, {sum(m['dur'] for m in manifest) / 60:.1f} minutes")


def build_full() -> None:
    """Whole tracks, for the section map and the form: the five dataset tracks and four JazzSAMBA songs."""
    cat = catalogue()
    out = []
    for t in [x for x in cat["tracks"] if not x.get("no_truth")] + [x for x in cat["samba"] if x.get("full")]:
        kind = "samba" if "dir" in t else "dataset"
        info = (samba_track if kind == "samba" else dataset_track)(t)
        cid = f"{t['id']}.full"
        src = info["meta"]["mixture"] if kind == "samba" else info["src"]
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-b:a", "64k",
                        "-map_metadata", "-1", str(CLIPS / f"{cid}.mp3")], check=True)
        truth = window_truth(info["full"], 0.0, info["total"])
        bars = info["meta"]["chorus_bars"] if kind == "samba" else t.get("form_bars")
        form = info["meta"]["form"] if kind == "samba" else t.get("form")
        truth["chorus_bars"] = [bars] + t.get("chorus_also", [])
        truth["form"] = ([form] if form else []) + t.get("form_also", [])
        write_json(CLIPS / f"{cid}.json", truth)
        out.append({"id": cid, "edit": "full", "dur": _r(info["total"]), "track": t["id"], "kind": kind,
                    "start": 0.0, "title": t.get("title"), "base": cid})
        print(f"{cid}: {info['total'] / 60:.1f} min, chorus {truth['chorus_bars']} bars, form {truth['form']}", flush=True)
    write_json(CLIPS / "full.json", out)


def full_manifest() -> list[dict]:
    return json.loads((CLIPS / "full.json").read_text())


def manifest() -> list[dict]:
    return json.loads((CLIPS / "manifest.json").read_text())


def clip_truth(cid: str) -> dict:
    return json.loads((CLIPS / f"{cid}.json").read_text())


if __name__ == "__main__":
    build_full() if sys.argv[1:] == ["full"] else build()
