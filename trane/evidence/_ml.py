"""The heavy stages. Runs only inside the ML venv (Python 3.12, torch), as a subprocess.

    <ml python> -m trane.evidence._ml stems <audio> <out_dir> [<separator>]
    <ml python> -m trane.evidence._ml beats <audio> <out.json>
    <ml python> -m trane.evidence._ml notes <out.json> <stem.opus> [<stem.opus> ...]
    <ml python> -m trane.evidence._ml embed <model> <out.json> <part>=<audio> [<part>=<audio> ...]

Imports nothing from the rest of trane: the ML venv has none of the server's dependencies.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

STEMS = ("drums", "bass", "piano", "guitar", "vocals", "other")
# The separators of the `stems` stage. Both give the same six parts. `docs/listening-review.md`, "Separator
# bench", compares them.
SEPARATORS = {
    "htdemucs_6s": "Demucs htdemucs_6s. On a processor it runs about 3.5 times faster than the music plays",
    "bs-roformer-sw": "BS-RoFormer SW (python-audio-separator). It needs a graphics card: on a processor it runs "
                      "about 6 times slower than the music plays",
}


def device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def decode(audio: str, wav: Path) -> None:
    """The audio as a 44.1 kHz stereo WAV, decoded by ffmpeg. A separator must not decode an mp3 by itself:
    Demucs does not skip the delay of the mp3 encoder, and its stems then come 1,105 samples (25 ms) after the
    audio that librosa and a browser decode. The stems of version 1 of the stage had that lag."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", audio, "-vn", "-ar", "44100", "-ac", "2", str(wav)], check=True)


def stems(audio: str, out: str, separator: str = "htdemucs_6s") -> None:
    """Six parts from one mix. Writes <out>/<stem>.wav (or .flac): drums, bass, piano, guitar, vocals, other.
    Never mp3: the mp3 encoder is slower than the separation."""
    if separator not in SEPARATORS:
        raise SystemExit(f"unknown separator {separator!r}: one of {', '.join(SEPARATORS)}")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=Path(out).parent) as tmp:  # same disk: a rename, not a copy
        wav = Path(tmp) / "track.wav"
        decode(audio, wav)
        Path(out).mkdir(parents=True, exist_ok=True)
        if separator == "htdemucs_6s":
            subprocess.run([sys.executable, "-m", "demucs", "-n", separator, "-d", device(),
                            "-o", tmp, "--filename", "{stem}.{ext}", str(wav)], check=True)
            for f in (Path(tmp) / separator).glob("*.wav"):
                f.replace(Path(out) / f.name)
        else:
            res, tool = Path(tmp) / "out", Path(sys.executable).parent / "audio-separator"
            if not tool.exists():
                raise SystemExit(f"{separator} is not installed in this venv ({tool}). Make the stems on the machine with the graphics "
                                 "card (bench/candidates/stems.py) and name their folder in TRANE_STEMS_FROM, or set "
                                 "TRANE_SEPARATOR=htdemucs_6s for Demucs on this machine. See docs/architecture.md, The separator")
            subprocess.run([str(tool), "-m", "BS-Roformer-SW.ckpt", "--output_dir", str(res),
                            "--output_format", "FLAC", str(wav)], check=True)
            for f in res.glob("*.flac"):
                a, b = f.stem.find("_("), f.stem.find(")_")
                if 0 <= a < b and f.stem[a + 2:b].lower() in STEMS:
                    f.replace(Path(out) / f"{f.stem[a + 2:b].lower()}.flac")
        missing = [s for s in STEMS if not list(Path(out).glob(f"{s}.*"))]
        if missing:
            raise SystemExit(f"{separator} wrote no {', '.join(missing)} for {audio}")


def beats(audio: str, out: str) -> None:
    """beat_this (CPJKU 2024), final0 checkpoint, no DBN. A file that its reader cannot decode (an mp3 with a
    damaged frame) goes through ffmpeg first."""
    from beat_this.inference import File2Beats

    track = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)
    try:
        b, d = track(audio)
    except RuntimeError:
        with tempfile.TemporaryDirectory() as tmp:
            decode(audio, Path(tmp) / "track.wav")
            b, d = track(str(Path(tmp) / "track.wav"))
    Path(out).write_text(json.dumps({
        "beats": [round(float(x), 3) for x in b],
        "downbeats": [round(float(x), 3) for x in d],
    }))


def one_line(events) -> list[dict]:
    """Keep the loudest note where notes overlap. Horn range MIDI 40..96."""
    ev = sorted([e for e in events if 40 <= e[2] <= 96], key=lambda e: -e[3])
    taken, kept = [], []
    for s, e, p, _amp, _ in ev:
        if any(s < te and e > ts for ts, te in taken):
            continue
        taken.append((s, e))
        kept.append({"t": round(float(s), 3), "dur": round(float(e - s), 3), "pitch": int(p)})
    return sorted(kept, key=lambda n: n["t"])


def notes(out: str, *paths: str) -> None:
    """basic-pitch (ONNX) on the sum of the given stems, reduced to one line."""
    import soundfile as sf
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import Model, predict

    y, sr = None, None
    for p in paths:
        x, sr = sf.read(p, dtype="float32", always_2d=True)
        x = x.mean(axis=1)
        y = x if y is None else y[: len(x)] + x[: len(y)]
    model = Model(Path(ICASSP_2022_MODEL_PATH).with_suffix(".onnx"))
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        sf.write(f.name, y, sr)
        _, _, events = predict(f.name, model, onset_threshold=0.5, frame_threshold=0.3,
                               minimum_note_length=60, minimum_frequency=80, maximum_frequency=1500)
    Path(out).write_text(json.dumps({"notes": one_line(events)}))


