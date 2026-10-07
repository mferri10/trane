"""Load authored content (YAML) and merge in edits made from the browser."""

import json
import os
import re
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
OVERRIDES = ROOT / "data" / "overrides.json"
TRACE = ROOT / "data" / "trace.json"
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


def load_trace() -> dict:
    """Record id -> the date (YYYY-MM-DD) a track of its album first played to its end."""
    if TRACE.exists():
        return json.loads(TRACE.read_text())
    return {}


def mark_heard(record_id: str, day: str) -> dict:
    data = load_trace()
    if record_id not in data:
        data[record_id] = day
        TRACE.parent.mkdir(parents=True, exist_ok=True)
        tmp = TRACE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
        tmp.replace(TRACE)
    return data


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
        album.setdefault("status", "draft")
        album["record"] = None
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
    # `companion: true` in an album YAML still works; records.yaml `role: avant` replaces it.
    for r in load_records():
        if r["album"] in albums:
            albums[r["album"]]["record"] = r["id"]
            if r["role"] == "avant":
                albums[r["album"]]["companion"] = True
    return albums


_MISSING = object()


def load_yaml(name: str, default=_MISSING):
    path = CONTENT / name
    if default is not _MISSING and not path.exists():
        return default
    return yaml.safe_load(path.read_text())


ROLES = ("classic", "avant", "also")
RECORD_TEXT = ("question", "history", "reception", "importance", "relation", "essay", "canon", "why")
RECORD_LISTS = ("personnel", "also_hear", "links", "returns", "match")


def norm(s: str) -> str:
    """Lower case, no accents, `_` and `-` as spaces. Folder names and match terms meet here."""
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[_\-]+", " ", s)


def matches(record: dict, folder: str) -> bool:
    terms = record["match"]
    return bool(terms) and all(re.search(t, norm(folder)) for t in terms)


def load_records() -> list:
    records = load_yaml("records.yaml", []) or []
    for r in records:
        for k in RECORD_TEXT:
            r.setdefault(k, "")
        for k in RECORD_LISTS:
            r.setdefault(k, [])
        for k in ("cousin_of", "album", "featured"):
            r.setdefault(k, None)
        r["also_hear"] = [{"id": a, "why": ""} if isinstance(a, str) else {"why": ""} | a for a in r["also_hear"]]
    return records


def load_eras() -> list:
    eras = load_yaml("eras.yaml", []) or []
    for e in eras:
        e.setdefault("to", None)
        for k in ("short", "body"):
            e.setdefault(k, "")
        for k in ("places", "people", "sources"):
            e.setdefault(k, [])
    return eras


SOURCE_KINDS = ("book", "chapter", "article", "liner", "review", "interview", "oral-history", "web")


def load_sources() -> dict:
    """Source id -> bibliographic record from content/sources.yaml."""
    sources = {}
    for s in load_yaml("sources.yaml", []) or []:
        for k in ("author", "title", "in", "publisher", "url", "shelf", "note"):
            s.setdefault(k, "")
        s.setdefault("year", None)
        sources[s["id"]] = s
    return sources


def citation(source: dict, page: str = "") -> str:
    """A light-markdown citation: author, title, where, year, page."""
    book = source["kind"] in ("book", "liner")
    title = f"*{source['title']}*" if book else f"“{source['title']}”"
    parts = [p for p in (source["author"], title, f"*{source['in']}*" if source["in"] else "", str(source["year"] or ""), page) if p]
    return ", ".join(parts)


# Literature files that belong to no album: quotes for the intro and for the eras. Nothing renders them yet.
LITERATURE_EXTRA = ("intro", "eras")


def load_literature(album_id: str) -> list:
    """Excerpts in content/literature/<album>.yaml, each with its citation and link out."""
    if album_id in LITERATURE_EXTRA:
        return []
    excerpts = load_yaml(f"literature/{album_id}.yaml", []) or []
    sources = load_sources()
    for e in excerpts:
        for k in ("page", "url", "why"):
            e.setdefault(k, "")
        for k in ("track", "t"):
            e.setdefault(k, None)
        e.setdefault("concepts", [])
        s = sources.get(e["source"])
        e["cite"] = citation(s, e["page"]) if s else e["source"]
        e["href"] = e["url"] or (s["url"] if s else "")
    return excerpts


def literature_notes(excerpts: list, track_id: str) -> list:
    """Timed excerpts of one track, as notes of kind `literature`. They are not editable."""
    return [
        {
            "id": f"lit-{e['id']}",
            "t": e["t"],
            "kind": "literature",
            "title": e["why"],
            "text": f"“{e['quote']}”\n\n{e['cite']}",
            "href": e["href"],
            "concepts": e["concepts"],
            "edited": False,
        }
        for e in excerpts
        if e["track"] == track_id and e["t"] is not None
    ]


def music_folders() -> list:
    return sorted(p.name for p in MUSIC_ROOT.iterdir() if p.is_dir())


def record_folder(record: dict, folders: list):
    return next((f for f in folders if matches(record, f)), None)


def timeline() -> dict:
    """Records by recording year, each with its state and its cousin, plus the eras and the intro."""
    albums = load_albums()
    records = load_records()
    folders = music_folders()
    heard = load_trace()
    cousins = {r["cousin_of"]: r["id"] for r in records if r["role"] == "avant" and r["cousin_of"]}
    for r in records:
        r["folder"] = record_folder(r, folders)
        if r["album"] in albums:
            r["state"] = albums[r["album"]]["status"]
        else:
            r["state"] = "owned" if r["folder"] else "not_owned"
        r["cousin"] = r["cousin_of"] if r["role"] == "avant" else cousins.get(r["id"])
        r["heard"] = heard.get(r["id"])
    records.sort(key=lambda r: (r["year"], ROLES.index(r["role"]) if r["role"] in ROLES else 9, r["title"]))
    intro = CONTENT / "intro.md"
    return {"records": records, "eras": load_eras(), "intro": intro.read_text() if intro.exists() else ""}
