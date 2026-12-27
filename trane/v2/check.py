"""The check of the v2 store. The v2 build runs it first; a problem stops the build.

`uv run python -m trane.v2.check [--db PATH]` prints the problems and the warnings, and exits 1 on a problem.

Problems:
- SQLite's integrity check and foreign-key check fail;
- a tagging, a credit, a factor, a connection or a text names something that does not exist;
- a tagging's origin does not match its reference (`quote` → `quote:<id>`, `measurement` → `feature:<id>`,
  `discography` → `mb:…`, `legacy:…` or `manual:…`);
- a work credit whose work is played by no track, or whose fact does not state that work;
- an entry of `content/works-manual.yaml` that is not well formed;
- a quote that is an origin or evidence is not found in the stored text of its source;
- a factor has no evidence, no kind, or a clip that is not a span; a connection has fewer than two layers (a pair of records
  with a strong tie on the tunes needs one), or joins two tracks of one record;
- the featured track of a record is not a track of that record;
- the class of a model points at a quote or a source that does not exist;
- a nomination names a chunk outside its chapter;
- a home names an unknown era or an unknown record, a record has two homes, or an era names an unknown tag (`trane.v2.eras`);
- a claim of the literature stands in a group that does not exist, a group disagrees on its count, or a side of a
  dispute is not the head of a group. `--quotes` also tests the quote of every claim against its stored text, and
  the quotes of `content/tag-seeds.yaml`.

Warnings: an outside id that is still unresolved (a record with no MusicBrainz release, a track with no recording,
a person tag with no artist id), a stored quote that is not found but that nothing uses, a record with no era, and a
reason of a home whose reference is gone.
"""

import argparse
import functools
import json
import re
import sqlite3
import sys
from pathlib import Path

from trane import content, sources as legacy_sources
from trane.v2 import era_texts, eras, store, works_manual
from trane.v2.connect.core import tune_alone
from trane.v2.connect.text_credits import names_person

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
ORIGIN_PREFIX = {"quote": ("quote:",), "measurement": ("feature:",), "discography": ("mb:", "legacy:", "manual:")}


