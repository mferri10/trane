"""Load authored content (YAML) and merge in edits made from the browser."""

import json
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
OVERRIDES = ROOT / "data" / "overrides.json"
MUSIC_ROOT = Path(os.environ.get("TRANE_MUSIC", "/mnt/media1/Music"))


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def load_overrides() -> dict:
    if OVERRIDES.exists():
        return json.loads(OVERRIDES.read_text())
    return {}


def save_override(key: str, fields: dict) -> None:
    data = load_overrides()
    data.setdefault(key, {}).update(fields)
    OVERRIDES.parent.mkdir(parents=True, exist_ok=True)
    tmp = OVERRIDES.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
    tmp.replace(OVERRIDES)


def _apply(items: list, prefix: str, overrides: dict) -> None:
    for item in items:
        item["edited"] = False
        ov = overrides.get(f"{prefix}/{item['id']}")
        if ov:
            item.update(ov)
            item["edited"] = True


def load_albums() -> dict:
    overrides = load_overrides()
    albums = {}
    for path in sorted((CONTENT / "albums").glob("*.yaml")):
        album = yaml.safe_load(path.read_text())
        album["id"] = path.stem
        album.setdefault("companion", False)
        for track in album["tracks"]:
            track.setdefault("id", slug(track["title"]))
            track.setdefault("sections", [])
            track.setdefault("notes", [])
            prefix = f"{album['id']}/{track['id']}"
            _apply(track["sections"], prefix, overrides)
            _apply(track["notes"], prefix, overrides)
            if track.get("form"):
                _apply([track["form"]], prefix, overrides)
            track["notes"].sort(key=lambda n: n.get("t", 0))
            track["sections"].sort(key=lambda s: s.get("start", 0))
        album["allTracks"] = album["tracks"]
        albums[album["id"]] = album
    return albums


def load_yaml(name: str):
    return yaml.safe_load((CONTENT / name).read_text())
