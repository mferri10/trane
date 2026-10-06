"""Write an album YAML skeleton from a folder in the music library and its audio tags.

Run via `uv run python -m trane.scaffold <folder> [--stdout]`. <folder> is a folder name in the
music library (or a path). The file goes to content/albums/<id>.yaml; an existing file is never
overwritten. <id> is the id of the record in records.yaml whose `match` hits the folder, else a
slug of the album title. Nothing in the library is renamed or written.
"""

import re
import sys
from pathlib import Path

import mutagen
import yaml

from trane import content
from trane.covers import AUDIO_EXT


def _tag(tags, key):
    v = tags.get(key) if tags else None
    if isinstance(v, list):
        v = v[0] if v else None
    return str(v).strip() if v else None


def _number(s):
    m = re.match(r"\d+", s or "")
    return int(m.group()) if m else None


def read_track(path: Path) -> dict:
    try:
        f = mutagen.File(path, easy=True)
    except Exception:
        f = None
    # An untagged file is an empty mapping, so test for None, not truth.
    tags = f.tags if f is not None else None
    # File name fallback: "1-23 Title.mp3" (disc-track) or "05 title.mp3".
    m = re.match(r"^(?:(\d+)-)?(\d+)[\s.\-_]+(.*)$", path.stem)
    return {
        "title": _tag(tags, "title") or (m and m.group(3).strip()) or path.stem,
        "disc": _number(_tag(tags, "discnumber")) or (m and m.group(1) and int(m.group(1))),
        "number": _number(_tag(tags, "tracknumber")) or (m and int(m.group(2))),
        "duration": round(f.info.length, 1) if f is not None and f.info else None,
        "album": _tag(tags, "album"),
        "artist": _tag(tags, "albumartist") or _tag(tags, "artist"),
        "year": _number(_tag(tags, "date")),
    }


def skeleton(folder: Path) -> tuple[str, dict]:
    """(album id, album dict) for a folder."""
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO_EXT)
    if not files:
        raise SystemExit(f"no audio files in {folder}")
    rows = [(p, read_track(p)) for p in files]
    rows.sort(key=lambda r: (r[1]["disc"] or 0, r[1]["number"] or 0, str(r[0])))
    first = rows[0][1]
    discs = {r["disc"] for _, r in rows if r["disc"]}
    tracks, seen = [], set()
    for p, r in rows:
        tid = base = content.slug(r["title"]) or content.slug(p.stem)
        n = 2
        while tid in seen:
            tid, n = f"{base}-{n}", n + 1
        seen.add(tid)
        t = {"title": r["title"], "id": tid, "file": str(p.relative_to(folder))}
        if len(discs) > 1:
            t["disc"] = r["disc"]
        t["duration"] = r["duration"]
        tracks.append(t)
    record = next((r for r in content.load_records() if content.matches(r, folder.name)), None)
    title = (record or {}).get("title") or first["album"] or folder.name
    album_id = record["id"] if record else content.slug(title)
    album = {
        "title": title,
        "artist": (record or {}).get("artist") or first["artist"] or "",
        "year": (record or {}).get("year") or first["year"],
        "dir": folder.name,
        "status": "draft",
        "tracks": tracks,
    }
    return album_id, album


HEADER = """\
# Skeleton from `trane.scaffold`. Keep only the tracks you annotate.
# `year` is the recording year: the tags and the folder name often carry the reissue year.
"""


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    to_stdout = "--stdout" in args
    args = [a for a in args if a != "--stdout"]
    if len(args) != 1:
        raise SystemExit("usage: python -m trane.scaffold <folder> [--stdout]")
    folder = Path(args[0])
    if not folder.is_dir():
        folder = content.MUSIC_ROOT / args[0]
    if not folder.is_dir():
        raise SystemExit(f"no such folder: {args[0]}")
    album_id, album = skeleton(folder)
    text = HEADER + yaml.safe_dump(album, sort_keys=False, allow_unicode=True, width=100)
    if to_stdout:
        print(text, end="")
        return
    out = content.CONTENT / "albums" / f"{album_id}.yaml"
    if out.exists():
        raise SystemExit(f"{out} exists; not overwritten (use --stdout)")
    out.write_text(text)
    print(out)


if __name__ == "__main__":
    main()