class Refs:
    """Resolves the references the store uses: `quote:`, `source:`, `feature:`, `tagging:`, `record:`, `track:`, `mb:`,
    `legacy:`, `manual:`."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.quotes = {r["id"]: r["found"] for r in conn.execute("SELECT id, found FROM quotes")}
        self.sources = {r["id"] for r in conn.execute("SELECT id FROM sources")}
        self.features = {r["id"] for r in conn.execute("SELECT id FROM features")}
        self.taggings = {r["id"] for r in conn.execute("SELECT id FROM taggings")}
        self.records = {r["id"] for r in conn.execute("SELECT id FROM records")}
        self.factors = {r["id"] for r in conn.execute("SELECT id FROM factors")}
        self.claims = {r["id"] for r in conn.execute("SELECT id FROM claims")}
        self.tracks = {r["id"] for r in conn.execute("SELECT id FROM tracks")}
        self.mb = {
            "release": {r[0] for r in conn.execute("SELECT mb_release FROM records WHERE mb_release IS NOT NULL")},
            "release-group": {r[0] for r in conn.execute("SELECT mb_release_group FROM records WHERE mb_release_group IS NOT NULL")},
            "recording": {r[0] for r in conn.execute("SELECT mb_recording FROM tracks WHERE mb_recording IS NOT NULL")},
            "work": {r[0] for r in conn.execute("SELECT mb_work FROM track_works")},
        }
        self.used_quotes: set = set()
        self.manual, self.manual_problems = works_manual.load()

    @functools.cached_property
    def legacy(self) -> dict:
        records = {r["id"]: r for r in content.load_records()}
        albums = {}
        for r in records.values():
            if r.get("album"):
                albums[r["album"]] = content.load_yaml(f"albums/{r['album']}.yaml", {}) or {}
        return {"records": records, "albums": albums}

    def problem(self, ref: str) -> str | None:
        """None when the reference resolves, else why not."""
        kind, _, rest = ref.partition(":")
        if kind == "quote":
            self.used_quotes.add(rest)
            if rest not in self.quotes:
                return "no such quote"
            return None if self.quotes[rest] else "the quote is not found in its stored text"
        if kind == "source":
            return None if rest in self.sources else "no such source"
        if kind == "feature":
            return None if rest.isdigit() and int(rest) in self.features else "no such feature"
        if kind == "tagging":
            return None if rest.isdigit() and int(rest) in self.taggings else "no such tagging"
        if kind == "factor":
            return None if rest.isdigit() and int(rest) in self.factors else "no such factor"
        if kind == "claim":
            return None if rest in self.claims else "no such claim"
        if kind == "record":
            return None if rest in self.records else "no such record"
        if kind == "track":
            return None if rest in self.tracks else "no such track"
        if kind == "mb":
            entity, _, mbid = rest.partition("/")
            if entity not in self.mb or not UUID.match(mbid):
                return "not a MusicBrainz reference"
            return None if mbid in self.mb[entity] else f"no {entity} of the store has this id"
        if kind == "legacy":
            return self._legacy(rest)
        if kind == "manual":
            table, _, track = rest.partition("/")
            if table != "works":
                return "not a manual reference"
            if track not in self.manual:
                return f"no entry in {works_manual.FILE}"
            return None if track in self.tracks else "no such track"
        return "unknown reference kind"

    def _legacy(self, rest: str) -> str | None:
        parts = rest.split("/")
        if len(parts) < 3 or parts[0] not in ("records", "albums"):
            return "not a legacy reference"
        table = self.legacy[parts[0]]
        item = table.get(parts[1])
        if item is None:
            return f"no legacy {parts[0][:-1]} {parts[1]}"
        field = parts[2]
        if field == "personnel":
            lines = item.get("personnel") or []
            return None if len(parts) == 4 and parts[3].isdigit() and int(parts[3]) < len(lines) else "no such personnel line"
        if field in ("year", "recorded"):
            return None if item.get(field) else f"the legacy {field} is empty"
        return "unknown legacy field"


def _json(text, default):
    try:
        return json.loads(text) if text else default
    except ValueError:
        return None


def _credit_quote(conn, credit) -> str | None:
    """Why the quote behind a credit does not carry it (trane-a105): it must be about the record and name the person."""
    q = conn.execute("SELECT quote, record FROM quotes WHERE id = ?", (credit["fact"][6:],)).fetchone()
    if q["record"] != credit["record"]:
        return f"the quote is about {q['record']}"
    name = conn.execute("SELECT name FROM tags WHERE id = ?", (credit["tag"],)).fetchone()[0]
    return None if names_person(name, q["quote"]) else f"the quote does not name {name}"


def problems(db: Path | None = None) -> tuple[list, list]:
    """(problems, warnings) of the store."""
    path = db or store.DB
    if not path.exists():
        return [f"no store at {path}"], []
    conn = store.reader(path)
    errs, warns = [], []
    try:
        if conn.execute("PRAGMA user_version").fetchone()[0] != len(store.MIGRATIONS):
            errs.append("the store's schema is not current: run `uv run python -m trane.v2.store migrate`")
            return errs, warns
        ok = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if ok != "ok":
            errs.append(f"integrity: {ok}")
        for row in conn.execute("PRAGMA foreign_key_check"):
            errs.append(f"foreign key: {row[0]} row {row[1]} -> {row[2]}")
        refs = Refs(conn)

        for g in conn.execute("SELECT * FROM taggings"):
            where = f"tagging {g['id']} ({g['tag']} on {g['track'] or g['record']})"
            if not g["origin_ref"].startswith(ORIGIN_PREFIX[g["origin"]]):
                errs.append(f"{where}: origin {g['origin']} does not match {g['origin_ref']}")
            why = refs.problem(g["origin_ref"])
            if why:
                errs.append(f"{where}: {g['origin_ref']}: {why}")
            if g["track"] and not g["track"].startswith(g["record"] + "/"):
                errs.append(f"{where}: the track is not on the record")

        for c in conn.execute("SELECT rowid, * FROM credits"):
            why = refs.problem(c["fact"])
            if not why and c["fact"].startswith("quote:"):
                why = _credit_quote(conn, c)
            if why:
                errs.append(f"credit {c['rowid']} ({c['tag']} on {c['track'] or c['record']}): {c['fact']}: {why}")

        errs += refs.manual_problems
        for w in conn.execute("SELECT * FROM work_credits"):
            where = f"work credit {w['mb_work']} ({w['tag']}, {w['role']})"
            if w["mb_work"] not in refs.mb["work"]:
                errs.append(f"{where}: no track plays the work")
            why = refs.problem(w["fact"])
            if why:
                errs.append(f"{where}: {w['fact']}: {why}")
            elif w["fact"].startswith("mb:") and w["fact"] != f"mb:work/{w['mb_work']}":
                errs.append(f"{where}: {w['fact']} states another work")
            elif w["fact"].startswith("manual:") and w["mb_work"] not in {x["work"] for x in refs.manual[w["fact"].split("/", 1)[1]]["works"]}:
                errs.append(f"{where}: the entry of {w['fact']} does not hold the work")
            elif not w["fact"].startswith(("mb:", "manual:")):
                errs.append(f"{where}: {w['fact']} is no MusicBrainz or hand-made fact")

        for t in conn.execute("SELECT id, sources, clip FROM tags"):
            for ref in _json(t["sources"], []) or []:
                why = refs.problem(ref)
                if why:
                    errs.append(f"tag {t['id']}: source {ref}: {why}")
            clip = _json(t["clip"], None)
            if t["clip"] and clip is None:
                errs.append(f"tag {t['id']}: the clip is not JSON")
            elif clip and clip.get("track") not in refs.tracks:
                errs.append(f"tag {t['id']}: the clip's track {clip.get('track')} is not in the store")

        grain_ids = {"record": refs.records, "track": refs.tracks}
        factors = {}
        for f in conn.execute("SELECT * FROM factors"):
            factors[f["id"]] = f
            where = f"factor {f['id']} ({f['layer']}, {f['a']} – {f['b']})"
            for side in ("a", "b"):
                if f[side] not in grain_ids[f["grain"]]:
                    errs.append(f"{where}: no {f['grain']} {f[side]}")
            ev = _json(f["evidence"], None)
            if not ev:
                errs.append(f"{where}: no evidence")
            if not f["kind"]:
                errs.append(f"{where}: no kind")
            for side in ("clip_a", "clip_b"):
                clip = _json(f[side], None)
                if f[side] and not (isinstance(clip, dict) and isinstance(clip.get("start"), (int, float))
                                    and isinstance(clip.get("end"), (int, float)) and clip["start"] < clip["end"]):
                    errs.append(f"{where}: {side} is not a span")
            if bool(f["clip_a"]) != bool(f["clip_b"]):
                errs.append(f"{where}: a clip on one side only")
            for ref in ev or []:
                why = refs.problem(ref)
                if why:
                    errs.append(f"{where}: evidence {ref}: {why}")

        for c in conn.execute("SELECT * FROM connections"):
            where = f"connection {c['grain']} {c['a']} – {c['b']}"
            for side in ("a", "b"):
                if c[side] not in grain_ids[c["grain"]]:
                    errs.append(f"{where}: no {c['grain']} {c[side]}")
            ids = _json(c["factors"], None)
            if not ids:
                errs.append(f"{where}: no factor")
            layers = _json(c["layers"], None)
            if not isinstance(layers, dict) or (len(layers) < 2 and not tune_alone(c["grain"], layers)):
                errs.append(f"{where}: fewer than two layers")   # a strong tie on the tunes is one by itself (trane-a103)
            if c["grain"] == "track" and c["a"].split("/")[0] == c["b"].split("/")[0]:
                errs.append(f"{where}: two tracks of one record")
            for fid in ids or []:
                f = factors.get(fid)
                if f is None:
                    errs.append(f"{where}: no factor {fid}")
                elif (f["grain"], f["a"], f["b"]) != (c["grain"], c["a"], c["b"]):
                    errs.append(f"{where}: factor {fid} joins {f['a']} – {f['b']}")

        for r in conn.execute("SELECT id, featured FROM records WHERE featured IS NOT NULL"):
            if r["featured"] not in refs.tracks or not r["featured"].startswith(r["id"] + "/"):
                errs.append(f"record {r['id']}: the featured track {r['featured']} is not a track of the record")
        for c in conn.execute("SELECT key, ref FROM classes"):
            why = refs.problem(c["ref"])
            if why:
                errs.append(f"class {c['key']}: {c['ref']}: {why}")

        # A nomination (trane-a106): its records and its source are foreign keys; its chunks stand in its chapter.
        for x in conn.execute("SELECT * FROM nominations"):
            where = f"nomination {x['id']} ({x['a']} – {x['b']}, {x['source']})"
            for side in ("chunks_a", "chunks_b"):
                for cid in _json(x[side], None) or []:
                    source, _, n = str(cid).rpartition("#")
                    if source != x["source"] or not n.isdigit() or not x["first"] <= int(n) <= x["last"]:
                        errs.append(f"{where}: {side}: {cid} is no chunk of the chapter")
            if x["chapter"] is not None and not x["chapter_title"]:
                errs.append(f"{where}: a chapter with no title")

        # The claims of the literature (trane-a107): the names and the source are foreign keys.
        for x in conn.execute("SELECT id, grp FROM claims WHERE grp NOT IN (SELECT id FROM claims WHERE grp = id)"):
            errs.append(f"claim {x['id']}: its group {x['grp']} has no head")
        for x in conn.execute("SELECT grp FROM claims GROUP BY grp HAVING count(DISTINCT voices) > 1 OR max(voices) > count(*)"):
            errs.append(f"claims of group {x['grp']}: they do not agree on the voices, or count more voices than claims")
        for x in conn.execute("SELECT a, b FROM claim_disputes WHERE a NOT IN (SELECT grp FROM claims) OR b NOT IN (SELECT grp FROM claims)"):
            errs.append(f"dispute {x['a']} – {x['b']}: a side is not the head of a group")

        for t in conn.execute("SELECT id, kind, sources FROM texts"):
            refs_list = _json(t["sources"], None)
            if refs_list is None:
                errs.append(f"text {t['id']}: sources is not a JSON list")
            for ref in refs_list or []:
                why = refs.problem(ref)
                if why:
                    errs.append(f"text {t['id']} ({t['kind']}): source {ref}: {why}")

        # A path (trane-a99): a title, a kind, steps in order, one track per record, a clip on every step, and from the
        # second step on a reason: a factor that joins the step with the one before, or a term with its origins.
        tag_ids = {r[0] for r in conn.execute("SELECT id FROM tags")}
        for p in conn.execute("SELECT id, title, kind, subject FROM paths WHERE status = 'shown'").fetchall():
            steps = conn.execute("SELECT * FROM path_steps WHERE path = ? ORDER BY position", (p["id"],)).fetchall()
            if not p["title"] or not p["kind"] or not p["subject"]:
                errs.append(f"path {p['id']}: no title, kind or subject")
            if [s["position"] for s in steps] != list(range(1, len(steps) + 1)) or len(steps) < 2:
                errs.append(f"path {p['id']}: its steps are not numbered from 1 on, or it has fewer than two")
            if len({s["track"].split("/")[0] for s in steps}) != len(steps):
                errs.append(f"path {p['id']}: two steps on one record")
            for before, s in zip([None] + steps[:-1], steps):
                where = f"path {p['id']} step {s['position']}"
                if s["track"] not in refs.tracks:
                    errs.append(f"{where}: no track {s['track']}")
                if s["start"] is None or s["end"] is None or not s["end"] > s["start"] >= 0:
                    errs.append(f"{where}: the clip is not a span")
                ground = _json(s["ground"], None) or {}
                for ref in ground.get("refs") or []:
                    why = refs.problem(ref)
                    if why:
                        errs.append(f"{where}: {ref}: {why}")
                if ground.get("tag") and ground["tag"] not in tag_ids:
                    errs.append(f"{where}: no tag {ground.get('tag')}")
                if s["factor"] is not None:
                    f = factors.get(s["factor"])
                    if f is None:
                        errs.append(f"{where}: no factor {s['factor']}")
                    elif before is None or {f["a"], f["b"]} != {before["track"], s["track"]}:
                        errs.append(f"{where}: factor {s['factor']} does not join it with the step before")
                elif before is not None and not (ground.get("tag") and ground.get("refs")):
                    errs.append(f"{where}: no factor and no term joins it with the step before")
            if not conn.execute("SELECT 1 FROM texts WHERE kind = 'path' AND path = ? AND track IS NULL", (p["id"],)).fetchone():
                errs.append(f"path {p['id']}: no intro")
        for s in conn.execute("SELECT step.path, step.position FROM path_steps step WHERE step.path NOT IN (SELECT id FROM paths WHERE status = 'shown')"):
            errs.append(f"path {s['path']} step {s['position']}: a step of a path that is not shown")

        for q in conn.execute("SELECT id FROM quotes WHERE found = 0"):
            if q["id"] not in refs.used_quotes:
                warns.append(f"quote {q['id']}: not found in a stored text; nothing uses it")

        errs += _curated(conn, refs)
        era_errs, era_warns = eras.check(conn, refs)
        errs += era_errs
        warns += era_warns
        errs += era_texts.check(conn, refs)

        for r in conn.execute("SELECT id, mb_note FROM records WHERE mb_release IS NULL"):
            warns.append(f"record {r['id']}: no MusicBrainz release ({r['mb_note']})")
        n = conn.execute("SELECT count(*) FROM tracks WHERE mb_recording IS NULL").fetchone()[0]
        if n:
            warns.append(f"{n} tracks with no MusicBrainz recording")
        n = conn.execute("SELECT count(*) FROM tags WHERE type = 'person' AND mbid IS NULL").fetchone()[0]
        if n:
            warns.append(f"{n} person tags with no MusicBrainz artist")
        for r in conn.execute("SELECT id FROM records WHERE id NOT IN (SELECT record FROM tracks)"):
            warns.append(f"record {r['id']}: no tracks")
    finally:
        conn.close()
    return errs, warns


def _curated(conn, refs: Refs) -> list:
    """The problems of the curated lists (trane-a108): the caps, the references and the pins."""
    from trane.v2 import curate, textcheck
    from trane.v2 import write as W

    errs = []
    rows = curate.stored(conn)
    pins = curate.pinned_pairs(conn)
    count: dict = {}
    for (rid, other), k in rows.items():
        where = f"curated {rid} -> {other}"
        for x in (rid, other):
            if x not in refs.records:
                errs.append(f"{where}: no record {x}")
        count.setdefault((rid, k["list"]), []).append(k["position"])
        if bool(k["pinned"]) != (tuple(sorted((rid, other))) in pins):
            errs.append(f"{where}: `pinned` does not match the shown paths")
        if k["basis"] == "grounded" and not any(p["grounds"] or p.get("facts") for p in k["points"]):
            errs.append(f"{where}: the basis is `grounded` and no point has a ground")
        for p in k["points"]:
            if p.get("memory") and p["grounds"]:
                errs.append(f"{where}: a point from memory carries a reference")
            if not p.get("memory") and not p["grounds"] and not p.get("facts"):
                errs.append(f"{where}: a point with no ground is not marked as memory")
            for g in p["grounds"]:
                why = refs.problem(g["ref"])
                if why:
                    errs.append(f"{where}: ground {g['ref']}: {why}")
        for t in k["tracks"]:
            why = refs.problem(t["factor"])
            sides = {t["a"].split("/")[0], t["b"].split("/")[0]}
            if why or t["a"] not in refs.tracks or t["b"] not in refs.tracks or sides != {rid, other}:
                errs.append(f"{where}: the pair of tracks {t['a']} and {t['b']}: {why or 'not a track of each record'}")
        if not conn.execute("SELECT 1 FROM texts WHERE kind = 'connection' AND a = ? AND b = ?", tuple(sorted((rid, other)))).fetchone():
            errs.append(f"{where}: the pair has no text")
    for (rid, name), places in count.items():
        if len(places) > curate.CAP[name]:
            errs.append(f"curated {rid}: {len(places)} connections {name}; the cap is {curate.CAP[name]}")
        if sorted(places) != list(range(1, len(places) + 1)):
            errs.append(f"curated {rid}: the places of the list {name} are not numbered from 1")
    for t in conn.execute("SELECT * FROM texts WHERE kind = 'connection'"):
        where = f"text {t['id']} (connection {t['a']} and {t['b']})"
        if (t["a"], t["b"]) not in rows and (t["b"], t["a"]) not in rows:
            errs.append(f"{where}: no record keeps the pair")
        if textcheck.words(t["head"]) > W.CONNECTION_LIMITS["head"] or textcheck.words(t["body"]) > W.CONNECTION_LIMITS["body"]:
            errs.append(f"{where}: the head or the body is over its word limit")
        for x in _json(t["sentences"], []) or []:
            for g in x.get("grounds") or []:
                why = refs.problem(g)
                if why:
                    errs.append(f"{where}: ground {g}: {why}")
    return errs


def verify_quotes(conn: sqlite3.Connection) -> int:
    """Test every quote against its stored text again and set `found`. Returns the number that changed."""
    changed = 0
    texts: dict = {}
    for q in conn.execute("SELECT id, source, quote, found FROM quotes").fetchall():
        if q["source"] not in texts:
            t = legacy_sources.text_of(q["source"])
            texts[q["source"]] = t if t is not None and not legacy_sources.thin(t) else None
        text = texts[q["source"]]
        found = int(text is not None and legacy_sources.find(q["quote"], text) is not None)
        if found != q["found"]:
            conn.execute("UPDATE quotes SET found = ? WHERE id = ?", (found, q["id"]))
            changed += 1
    return changed


def seeds() -> list:
    """The claims of `content/tag-seeds.yaml` whose quote the stored text of the source does not hold."""
    from trane.v2 import pack

    out = []
    for tag in content.load_yaml("tag-seeds.yaml", {}) or {}:
        try:
            pack.seed_claims(tag)
        except (ValueError, OSError) as e:
            out.append(str(e))
    return out


def lost_claims(conn: sqlite3.Connection) -> list:
    """The claims whose quote no longer stands in the stored text."""
    by: dict = {}
    for c in conn.execute("SELECT id, source, quote FROM claims ORDER BY source, id"):
        by.setdefault(c["source"], []).append((c["id"], c["quote"]))
    out = []
    for source, claims in by.items():
        # A quote may run over a page: the reader saw the text without the page marks (`claims.pieces`).
        text = legacy_sources.MARKS.sub("\n", legacy_sources.text_of(source) or "")
        gone = set(legacy_sources.lost([q for _, q in claims], text))
        out += [f"claim {i}: its quote is not found in the stored text of {source}" for i, q in claims if q in gone]
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Check the v2 store.")
    ap.add_argument("--db", type=Path, default=None)
    ap.add_argument("--quotes", action="store_true", help="test every quote against its stored text again first")
    args = ap.parse_args(argv)
    if args.quotes:
        with store.writer(args.db) as conn:
            print(f"{verify_quotes(conn)} quote(s) changed state")
    errs, warns = problems(args.db)
    if args.quotes:
        with store.reader(args.db) as conn:
            errs += lost_claims(conn) + era_texts.lost_passages(conn) + seeds()
    for w in warns:
        print(f"warning: {w}")
    for e in errs:
        print(e)
    print(f"{len(errs)} problem(s), {len(warns)} warning(s)")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
