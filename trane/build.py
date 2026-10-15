"""Compile the content into the bundle: one JSON file per view, under data/build.

`uv run python -m trane.build [--out DIR] [--no-check]` reads the YAML once through the cached loaders, runs
`trane.check`, and writes the bundle. A red check writes nothing and exits 1. The writes go to a temp dir next to
the target and one rename makes them live, so a reader never sees a half bundle.

The server serves the bundle at `/content/` and keeps it fresh by itself: `ensure()` compares the content tree
with the stamp the bundle was built from and rebuilds when a file moved. The shapes are the Angular app's data
contract; `docs/architecture.md` lists them.
"""

import argparse
import copy
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from trane import content
from trane.content import (
    ROOT,
    citation,
    intro_text,
    literature_notes,
    load_albums,
    load_eras,
    load_literature,
    load_records,
    load_sources,
    load_threads,
    load_yaml,
    record_texts,
    records_index,
    resolve_cites,
    stop_id,
)

BUILD = ROOT / "data" / "build"
MANIFEST = "manifest.json"
# Record fields that stay in the YAML's own world: the folder matcher and the cover pin.
RECORD_PRIVATE = ("match", "folder", "mbid")

_LOCK = threading.RLock()  # re-entrant: ensure() holds it while build() takes it again
# The stamps of the bundle on disk, read from its manifest once, then kept by every build in this process.
_BUILT: dict = {"out": None, "content": None, "overrides": None}


class BuildError(Exception):
    """The content check found problems; the bundle was not written."""


# ---------------------------------------------------------------- views


def library_view(albums: dict) -> dict:
    """Album summaries (with `record`), the concepts, the pairings, the threads. The app loads it once."""
    return {
        "albums": [
            {k: a[k] for k in ("id", "title", "artist", "year", "companion", "blurb", "record") if k in a}
            | {"tracks": [{"id": t["id"], "title": t["title"]} for t in a["tracks"]]}
            for a in albums.values()
        ],
        "concepts": load_yaml("concepts.yaml", []) or [],
        "pairings": load_yaml("pairings.yaml", []) or [],
        "threads": load_threads(),
    }


def record_view(album: dict, records: list) -> dict:
    """One album in full: tracks with overrides, notes, sections and form spans; its `literature`; its `stop`."""
    a = copy.deepcopy(album)
    a.pop("allTracks", None)
    a["literature"] = load_literature(a["id"])
    record = next((r for r in records if r["id"] == a["record"]), None)
    a["stop"] = stop_id(record, records) if record else None
    for t in a["tracks"]:
        t["notes"] = sorted(t["notes"] + literature_notes(a["literature"], t["id"]), key=lambda n: (n.get("t", 0), n.get("kind") == "literature"))
    return a


def _stop_record(r: dict, sources: dict) -> dict:
    out = {k: v for k, v in r.items() if k not in RECORD_PRIVATE}
    out["refs"] = resolve_cites(record_texts(r), sources)[0]
    out["essay_refs"] = resolve_cites([r["essay"]], sources)[0]
    return out


def stop_view(albums: dict, records: list, sources: dict, classic_id: str) -> dict:
    """One stop: the classic, its cousin, its further answers, the pairing, the albums' track lists, the cited sources."""
    by_id = {r["id"]: r for r in records}
    c = by_id[classic_id]
    parts = {
        "classic": _stop_record(c, sources),
        "cousin": _stop_record(by_id[c["cousin"]], sources) if c["cousin"] in by_id else None,
        "others": [_stop_record(by_id[i], sources) for i in c["others"] if i in by_id],
    }
    recs = [parts["classic"], parts["cousin"], *parts["others"]]
    used = sorted({i for r in recs if r for i in r["refs"] + r["essay_refs"]})
    pairings = load_yaml("pairings.yaml", []) or []
    stop_albums = {}
    for r in recs:
        if r and r["album"] in albums:
            a = albums[r["album"]]
            stop_albums[a["id"]] = {k: a.get(k) for k in ("id", "title", "artist", "year", "record")} | {
                "tracks": [{"id": t["id"], "title": t["title"]} for t in a["tracks"]]
            }
    return {
        "id": classic_id,
        **parts,
        "pairing": next((p for p in pairings if p["id"] == c["pairing"]), None),
        "albums": stop_albums,
        "sources": {i: {"cite": citation(sources[i]), "href": sources[i]["url"]} for i in used},
    }


def concept_views(albums: dict, records: list) -> dict:
    """Every concept with every note and excerpt that names it, in one pass over the albums."""
    concepts = load_yaml("concepts.yaml", []) or []
    order = {r["id"]: i for i, r in enumerate(records)}
    uses = {c["id"]: {"notes": [], "excerpts": []} for c in concepts}
    for a in sorted(albums.values(), key=lambda a: (a.get("year") or 0, order.get(a["record"], len(order)), a["title"])):
        head = {"album": a["id"], "albumTitle": a["title"], "artist": a.get("artist", ""), "year": a.get("year")}
        titles = {t["id"]: t["title"] for t in a["tracks"]}
        for t in a["tracks"]:
            for n in t["notes"]:
                for cid in n.get("concepts") or []:
                    if cid in uses:
                        uses[cid]["notes"].append(head | {"track": t["id"], "trackTitle": t["title"], "t": n.get("t", 0), "id": n["id"], "title": n.get("title", "")})
        for e in load_literature(a["id"]):
            for cid in e["concepts"]:
                if cid in uses:
                    uses[cid]["excerpts"].append(head | {"trackTitle": titles.get(e["track"], "")} | e)
    return {c["id"]: {"concept": c} | uses[c["id"]] for c in concepts}


