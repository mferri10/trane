"""Stem separation, one runner for every separator of the separator bench (trane-a87).

Run on the machine that separates. It needs only PyYAML and ffmpeg; each tool runs in its own environment:

    python candidates/stems.py --separator htdemucs_6s [--device cuda] [track-id ...]
    python candidates/stems.py --separator htdemucs_6s --device cuda --tracks library-tracks.tsv
    python candidates/stems.py --list

Writes data/bench/stems/<separator>/<track>/<stem>.flac (mono, 44.1 kHz) and run.json there: the model, the
device, the run time and the peak memory of the graphics card. A track is a record of `tracks` or `free` in
tracks.yaml, or a JazzSAMBA song of `samba` (its `mixture.flac`).

The tools, each named by an environment variable:
  TRANE_DEMUCS_PY   the Python that has Demucs (default: this Python)
  TRANE_SEP_BIN     the `audio-separator` command (python-audio-separator)
  TRANE_MSST        a checkout of ZFTurbo/Music-Source-Separation-Training, and TRANE_MSST_PY, its Python
  TRANE_WEIGHTS     the folder with the checkpoints that no tool downloads by itself

`families` says which stems of a separator make each instrument family of the bench. `horn` is every melody
instrument that is not the piano. A separator with no piano stem has no `piano` family: its horn part holds
the piano, so only its notes, its bass and its drums are scored.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import yaml

BENCH = Path(__file__).resolve().parent.parent
DATA = BENCH.parent / "data" / "bench"
OUT = DATA / "stems"
MUSIC = Path(os.environ.get("TRANE_MUSIC", "/mnt/media1/Music"))
SAMBA = DATA / "datasets" / "jazzsamba" / "JazzSAMBA" / "async" / "songs"
WEIGHTS = Path(os.environ.get("TRANE_WEIGHTS", Path.home() / "trane-a87" / "weights"))

# `notes` is the signal that the horn notes are read from, when it is not the whole horn family: the guitar
# stem of a six-stem model holds piano bleed, and production reads the notes from other + vocals.
SIX = {"drums": ["drums"], "bass": ["bass"], "piano": ["piano"], "horn": ["other", "vocals", "guitar"],
       "notes": ["other", "vocals"]}
FOUR = {"drums": ["drums"], "bass": ["bass"], "horn": ["other", "vocals"]}
# The 53-stem model: its parts overlap, and a family takes the widest part. Against the true stems of JazzSAMBA
# (scale-invariant SDR, median of five songs): `bass` 16 to 22 dB, `double-bass` 2 to 4; `wind` 20.5 for the
# horns, saxophone + trumpet 15.1; `woodwind` 17.1 for the saxophone, `saxophone` 15.9; `brass` 15.6 for the
# trumpet, `trumpet` 9.5. `sax` and `brass` split the horns in two: the reeds and the brass. Its `drums` part
# lacks the cymbals (5 dB): it has no cymbal stem.
MEGA_KEEP = ["drums", "kick", "snare", "toms", "hh", "percussion", "bass", "double-bass", "piano", "keys", "organ",
             "saxophone", "trumpet", "trombone", "brass", "clarinet", "flute", "woodwind", "wind", "harp", "sitar",
             "bells", "vocal", "guitar", "marimba", "strings"]
MEGA = {"drums": ["drums"], "bass": ["bass"], "piano": ["piano"], "horn": ["wind"], "sax": ["woodwind"], "brass": ["brass"]}

SEPARATORS = {
    "htdemucs_6s": {"tool": "demucs", "model": "htdemucs_6s", "args": [], "families": SIX,
                    "source": "facebookresearch/demucs", "licence": "MIT, code and weights",
                    "note": "production today: one pass"},
    "htdemucs_6s-s10": {"tool": "demucs", "model": "htdemucs_6s", "args": ["--shifts", "10", "--overlap", "0.5"],
                        "families": SIX, "source": "facebookresearch/demucs", "licence": "MIT, code and weights",
                        "note": "ten shifted passes, averaged"},
    "htdemucs_ft": {"tool": "demucs", "model": "htdemucs_ft", "args": [], "families": FOUR,
                    "source": "facebookresearch/demucs", "licence": "MIT, code and weights",
                    "note": "four stems, fine-tuned; no piano stem"},
    "bs-roformer-sw": {"tool": "audio-separator", "model": "BS-Roformer-SW.ckpt", "families": SIX,
                       "source": "jarredou, through python-audio-separator", "licence": "not stated by the author",
                       "note": "band-split RoFormer, six stems"},
    "mvsep-mega53": {"tool": "msst", "type": "bs_roformer", "config": "mvsep_mega_model_bs_roformer_53_stems.yaml",
                     "ckpt": "mvsep_mega_model_bs_roformer_53_stems_v1.ckpt", "keep": MEGA_KEEP, "families": MEGA,
                     "source": "ZFTurbo/Music-Source-Separation-Training, release v1.0.21",
                     "licence": "the repository is MIT; the release states no licence for the weights",
                     "note": "band-split RoFormer, 53 stems: saxophone, trumpet, double bass, harp, sitar"},
}


def made_clips() -> list[dict]:
    """The clips with a made truth (bench/made.py), when they exist."""
    p = DATA / "made" / "made.json"
    return json.loads(p.read_text()) if p.exists() else []


def catalogue(made: str = "stems") -> dict[str, Path]:
    """Track id -> the audio file. With the made clips: `stems` adds the ones whose measure reads a stem (the
    bass clips), `all` adds every one, `none` adds none."""
    cat = yaml.safe_load((BENCH / "tracks.yaml").read_text())
    out = {t["id"]: MUSIC / t["audio"] for t in cat["tracks"] + cat.get("free", [])}
    out.update({t["id"]: SAMBA / t["dir"] / "preferred" / "mixture.flac" for t in cat.get("samba", [])})
    out.update({c["id"]: DATA / "made" / f"{c['id']}.wav" for c in made_clips()
                if made == "all" or (made == "stems" and c["kind"] != "swing")})
    out.update({f"second-{p.stem}": p for p in sorted((DATA / "second").glob("*.mp3"))})  # bench/second.py
    return out


def spec(name: str) -> dict:
    """The separator of a stems folder: `htdemucs_6s.run2` is a second run of `htdemucs_6s`."""
    return SEPARATORS[name.split(".run")[0]]


def gpu_mb() -> int | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5).stdout
        return int(out.split()[0])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


class GpuPeak:
    """The peak memory of the graphics card during a run, above what was in use before it."""

    def __enter__(self):
        self.base, self.peak, self.stop = gpu_mb(), 0, threading.Event()
        self.thread = threading.Thread(target=self._watch, daemon=True)
        self.thread.start()
        return self

    def _watch(self):
        while not self.stop.wait(0.5):
            self.peak = max(self.peak, gpu_mb() or 0)

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()

    @property
    def used(self) -> int | None:
        return None if self.base is None else max(0, self.peak - self.base)


def wav_of(audio: Path, tmp: Path) -> Path:
    """A 44.1 kHz stereo WAV copy, decoded by ffmpeg: every tool gets the same samples on the same timeline.
    Demucs reads an mp3 by itself without the skip of the encoder delay, so its stems then come 1,105 samples
    (25 ms) after the audio that librosa and a browser decode. Production did that until trane-a87."""
    out = tmp / "in" / "track.wav"
    out.parent.mkdir(parents=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio), "-vn", "-ar", "44100", "-ac", "2", str(out)], check=True)
    return out


def separate(sep: dict, audio: Path, tmp: Path, device: str) -> dict[str, Path]:
    """Run the tool. Returns stem name -> the file it wrote."""
    res = tmp / "out"
    if sep["tool"] == "demucs":
        py = os.environ.get("TRANE_DEMUCS_PY", sys.executable)
        subprocess.run([py, "-m", "demucs", "-n", sep["model"], "-d", device, *sep["args"],
                        "-o", str(res), "--filename", "{stem}.{ext}", str(wav_of(audio, tmp))], check=True)
        return {f.stem: f for f in (res / sep["model"]).glob("*.wav")}
    if sep["tool"] == "audio-separator":
        cmd = [os.environ.get("TRANE_SEP_BIN", "audio-separator"), "-m", sep["model"], "--output_dir", str(res),
               "--output_format", "FLAC", "--model_file_dir", str(WEIGHTS / "audio-separator"), str(wav_of(audio, tmp))]
        subprocess.run(cmd, check=True)
        out = {}
        for f in res.glob("*.flac"):
            a, b = f.stem.find("_("), f.stem.find(")_")
            if 0 <= a < b:
                out[f.stem[a + 2:b].lower()] = f
        return out
    if sep["tool"] == "msst":
        msst = Path(os.environ["TRANE_MSST"])
        cmd = [os.environ.get("TRANE_MSST_PY", sys.executable), "inference.py", "--model_type", sep["type"],
               "--config_path", str(WEIGHTS / sep["config"]), "--start_check_point", str(WEIGHTS / sep["ckpt"]),
               "--input_folder", str(wav_of(audio, tmp).parent), "--store_dir", str(res), "--flac_file",
               "--pcm_type", "PCM_16", "--disable_detailed_pbar", "--instruments", *sep["keep"]]
        if device == "cpu":
            cmd.append("--force_cpu")
        else:
            cmd.append("--half")
        subprocess.run(cmd, check=True, cwd=msst)
        # The tool writes a stem that peaks above full scale as WAV, whatever --flac_file says.
        return {f.stem: f for f in (res / "track").iterdir() if f.suffix in (".flac", ".wav")}
    raise ValueError(sep["tool"])


def run(name: str, tid: str, audio: Path, device: str, again: int = 0) -> None:
    sep, dest = SEPARATORS[name], OUT / (f"{name}.run{again}" if again else name) / tid
    if (dest / "run.json").exists():
        return
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp, GpuPeak() as gpu:
        t0 = time.time()
        files = separate(sep, audio, Path(tmp), device)
        secs = round(time.time() - t0, 1)
        if not files:
            raise RuntimeError(f"{name}: the tool wrote no stem for {tid}")
        dest.mkdir(parents=True, exist_ok=True)
        for stem, f in sorted(files.items()):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-ac", "1", "-ar", "44100",
                            "-sample_fmt", "s16", str(dest / f"{stem}.flac")], check=True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(audio)],
                               capture_output=True, text=True, check=True).stdout)
    info = {"separator": name, "model": sep.get("model") or sep.get("ckpt"), "device": device, "runtime_s": secs,
            "audio_s": round(dur, 1), "gpu_mb": gpu.used if device != "cpu" else None, "stems": sorted(files)}
    (dest / "run.json").write_text(json.dumps(info, indent=1))
    print(f"{name} {tid}: {secs} s for {dur:.0f} s of audio, {len(files)} stems, gpu {info['gpu_mb']} MB", flush=True)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--separator", choices=sorted(SEPARATORS))
    ap.add_argument("--device", default="cpu", help="cpu or cuda")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--run", type=int, default=0, help="a repeat run: the stems go to <separator>.run<N>/, for the stability test")
    ap.add_argument("--tracks", help="a file of `<id>` TAB `<audio path under TRANE_MUSIC>` lines, in place of the bench tracks")
    a = ap.parse_args(argv)
    if a.list or not a.separator:
        for k, s in SEPARATORS.items():
            print(f"{k:18s} {s['tool']:16s} {s['note']}. Licence: {s['licence']}")
        return
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is not on the PATH")
    todo = catalogue()
    if a.tracks:
        todo = {line.split("\t")[0]: MUSIC / line.split("\t")[1] for line in Path(a.tracks).read_text().splitlines() if line.strip()}
    for tid, audio in todo.items():
        if a.ids and tid not in a.ids:
            continue
        if not audio.exists():
            print(f"{tid}: audio missing at {audio}, skipped", flush=True)
            continue
        run(a.separator, tid, audio, a.device, a.run)


if __name__ == "__main__":
    main()