# ------------------------------------------------------------------ embeddings

# An embedding is a list of numbers that a neural network computes from audio. Two recordings with close lists
# sound alike to that network. Each entry: the weights on the model hub, the sample rate the model takes, the
# seconds of one window, and the licence of the weights.
# `rev` pins the revision on the hub: MERT loads model code from there, and a pinned revision cannot change.
EMBEDDERS = {
    "mert": {"hub": "m-a-p/MERT-v1-95M", "rev": "12af15fef9d0ac838c3f475bfbbf26d2060dd4f5", "sr": 24000, "window": 30,
             "licence": "CC BY-NC 4.0"},
    "muq": {"hub": "OpenMuQ/MuQ-large-msd-iter", "rev": "0562a57814f6f8bbd9fdea0a25921a2fce1a841a", "sr": 24000, "window": 30,
            "licence": "CC BY-NC 4.0"},
    "clap": {"hub": "laion/larger_clap_music", "rev": "a0b4534a14f58e20944452dff00a22a06ce629d1", "sr": 48000, "window": 10,
             "licence": "Apache 2.0"},
}
EMBED_FLOOR_DB = -50.0  # a window under this level is silence: a part that lays out adds nothing
_LOADED: dict = {}


def _device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def _embedder(name: str):
    """(function: batch of windows as a float32 array (n, samples) -> array (n, dims)), loaded once."""
    if name in _LOADED:
        return _LOADED[name]
    import numpy as np
    import torch

    spec, dev = EMBEDDERS[name], _device()
    if name == "mert":
        from transformers import AutoModel, Wav2Vec2FeatureExtractor

        model = AutoModel.from_pretrained(spec["hub"], revision=spec["rev"], trust_remote_code=True).to(dev).eval()
        fe = Wav2Vec2FeatureExtractor.from_pretrained(spec["hub"], revision=spec["rev"], trust_remote_code=True)

        def run(x):
            inputs = fe(list(x), sampling_rate=spec["sr"], return_tensors="pt", padding=True)
            with torch.no_grad():
                out = model(**{k: v.to(dev) for k, v in inputs.items()}, output_hidden_states=True)
            # the mean over the layers and over the time: one vector of 768 per window
            return torch.stack(out.hidden_states).mean(dim=(0, 2)).float().cpu().numpy()
    elif name == "muq":
        from muq import MuQ

        model = MuQ.from_pretrained(spec["hub"], revision=spec["rev"]).to(dev).eval()

        def run(x):
            with torch.no_grad():
                out = model(torch.from_numpy(x).to(dev), output_hidden_states=False)
            return out.last_hidden_state.mean(dim=1).float().cpu().numpy()
    else:
        from transformers import ClapModel, ClapProcessor

        model = ClapModel.from_pretrained(spec["hub"], revision=spec["rev"]).to(dev).eval()
        proc = ClapProcessor.from_pretrained(spec["hub"], revision=spec["rev"])

        def run(x):
            inputs = proc(audio=list(x), sampling_rate=spec["sr"], return_tensors="pt")
            with torch.no_grad():
                out = model.get_audio_features(**{k: v.to(dev) for k, v in inputs.items()})
            out = out if isinstance(out, torch.Tensor) else out.pooler_output
            return out.float().cpu().numpy()
    _LOADED[name] = (run, np)
    return _LOADED[name]


def embed_file(name: str, path: str, batch: int = 8) -> dict:
    """The embedding of one audio file: the mean of the vectors of its windows, silence left out.
    Returns {"vector": [...] or None, "windows": used, "of": all}."""
    run, np = _embedder(name)
    spec = EMBEDDERS[name]
    # ffmpeg decodes: one decoder for every file type, on the timeline of the stems
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-f", "f32le", "-ac", "1", "-ar", str(spec["sr"]), "-"],
                         capture_output=True, check=True).stdout
    y = np.frombuffer(raw, dtype=np.float32)
    n = spec["sr"] * spec["window"]
    wins = [y[i:i + n] for i in range(0, max(1, len(y) - n // 2), n)]
    wins = [np.pad(w, (0, n - len(w))) for w in wins if len(w) >= n // 2]
    loud = [w for w in wins if 20 * np.log10(np.sqrt(np.mean(w ** 2)) + 1e-9) > EMBED_FLOOR_DB]
    if not loud:
        return {"vector": None, "windows": 0, "of": len(wins)}
    vecs = np.concatenate([run(np.stack(loud[i:i + batch]).astype(np.float32)) for i in range(0, len(loud), batch)])
    v = vecs.mean(axis=0)
    return {"vector": [round(float(x), 5) for x in v], "windows": len(loud), "of": len(wins)}


def embed(name: str, out: str, *pairs: str) -> None:
    """Embeddings of several files with one model: `part=path` arguments. Writes {part: {vector, windows, of}}."""
    res = {}
    for pair in pairs:
        part, path = pair.split("=", 1)
        res[part] = embed_file(name, path)
    spec = EMBEDDERS[name]
    Path(out).write_text(json.dumps({"model": name, "hub": spec["hub"], "rev": spec["rev"], "licence": spec["licence"], "parts": res}))


if __name__ == "__main__":
    {"stems": stems, "beats": beats, "notes": notes, "embed": embed}[sys.argv[1]](*sys.argv[2:])