def text_views() -> dict:
    """The intro and each era in full, for the panel's text pane."""
    out = {"intro": {"id": "intro", "kind": "intro", "title": "Before the first record", "body": intro_text()}}
    for e in load_eras():
        out[e["id"]] = {"kind": "era"} | e
    return out


def views() -> dict:
    """Every file of the bundle: path -> data."""
    albums = load_albums()
    records = records_index(albums)
    sources = load_sources()
    out = {"timeline.json": content.timeline(albums), "library.json": library_view(albums)}
    for cid, data in concept_views(albums, records).items():
        out[f"concept/{cid}.json"] = data
    for tid, data in text_views().items():
        out[f"text/{tid}.json"] = data
    out["landing.json"] = content.load_landing() or content.EMPTY_LANDING
    out.update(record_and_stop_views(albums, records, sources))
    return out


def record_and_stop_views(albums: dict, records: list, sources: dict) -> dict:
    """The files that an Edit-mode save can change: one per album, one per stop."""
    out = {}
    for album_id in albums:
        out[f"record/{album_id}.json"] = record_view(albums[album_id], records)
    for r in records:
        if r["role"] == "classic":
            out[f"stop/{r['id']}.json"] = stop_view(albums, records, sources, r["id"])
    return out


# ---------------------------------------------------------------- stamps


def _digest(paths) -> str:
    h = hashlib.sha1()
    for p in sorted(paths):
        try:
            st = p.stat()
        except FileNotFoundError:
            continue
        h.update(f"{p.name}:{st.st_mtime_ns}:{st.st_size}\n".encode())
    return h.hexdigest()


def stamps() -> dict:
    """What the content is now: one digest for the tree, one for the overrides. The build records them."""
    return {"content": _digest(p for p in content.CONTENT.rglob("*") if p.is_file()), "overrides": _digest([content.OVERRIDES])}


def _commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _dump(path: Path, data) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_text(body)
    return len(body.encode())


def _manifest(out: Path, files: dict, stamp: dict) -> None:
    data = {"built": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "commit": _commit(), **stamp, "files": files}
    _dump(out / MANIFEST, data)


# ---------------------------------------------------------------- build


def build(out: Path | None = None, check: bool = True) -> dict:
    """Write the whole bundle. With `check`, a red `trane.check` raises BuildError and writes nothing."""
    out = out or BUILD
    with _LOCK:
        stamp = stamps()
        if check:
            from trane import check as checker

            found = checker.problems()
            if found:
                raise BuildError("\n".join(found))
        data = views()
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=".build-", dir=out.parent))
        try:
            files = {path: _dump(tmp / path, body) for path, body in data.items()}
            _manifest(tmp, files, stamp)
            old = out.with_name(out.name + ".old")
            if old.exists():
                shutil.rmtree(old)
            if out.exists():
                out.rename(old)
            tmp.rename(out)
            if old.exists():
                shutil.rmtree(old)
        finally:
            if tmp.exists():
                shutil.rmtree(tmp)
        _BUILT.update(out=out, **stamp)
        return files


def rebuild_records(out: Path | None = None) -> None:
    """After an Edit-mode save: rewrite the record and stop files in place, and move the overrides stamp on."""
    out = out or BUILD
    with _LOCK:
        stamp = stamps()
        albums = load_albums()
        records = records_index(albums)
        files = json.loads((out / MANIFEST).read_text()).get("files", {}) if (out / MANIFEST).exists() else {}
        for path, body in record_and_stop_views(albums, records, load_sources()).items():
            files[path] = _dump(out / path, body)
        _manifest(out, files, stamp)
        _BUILT.update(out=out, **stamp)


def _built(out: Path) -> dict:
    if _BUILT["out"] != out:
        _BUILT.update(out=out, content=None, overrides=None)
        manifest = out / MANIFEST
        if manifest.exists():
            try:
                m = json.loads(manifest.read_text())
                _BUILT.update(content=m.get("content"), overrides=m.get("overrides"))
            except ValueError:
                pass
    return _BUILT


def ensure(out: Path | None = None) -> None:
    """Keep the bundle in step with the content. A changed YAML rebuilds everything; a changed override rebuilds
    the records and the stops. Nothing happens when the stamps match. The check never runs here."""
    out = out or BUILD  # read at call time: the tests point BUILD at tmp
    with _LOCK:
        built, now = _built(out), stamps()
        if built["content"] != now["content"] or not (out / MANIFEST).exists():
            build(out, check=False)
        elif built["overrides"] != now["overrides"]:
            rebuild_records(out)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Compile the content into per-view JSON files.")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--no-check", action="store_true", help="skip trane.check")
    args = ap.parse_args(argv)
    try:
        files = build(args.out, check=not args.no_check)
        out = args.out or BUILD
    except BuildError as e:
        print(e)
        print(f"{len(str(e).splitlines())} problem(s): nothing written", file=sys.stderr)
        sys.exit(1)
    total = sum(files.values())
    print(f"{len(files)} files, {total / 1024:.0f} KB, in {os.path.relpath(out, ROOT)}")


if __name__ == "__main__":
    main()
