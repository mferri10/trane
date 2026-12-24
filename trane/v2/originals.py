"""The original album, when the shelf holds a box or a reissue in its place (Marco, 2026-12-24, trane-a100).

    uv run python -m trane.v2.originals apply [--dry]

`content/originals.yaml` names, per folder of the shelf, the files of the original album in its order. Every import reads
the shelf through that list (`import_legacy.shelf_tracks`), so a new record gets those tracks only. `apply` does the same
for the records that are in the store already: it drops the other tracks with what hangs on them. A quote about such a
track stays with the record. A path that steps on one goes away, and the next `paths run` writes it again. The audio and
the evidence stay on the disk. It is safe to run again. Then `features load`, `tags assign` and `connect run` follow.
"""

import argparse
import json

from trane.v2 import import_legacy, store


def apply(conn) -> dict:
    """{record: {"dropped": [slug], "paths": [path id]}} for the records that change."""
    out = {}
    for r in conn.execute("SELECT id, folder, featured FROM records WHERE folder IS NOT NULL ORDER BY id").fetchall():
        keep = import_legacy.original_files(r["folder"])
        if keep is None:
            continue
        tracks = conn.execute("SELECT id, slug, disc, file FROM tracks WHERE record = ?", (r["id"],)).fetchall()
        gone = [t for t in tracks if t["file"] not in keep]
        per_disc: dict = {}
        places: list = []
        by_file = {t["file"]: t for t in tracks}
        for f in keep:
            t = by_file.get(f)
            if t is None:
                raise ValueError(f"{r['id']}: the store has no track {f}")
            per_disc[t["disc"]] = per_disc.get(t["disc"], 0) + 1
            places.append((per_disc[t["disc"]], t["id"]))
        # A place is taken once per disc: every track moves out of the way first.
        conn.execute("UPDATE tracks SET position = -1 - position WHERE record = ?", (r["id"],))
        conn.executemany("UPDATE tracks SET position = ? WHERE id = ?", places)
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
        out[r["id"]] = {"dropped": [t["slug"] for t in gone], "paths": paths}
    return out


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
