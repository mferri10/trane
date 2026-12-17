"""Listened marks on a record of the new version (trane-a97).

One mark per record (Marco, pre-brief of trane-a97): a mark made in one version shows in the other. A record that
legacy holds as an album keeps its mark under the legacy kind `album`, with the album id. A record that only the new
version holds keeps it under the kind `record`. The app reads and writes the kind `record` for both.
"""

from trane import content
from trane.v2 import build

KIND = "record"


def albums() -> dict:
    """Record id of the bundle → the id of its legacy album page, or None when legacy has none."""
    known = content.load_albums()
    legacy = {r["id"]: r["album"] for r in content.load_records() if r.get("album") in known}
    return {rid: legacy.get(rid) for rid in build.record_ids()}


def target(record: str) -> tuple[str, str] | None:
    """The kind and id under which the mark of a record is kept; None for an unknown record."""
    known = albums()
    if record not in known:
        return None
    return ("album", known[record]) if known[record] else (KIND, record)


def view(marks: dict) -> dict:
    """The marks of a user with the kind `record` filled in: the record's own mark, or the mark of its album."""
    own = marks.get(KIND) or {}
    out = {}
    for rid, album in albums().items():
        day = (marks.get("album") or {}).get(album) if album else own.get(rid)
        if day:
            out[rid] = day
    return {**marks, KIND: out}
