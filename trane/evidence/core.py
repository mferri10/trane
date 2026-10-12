"""Stage registry and cache. One JSON per stage under data/evidence/<album>/<track>/.

`manifest.json` records, per stage: version, run time, when it ran, and the run stamp of each
input stage. A stage re-runs when its output is missing, its version changed, or an input re-ran.
"""

import datetime
import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from trane import content
from trane.content import ROOT

EVIDENCE = ROOT / "data" / "evidence"
ML_PYTHON = Path(os.environ.get("TRANE_ML_PYTHON", Path.home() / ".local/share/trane/ml/bin/python"))


class MLUnavailable(RuntimeError):
    pass


@dataclass
class Track:
    key: str  # <album>/<track>, or a bench id
    audio: Path
    dir: Path
    form: list = field(default_factory=list)  # form spans (content.form_spans)
    sections: list = field(default_factory=list)

    def path(self, name: str) -> Path:
        return self.dir / f"{name}.json"


@dataclass
class Stage:
    name: str
    version: int
    needs: tuple
    fn: object


STAGES: dict[str, Stage] = {}


def stage(name: str, version: int, needs: tuple = ()):
    def wrap(fn):
        STAGES[name] = Stage(name, version, needs, fn)
        return fn
    return wrap


def track(album_id: str, track_id: str, albums: dict | None = None) -> Track:
    albums = albums if albums is not None else content.load_albums()
    album = albums[album_id]
    t = next(x for x in album["allTracks"] if x["id"] == track_id)
    return Track(f"{album_id}/{track_id}", content.MUSIC_ROOT / album["dir"] / t["file"],
                 EVIDENCE / album_id / track_id, t["form"], t.get("sections", []))


def select(selectors: list[str]) -> list[Track]:
    """Every content track whose `<album>/<track>` key starts with one of the selectors."""
    albums = content.load_albums()
    out = []
    for album in albums.values():
        for t in album["allTracks"]:
            key = f"{album['id']}/{t['id']}"
            if not selectors or any(key == s or key.startswith(s.rstrip("/") + "/") for s in selectors):
                out.append(track(album["id"], t["id"], albums))
    return out


def ml(*args: str) -> None:
    """Run one heavy stage in the ML venv."""
    if not ML_PYTHON.exists():
        raise MLUnavailable(f"no ML venv at {ML_PYTHON}; see docs/architecture.md, Evidence")
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    subprocess.run([str(ML_PYTHON), "-m", "trane.evidence._ml", *args], cwd=ROOT, env=env, check=True)


def manifest(t: Track) -> dict:
    p = t.dir / "manifest.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":")))
    tmp.replace(path)


def load(t: Track, name: str) -> dict | None:
    p = t.path(name)
    return json.loads(p.read_text()) if p.exists() else None


def fresh(t: Track, name: str, m: dict | None = None) -> bool:
    m = manifest(t) if m is None else m
    s, e = STAGES[name], m.get(name)
    if not e or e.get("version") != s.version or not t.path(name).exists():
        return False
    return all(e.get("inputs", {}).get(d) == m.get(d, {}).get("at") for d in s.needs)


def order(names) -> list[str]:
    """The named stages plus their inputs, inputs first."""
    out = []

    def visit(n):
        for d in STAGES[n].needs:
            visit(d)
        if n not in out:
            out.append(n)
    for n in names:
        visit(n)
    return out


def run(t: Track, names=None, force: bool = False, log=lambda m: print(m, flush=True)) -> list[str]:
    """Run the stale stages among `names` (default: all) and their inputs. Returns what ran."""
    from trane.evidence import stages  # noqa: F401  (registers the stages)

    ran = []
    for n in order(names or list(STAGES)):
        m = manifest(t)
        if fresh(t, n, m) and not (force and n in (names or STAGES)):
            continue
        log(f"{t.key}: {n} …")
        t0 = time.time()
        data = STAGES[n].fn(t)
        secs = round(time.time() - t0, 1)
        _write(t.path(n), data)
        m = manifest(t)
        m[n] = {"version": STAGES[n].version, "runtime_s": secs,
                "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="microseconds"),
                "inputs": {d: m.get(d, {}).get("at") for d in STAGES[n].needs}}
        _write(t.dir / "manifest.json", m)
        log(f"{t.key}: {n} done in {secs} s")
        ran.append(n)
    return ran


def slim(d: Path) -> dict | None:
    """What the browser gets: the lanes, the beats, the bar lines and the solo lane. None when nothing ran."""
    def get(name):
        p = d / f"{name}.json"
        return json.loads(p.read_text()) if p.exists() else None
    lanes, beats, truth = get("lanes"), get("beats"), get("truth") or {}
    if not lanes and not beats:
        return None
    out = {"lanes": None, "beats": None}
    if lanes:
        out["lanes"] = {"step": lanes["step"], "source": lanes["source"], **lanes["lanes"]}
    if beats:
        out["beats"] = {k: beats[k] for k in ("beats", "downbeats", "tempo", "meter", "source")}
    if truth.get("covered"):
        out["truth"] = {"source": "dataset", "sources": truth["sources"],
                        "chorusStarts": truth["chorus_starts"], "sections": truth["sections"]}
    out["notes"] = note_lane(get("notes"), truth)
    return out


def note_lane(machine: dict | None, truth: dict) -> dict | None:
    """The solo lane: dataset notes inside the dataset's transcribed solos, machine notes everywhere else.
    Each item is [t, dur, pitch, dataset (1) or machine (0)]."""
    solos = [{k: s[k] for k in ("start", "end", "performer", "instrument")} for s in truth.get("solos") or []] \
        if truth.get("solo_notes") else []
    inside = lambda t: any(s["start"] <= t < s["end"] for s in solos)  # noqa: E731
    items = [[n["t"], n["dur"], n["pitch"], 1] for n in truth.get("solo_notes") or []]
    items += [[n["t"], n["dur"], n["pitch"], 0] for n in (machine or {}).get("notes", []) if not inside(n["t"])]
    if not items:
        return None
    return {"items": sorted(items), "solos": solos, "machine": (machine or {}).get("source")}
