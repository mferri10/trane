"""The original album, when the shelf holds a box or a reissue in its place (Marco, 2026-12-24, trane-a100).

    uv run python -m trane.v2.originals apply [--dry]

`content/originals.yaml` names, per folder of the shelf, the files of the original album in its order. Every import reads
the shelf through that list (`import_legacy.shelf_tracks`), so a new record gets those tracks only. `apply` does the same
for the records that are in the store already: it drops the other tracks with what hangs on them. A quote about such a
track stays with the record. A path that steps on one goes away, and the next `paths run` writes it again. The audio and
the evidence stay on the disk. A track that the folder lacks comes from another folder of the shelf
(`../<folder>/<file>`): `apply` adds it. It is safe to run again. Then `features load`, `tags assign` and `connect run` follow.
"""

import argparse
import json

from trane import content
from trane.v2 import curate, import_legacy, store
from trane.v2 import musicbrainz as mb


def add(conn, r, file: str) -> dict:
    """A track of the album that the store lacks, with its works and players, from the file that the list names. Its
    evidence comes next: the stages `stems`, `evidence`, `pack` and `tags` of the record's job run again."""
    imp = import_legacy.Import(conn, log=lambda *_: None)
    for row in conn.execute("SELECT id, mbid FROM tags WHERE type = 'person' AND mbid IS NOT NULL"):
        imp.person_by_mbid[row["mbid"]] = row["id"]
    s = next(x for x in import_legacy.shelf_tracks(content.MUSIC_ROOT / r["folder"]) if x["file"] == file)
    slug = content.slug(s["title"]) or "track"
    if conn.execute("SELECT 1 FROM tracks WHERE record = ? AND slug = ?", (r["id"], slug)).fetchone():
        raise ValueError(f"{r['id']}: the store has a track {slug} from another file than {file}")
    rel = mb.release(r["mb_release"]) if r["mb_release"] else None
    recording = imp.shelf_track(r["id"], s, s["title"], slug, 1000 + (s["number"] or 0), rel, mb.tracks_of(rel) if rel else [])
    if recording:
        imp.people({"id": r["id"]}, {}, rel, {recording: f"{r['id']}/{slug}"})
    return {"id": f"{r['id']}/{slug}", "slug": slug, "disc": s["disc"], "file": file}


def apply(conn) -> dict:
    """{record: {"added": [slug], "dropped": [slug], "paths": [path id]}} for the records that change."""
    out = {}
    for r in conn.execute("SELECT id, folder, featured, mb_release FROM records WHERE folder IS NOT NULL ORDER BY id").fetchall():
        keep = import_legacy.original_files(r["folder"])
        if keep is None:
            continue
        tracks = conn.execute("SELECT id, slug, disc, file FROM tracks WHERE record = ?", (r["id"],)).fetchall()
        gone = [t for t in tracks if t["file"] not in keep]
        per_disc, added = {}, []
        # A place is taken once per disc: every track moves out of the way first.
        conn.execute("UPDATE tracks SET position = -1 - position WHERE record = ?", (r["id"],))
        places: list = []
        by_file = {t["file"]: t for t in tracks}
        for f in keep:
            t = by_file.get(f)
            if t is None:
                t = by_file[f] = add(conn, r, f)
                added.append(t["slug"])
            per_disc[t["disc"]] = per_disc.get(t["disc"], 0) + 1
            places.append((per_disc[t["disc"]], t["id"]))
        conn.executemany("UPDATE tracks SET position = ? WHERE id = ?", places)
        if added:
            out[r["id"]] = {"added": added}
        if not gone:
            continue
        ids = [t["id"] for t in gone]
        marks = ", ".join("?" for _ in ids)
        paths = [p[0] for p in conn.execute(f"SELECT DISTINCT path FROM path_steps WHERE track IN ({marks}) ORDER BY path", ids)]
        conn.executemany("DELETE FROM paths WHERE id = ?", [(p,) for p in paths])
        conn.execute(f"UPDATE quotes SET track = NULL, t = NULL WHERE track IN ({marks})", ids)
        # A sentence that gives an era or a style to such a track says nothing about the original album.
        conn.execute(f"UPDATE tag_classes SET relation = 'mentions', track = NULL, named_by = NULL, words = '' WHERE track IN ({marks})", ids)
        conn.execute(f"DELETE FROM tracks WHERE id IN ({marks})", ids)
        if r["featured"] in {t["slug"] for t in gone} | set(ids):
            conn.execute("UPDATE records SET featured = NULL WHERE id = ?", (r["id"],))
        out[r["id"]] = out.get(r["id"], {}) | {"dropped": [t["slug"] for t in gone], "paths": paths}
    left_behind(conn)
    return out


def left_behind(conn) -> None:
    """What still points at a dropped track with no foreign key: the credits of a work that no track plays any more, the
    clip of a term (the build then takes the best measured passage of the term, or the moment of a quote), what a
    curated connection says and shows of such a track, and the mark that a path uses a connection."""
    conn.execute("DELETE FROM work_credits WHERE mb_work NOT IN (SELECT mb_work FROM track_works)")
    tracks = {t[0] for t in conn.execute("SELECT id FROM tracks")}
    for t in conn.execute("SELECT id, clip FROM tags WHERE clip IS NOT NULL").fetchall():
        if (store.loads(t["clip"]) or {}).get("track") not in tracks:
            conn.execute("UPDATE tags SET clip = NULL WHERE id = ?", (t["id"],))
    # A point or a sentence that rests on a link of a dropped track speaks of that track: it goes whole. The record is due
    # again at the next curating, which writes the text anew.
    gone = {f"factor:{f['id']}" for f in conn.execute("SELECT id, a, b FROM factors WHERE grain = 'track'") if not {f["a"], f["b"]} <= tracks}
    for c in conn.execute("SELECT record, other, points, tracks FROM curated").fetchall():
        points, pairs = store.loads(c["points"]), store.loads(c["tracks"])
        said = [p for p in points if not gone & {g["ref"] for g in p.get("grounds") or []}] or points   # none left: the check says so
        keep = [p for p in pairs if p["a"] in tracks and p["b"] in tracks]
        if len(said) < len(points) or len(keep) < len(pairs):
            conn.execute("UPDATE curated SET points = ?, tracks = ? WHERE record = ? AND other = ?", (store.dumps(said), store.dumps(keep), c["record"], c["other"]))
    for t in conn.execute("SELECT id, body, sentences FROM texts WHERE kind = 'connection'").fetchall():
        sentences, body = store.loads(t["sentences"]) or [], t["body"]
        out = [s for s in sentences if gone & set(s.get("grounds") or [])]
        for s in out:
            body = " ".join(body.replace(s["text"], " ").split())
        if out:
            conn.execute("UPDATE texts SET body = ?, sentences = ? WHERE id = ?", (body, store.dumps([s for s in sentences if s not in out]), t["id"]))
    curate.repin(conn)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Keep only the tracks of the original album in the store.")
    ap.add_argument("do", choices=("apply",))
    ap.add_argument("--dry", action="store_true", help="say what would go, and write nothing")
    args = ap.parse_args(argv)
    if not args.dry:
        store.backup()
    with store.writer() as conn:
        conn.execute("SAVEPOINT originals")
        got = apply(conn)
        if args.dry:
            conn.execute("ROLLBACK TO originals")
    print(json.dumps(got, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
