"""Import the legacy records into the store, read only.

`uv run python -m trane.v2.import_legacy [--offline] [--only ID ...]` reads `content/` and the shelf, never writes
there, and fills the store with:

- the 37 records and every track in each record's folder on the shelf (the legacy YAML lists only annotated tracks);
- the MusicBrainz ids: release group, release, recordings, works, artists, labels, places;
- the sources of `content/sources.yaml` with their stance, and the excerpts of `content/literature/` as quotes;
- tags: persons and labels and places (MusicBrainz credits, else the legacy personnel and recording lines), the
  concepts as term tags (two of them as style tags: `LEGACY_STYLES`), the eras as era tags with no record, and the
  works as tune tags. The label is the label of the first release of the record (`mb.first_label`);
- who wrote each work (`work_credits`): the composer, writer and lyricist relations of the works of the release,
  each a person tag with its MusicBrainz artist id;
- the hand-made work links of `content/works-manual.yaml` (`trane.v2.works_manual`), for tracks that MusicBrainz
  links to no work;
- taggings, each with its origin: a stored quote (`quote:<id>`), a MusicBrainz credit (`mb:release/<id>`,
  `mb:recording/<id>`) or a legacy discography line (`legacy:records/<id>/personnel/<n>`, `…/recorded`).
  Eras and styles go onto records by `trane.v2.tags`, from quotes only.

Legacy notes, sections, form spans, pairings and threads stay in legacy. A legacy note is never an origin.

The import runs again without harm: it replaces the rows that came from legacy and keeps everything else. With
`--offline` it uses the MusicBrainz cache only; a record the cache cannot resolve stays unresolved. A name with no
clear MusicBrainz match stays unresolved and is listed in the report. No id is invented.
"""

import argparse
import hashlib
import re
import sys
from pathlib import Path

import mutagen

from trane import content, sources as legacy_sources
from trane.v2 import musicbrainz as mb
from trane.v2 import store
from trane.v2 import works_manual

AUDIO_EXT = {".mp3", ".flac", ".m4a", ".mp4", ".ogg", ".opus", ".wav", ".aiff"}
EXTRA_LITERATURE = ("intro", "eras")
# Legacy concepts that name a style, not a term (trane-a93). They keep their texts, aliases and clips as style tags.
# The concepts of the excerpts do not tag a record with them: a style stands on a record only where a quote names the
# record so (`trane.v2.tags`).
LEGACY_STYLES = {"modal": "style:modal-jazz", "stride": "style:stride"}


class Offline(Exception):
    pass


SLUG_MAX = 60  # a tag slug is a file name in the bundle


def slug(s: str) -> str:
    """A tag slug from a name. A long name is cut at a word and keeps a short hash, so two long names stay apart."""
    out = content.slug(mb.norm(s)) or "x"
    if len(out) > SLUG_MAX:
        out = out[:SLUG_MAX - 7].rsplit("-", 1)[0] + "-" + hashlib.sha1(s.encode()).hexdigest()[:6]
    return out


# --- the shelf -------------------------------------------------------------------------------------------------

ORIGINALS = "originals.yaml"


def original_files(folder: str) -> list | None:
    """The files of the original album in this folder, in its order; None when the whole folder is the album."""
    entry = (content.load_yaml(ORIGINALS, {}) or {}).get(folder)
    return [t["file"] if isinstance(t, dict) else t for t in entry["tracks"]] if entry else None


def original_titles(folder: str) -> dict:
    """{file: title} for the files whose tags carry more than the title of the track."""
    entry = (content.load_yaml(ORIGINALS, {}) or {}).get(folder) or {}
    return {t["file"]: t["title"] for t in entry.get("tracks") or [] if isinstance(t, dict) and t.get("title")}


def shelf_tracks(folder: Path) -> list:
    """The audio files of a record folder: `{file, title, duration, disc, number}`. In path order; but a folder that
    `content/originals.yaml` names gives only the tracks of the original album, in the order of that album (a box or a
    reissue stands on the shelf in its place, trane-a100). A track that the folder lacks comes from another one
    (`../<folder>/<file>`)."""
    out = []
    keep, titles = original_files(folder.name), original_titles(folder.name)
    others = [folder / f for f in keep or [] if f.startswith("../") and (folder / f).is_file()]
    for p in sorted(folder.rglob("*")) + others:
        if not p.is_file() or p.suffix.lower() not in AUDIO_EXT:
            continue
        title, disc, number, duration = p.stem, 1, None, None
        try:
            f = mutagen.File(p, easy=True)
            if f is not None:
                duration = round(f.info.length, 3)
                tags = f.tags or {}
                title = (tags.get("title") or [title])[0]
                disc = _int((tags.get("discnumber") or ["1"])[0]) or 1
                number = _int((tags.get("tracknumber") or [""])[0])
        except Exception:
            pass
        file = str(p.relative_to(folder))
        out.append({"file": file, "title": titles.get(file, title), "duration": duration, "disc": disc, "number": number})
    if keep is None:
        return out
    by_file = {x["file"]: x for x in out}
    lost = [f for f in keep if f not in by_file]
    if lost:
        raise ValueError(f"content/originals.yaml names files that are not in {folder.name}: {', '.join(lost)}")
    return [by_file[f] for f in keep]


def _int(s: str):
    m = re.match(r"\s*(\d+)", str(s))
    return int(m.group(1)) if m else None


# --- personnel lines -------------------------------------------------------------------------------------------

def parse_personnel(line: str) -> tuple[str, str]:
    """`Name — role (note)` → (name, role). The name drops a quoted nickname's quotes: `Julian Cannonball Adderley`."""
    name, _, role = line.partition(" — ")
    if not role:
        name, _, role = line.partition(" - ")
    name = re.sub(r"[\"“”]", "", name).strip()
    return name, role.strip()


def same_person(legacy: str, credited: str) -> bool:
    """A legacy name and a MusicBrainz credit name name one person: equal, or one's words hold the other's, same surname."""
    a, b = mb.norm(legacy).split(), mb.norm(credited).split()
    if not a or not b:
        return False
    if a == b:
        return True
    return a[-1] == b[-1] and (set(a) <= set(b) or set(b) <= set(a))


# --- the import ------------------------------------------------------------------------------------------------

class Import:
    def __init__(self, conn, offline: bool = False, log=print):
        self.conn = conn
        self.offline = offline
        self.log = log
        self.report = {"unresolved": [], "merged": [], "missing_quotes": [], "unknown_concepts": [], "style_concepts": []}
        self.person_by_mbid: dict = {}
        self.first_label: dict = {}

    # ---- helpers

    def mb(self, fn, *args):
        """Call MusicBrainz. None when the cache misses offline, or when MusicBrainz stays down: the record stays
        unresolved and a later run fills it."""
        if not self.offline:
            try:
                return fn(*args)
            except mb.Unavailable as e:
                self.report["unresolved"].append(f"MusicBrainz not reached: {e}")
                return None
        if self.offline:
            old = mb._fetch
            def refuse(url, *_):
                raise Offline(url)
            mb._fetch = refuse
            try:
                return fn(*args)
            except Offline:
                return None
            finally:
                mb._fetch = old

    def tag(self, tid: str, type_: str, name: str, **fields) -> str:
        store.upsert(self.conn, "tags", {"id": tid, "type": type_, "name": name, **fields})
        return tid

    def tagging(self, tag: str, record: str, origin: str, ref: str, track: str | None = None, t: float | None = None, end: float | None = None):
        store.add_tagging(self.conn, tag, record, origin, ref, track, t, end)

    def person_tag(self, name: str, mbid: str | None, kind: str = "") -> str:
        """The tag of a person. One tag per MusicBrainz artist. A name with no id joins the one tag of the same name."""
        if mbid and mbid in self.person_by_mbid:
            return self.person_by_mbid[mbid]
        base = f"person:{slug(name)}"
        row = self.conn.execute("SELECT id, mbid FROM tags WHERE id = ?", (base,)).fetchone()
        if mbid:
            tid = base
            if row and row["mbid"] and row["mbid"] != mbid:
                tid = f"{base}-{mbid[:4]}"
            elif row and not row["mbid"]:
                self.report["merged"].append(f"{name}: a name-only tag took MusicBrainz artist {mbid}")
            self.tag(tid, "person", name, mbid=mbid)
            self.person_by_mbid[mbid] = tid
            return tid
        if row:
            return row["id"]
        return self.tag(base, "person", name)

    # ---- sources and quotes

    def sources(self) -> None:
        for s in content.load_sources().values():
            txt = legacy_sources.SOURCES / f"{s['id']}.txt"
            text = txt.read_text() if txt.exists() else None
            usable = text is not None and not legacy_sources.thin(text)
            row = {
                "id": s["id"], "kind": s.get("kind", ""), "title": s.get("title", ""), "author": s["author"], "venue": s["in"],
                "year": s["year"], "publisher": s["publisher"], "url": s["url"], "isbn": str(s["isbn"] or ""), "doi": s["doi"],
                "note": s["note"], "stance": s["stance"], "stance_from": s["stance_from"],
                "text_file": f"data/sources/{txt.name}" if usable else None,
                "text_sha256": hashlib.sha256(text.encode()).hexdigest() if usable else None,
            }
            store.upsert(self.conn, "sources", row)

    def quote(self, qid: str, e: dict, record: str | None, track: str | None) -> None:
        text = legacy_sources.text_of(e["source"])
        found = int(text is not None and not legacy_sources.thin(text) and legacy_sources.find(e["quote"], text) is not None)
        if not found:
            self.report["missing_quotes"].append(qid)
        t = e.get("t") if track else None
        store.upsert(self.conn, "quotes", {
            "id": qid, "source": e["source"], "quote": e["quote"].strip(), "page": str(e.get("page") or ""), "url": e.get("url") or "",
            "why": (e.get("why") or "").strip(), "record": record, "track": track, "t": t, "found": found,
        })

    # ---- records

    def record(self, r: dict, album: dict, came_from: str = "legacy") -> None:
        """One record and its tracks, credits, works, label and places. `album` holds `dir` (the folder under the
        music root) and `recorded`. An ingested record (`trane.v2.ingest`) comes here too, with its own `came_from`."""
        rid = r["id"]
        folder = content.MUSIC_ROOT / album["dir"] if album.get("dir") else None
        shelf = shelf_tracks(folder) if folder and folder.is_dir() else []
        if not shelf:
            self.report["unresolved"].append(f"{rid}: no audio on the shelf at {album.get('dir')}")
        rg_id, rel, note = self.resolve_release(r, album, shelf)
        label, first = "", None
        if rel:
            first = self.mb(mb.first_label, rg_id) if rg_id else None
            infos = rel.get("label-info") or []
            label = first[0]["name"] if first else next((i["label"]["name"] for i in infos if i.get("label")), "")
        self.first_label[rid] = first
        self.conn.execute(
            """INSERT INTO records (id, title, artist, year, recorded, recorded_on, label, folder, mb_release_group, mb_release,
               mb_note, came_from) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (rid, r["title"], r["artist"], r["year"], album.get("recorded") or "", content.first_session(album.get("recorded")),
             label, album.get("dir"), rg_id, rel["id"] if rel else None, note, came_from),
        )
        mb_tracks = mb.tracks_of(rel) if rel else []
        legacy_by_file = {t["file"]: t for t in album.get("tracks", [])}
        used_slugs: set = set()
        per_disc: dict = {}
        by_recording = {}
        for s in shelf:
            lt = legacy_by_file.get(s["file"])
            title = lt["title"] if lt else s["title"]
            sl = (lt.get("id") if lt else None) or content.slug(title) or "track"
            base, n = sl, 2
            while sl in used_slugs:
                sl, n = f"{base}-{n}", n + 1
            used_slugs.add(sl)
            per_disc[s["disc"]] = per_disc.get(s["disc"], 0) + 1
            recording = self.shelf_track(rid, s, title, sl, per_disc[s["disc"]], rel, mb_tracks)
            if recording:
                by_recording[recording] = f"{rid}/{sl}"
        self.people(r, album, rel, by_recording)
        self.places_and_labels(rid, album, rel)
        lid = r.get("album") or rid
        for e in content.load_yaml(f"literature/{lid}.yaml", []) or []:
            track = f"{rid}/{e['track']}" if e.get("track") else None
            if track and not self.conn.execute("SELECT 1 FROM tracks WHERE id = ?", (track,)).fetchone():
                self.report["unresolved"].append(f"quote {rid}:{e['id']}: track {e['track']} is not on the shelf")
                track = None
            qid = f"{rid}:{e['id']}"
            self.quote(qid, e, rid, track)
            for c in e.get("concepts") or []:
                if c in LEGACY_STYLES:
                    self.report["style_concepts"].append(f"{qid}: {c} (left to the style rule of trane.v2.tags)")
                    continue
                tagid = f"term:{c}"
                if not self.conn.execute("SELECT 1 FROM tags WHERE id = ?", (tagid,)).fetchone():
                    self.report["unknown_concepts"].append(f"{qid}: {c}")
                    continue
                t = e.get("t") if track else None
                self.tagging(tagid, rid, "quote", f"quote:{qid}", track, t)

    def shelf_track(self, rid: str, s: dict, title: str, sl: str, position: int, rel: dict | None, mb_tracks: list) -> str | None:
        """One track of a record with the works it plays. Returns its MusicBrainz recording."""
        m = self.match_track(s, title, mb_tracks)
        tid = f"{rid}/{sl}"
        self.conn.execute(
            "INSERT INTO tracks (id, record, slug, disc, position, title, duration, file, mb_recording) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tid, rid, sl, s["disc"], position, title, s["duration"], s["file"], m["recording"]["id"] if m else None),
        )
        if m:
            for w in m["recording"].get("relations", []):
                if w.get("target-type") == "work" and w.get("type") == "performance" and w.get("work", {}).get("id"):
                    self.conn.execute("INSERT OR IGNORE INTO track_works (track, mb_work, title) VALUES (?, ?, ?)",
                                      (tid, w["work"]["id"], w["work"].get("title", "")))
                    self.tune(w["work"], tid, rid, f"mb:recording/{m['recording']['id']}")
                    self.work_credits(w["work"]["id"], mb.writers(w["work"]), f"mb:work/{w['work']['id']}")
        elif rel:
            self.report["unresolved"].append(f"{tid}: no track of release {rel['id']} matches \"{title}\"")
        return m["recording"]["id"] if m else None

    def resolve_release(self, r: dict, album: dict, shelf: list):
        rg_id = r.get("mbid")
        if not rg_id:
            for title in dict.fromkeys([r["title"], album.get("title") or r["title"]]):
                hit = self.mb(mb.search_release_group, title, r["artist"], r["year"])
                if hit:
                    rg_id = hit["id"]
                    break
        if not rg_id:
            self.report["unresolved"].append(f"{r['id']}: no single MusicBrainz release group for \"{r['title']}\" by {r['artist']}")
            return None, None, "no release group"
        found = self.mb(mb.match_release, rg_id, [{"title": s["title"], "duration": s["duration"]} for s in shelf])
        if not found:
            self.report["unresolved"].append(f"{r['id']}: release group {rg_id} not reachable")
            return rg_id, None, "release group only: MusicBrainz not reached"
        rel, why = found
        if rel is None:
            self.report["unresolved"].append(f"{r['id']}: release group {rg_id}: {why}")
            return rg_id, None, why
        return rg_id, rel, why

    @staticmethod
    def match_track(s: dict, title: str, mb_tracks: list):
        return mb.find_track(title, s["duration"], mb_tracks) or mb.find_track(s["title"], s["duration"], mb_tracks)

    def tune(self, work: dict, track: str, record: str, ref: str) -> None:
        wid = work["id"]
        row = self.conn.execute("SELECT id FROM tags WHERE type = 'tune' AND mbid = ?", (wid,)).fetchone()
        if row:
            tid = row["id"]
        else:
            tid = f"tune:{slug(work.get('title', ''))}"
            if self.conn.execute("SELECT 1 FROM tags WHERE id = ?", (tid,)).fetchone():
                tid = f"{tid}-{wid[:4]}"
            self.tag(tid, "tune", work.get("title", ""), mbid=wid)
        self.tagging(tid, record, "discography", ref, track)

    def work_credits(self, work: str, writers: list, fact: str) -> None:
        """Who wrote one work. The first fact stays: MusicBrainz before a hand-made link."""
        for p in writers:
            tag = self.person_tag(p["name"], p["id"])
            self.conn.execute("INSERT OR IGNORE INTO work_credits (mb_work, tag, role, fact) VALUES (?, ?, ?, ?)",
                              (work, tag, p["role"], fact))

    def manual_works(self, records: set) -> None:
        """The hand-made work links of the chosen records. An entry for a track that MusicBrainz links to a work is
        not used: a hand-made link never replaces one from MusicBrainz."""
        entries, problems = works_manual.load()
        self.report["unresolved"] += problems
        for track, e in sorted(entries.items()):
            rid = track.split("/")[0]
            if rid not in records:
                continue
            if not self.conn.execute("SELECT 1 FROM tracks WHERE id = ?", (track,)).fetchone():
                self.report["unresolved"].append(f"{works_manual.FILE}: no track {track}")
                continue
            if self.conn.execute("SELECT 1 FROM track_works WHERE track = ?", (track,)).fetchone():
                self.report["unresolved"].append(f"{works_manual.FILE}: {track} has a MusicBrainz work; the hand-made link is not used")
                continue
            ref = works_manual.fact(track)
            for w in e["works"]:
                self.conn.execute("INSERT OR IGNORE INTO track_works (track, mb_work, title) VALUES (?, ?, ?)", (track, w["work"], w["title"]))
                self.tune({"id": w["work"], "title": w["title"]}, track, rid, ref)
                self.work_credits(w["work"], [{"id": p["mbid"], "name": p["name"], "role": p["role"]} for p in w.get("writers") or []], ref)

    def people(self, r: dict, album: dict, rel: dict | None, track_ids_by_recording: dict) -> None:
        rid = r["id"]
        credited = mb.performers(rel) if rel else {}
        for aid, row in credited.items():
            tag = self.person_tag(row["name"], aid)
            for role in sorted(row["roles"]):
                if row["recordings"]:
                    for rec in sorted(row["recordings"]):
                        tid = track_ids_by_recording.get(rec)
                        if tid:
                            self.conn.execute("INSERT OR IGNORE INTO credits (record, track, tag, role, fact) VALUES (?, ?, ?, ?, ?)",
                                              (rid, tid, tag, role, f"mb:recording/{rec}"))
                else:
                    self.conn.execute("INSERT OR IGNORE INTO credits (record, track, tag, role, fact) VALUES (?, NULL, ?, ?, ?)",
                                      (rid, tag, role, f"mb:release/{rel['id']}"))
            self.tagging(tag, rid, "discography", f"mb:release/{rel['id']}")
        if rel:
            for c in rel.get("artist-credit", []):
                a = c.get("artist") or {}
                if a.get("id"):
                    tag = self.person_tag(a.get("name", ""), a["id"])
                    self.conn.execute("INSERT OR IGNORE INTO credits (record, track, tag, role, fact) VALUES (?, NULL, ?, 'leader', ?)",
                                      (rid, tag, f"mb:release/{rel['id']}"))
                    self.tagging(tag, rid, "discography", f"mb:release/{rel['id']}")
        lines = album.get("personnel") or r.get("personnel") or []
        where = "albums" if album.get("personnel") else "records"
        for n, line in enumerate(lines):
            name, role = parse_personnel(line)
            if not name:
                continue
            hit = [aid for aid, row in credited.items() if same_person(name, row["name"])]
            if len(hit) == 1:
                tag = self.person_by_mbid[hit[0]]
            else:
                tag = self.person_tag(name, None)
                if credited:
                    self.report["unresolved"].append(f"{rid}: personnel \"{name}\" has no single MusicBrainz credit")
            ref = f"legacy:{where}/{rid if where == 'records' else r['album']}/personnel/{n}"
            self.conn.execute("INSERT OR IGNORE INTO credits (record, track, tag, role, fact) VALUES (?, NULL, ?, ?, ?)",
                              (rid, tag, role, ref))
            self.tagging(tag, rid, "discography", ref)

    def places_and_labels(self, rid: str, album: dict, rel: dict | None) -> None:
        """The label of the first release of the group (`mb.first_label`), not of the reissue on the shelf: a matched
        release of "Brilliant Corners" is an Original Jazz Classics CD, its first release a Riverside LP. With no first
        release in reach, the labels of the matched release."""
        if not rel:
            return
        first = self.first_label.get(rid)
        rg = self.conn.execute("SELECT mb_release_group FROM records WHERE id = ?", (rid,)).fetchone()[0]
        if first and rg:
            # The fact is the group: its first release is no release of the store.
            labels, ref = [first[0]], f"mb:release-group/{rg}"
        else:
            labels, ref = [i.get("label") or {} for i in rel.get("label-info") or []], f"mb:release/{rel['id']}"
        seen = set()
        for lab in labels:
            if lab.get("id") and lab["id"] not in seen:
                seen.add(lab["id"])
                row = self.conn.execute("SELECT id FROM tags WHERE type = 'label' AND mbid = ?", (lab["id"],)).fetchone()
                tid = row["id"] if row else self.tag(f"label:{slug(lab.get('name', ''))}", "label", lab.get("name", ""), mbid=lab["id"])
                self.tagging(tid, rid, "discography", ref)
        for t in mb.tracks_of(rel):
            for p in t["recording"].get("relations", []):
                place = p.get("place") or {}
                if p.get("target-type") != "place" or not place.get("id"):
                    continue
                row = self.conn.execute("SELECT id FROM tags WHERE type = 'place' AND mbid = ?", (place["id"],)).fetchone()
                tid = row["id"] if row else self.tag(f"place:{slug(place.get('name', ''))}", "place", place.get("name", ""), mbid=place["id"])
                self.tagging(tid, rid, "discography", f"mb:release/{rel['id']}")

    # ---- tags with no record

    def terms(self) -> None:
        for c in content.load_yaml("concepts.yaml", []) or []:
            clip = c.get("clip")
            if clip:
                clip = {"record": self.album_record.get(clip["album"], clip["album"]),
                        "track": f"{self.album_record.get(clip['album'], clip['album'])}/{clip['track']}",
                        "start": clip.get("start"), "end": clip.get("end"), "label": clip.get("label", "")}
            extra = {k: c[k] for k in ("tier", "listen", "later") if c.get(k)}
            tid = LEGACY_STYLES.get(c["id"], f"term:{c['id']}")
            self.tag(tid, tid.split(":")[0], c.get("name", c["id"]), short=(c.get("short") or "").strip(),
                     body=(c.get("body") or "").strip(), aliases=store.dumps(c.get("aliases") or []),
                     clip=store.dumps(clip) if clip else None, extra=store.dumps(extra))

    def eras(self, records: list) -> None:
        era_quotes: dict = {}
        for e in content.load_yaml("literature/eras.yaml", []) or []:
            qid = f"eras:{e['id']}"
            self.quote(qid, e, None, None)
            if e.get("era"):
                era_quotes.setdefault(e["era"], []).append(f"quote:{qid}")
        for e in content.load_eras():
            tid = self.tag(f"era:{e['id']}", "era", e["title"], short=(e.get("short") or "").strip(), body=(e.get("body") or "").strip(),
                           span_from=e.get("from"), span_to=e.get("to"), sources=store.dumps(era_quotes.get(e["id"], [])),
                           extra=store.dumps({k: e[k] for k in ("places", "people", "sources") if e.get(k)}))
            # No tagging by the recording year (trane-a93): an era stands on a record only where a stored quote names
            # the record so (`trane.v2.tags`).
        for e in content.load_yaml("literature/intro.yaml", []) or []:
            self.quote(f"intro:{e['id']}", e, None, None)

    # ---- the whole import

    def run(self, only: list | None = None) -> dict:
        records = content.load_records()
        albums = {a: content.load_yaml(f"albums/{a}.yaml", {}) for a in {r["album"] for r in records if r.get("album")}}
        self.album_record = {r["album"]: r["id"] for r in records if r.get("album")}
        chosen = [r for r in records if not only or r["id"] in only]
        paid = self.paid(chosen)
        self.clear(chosen, whole=not only)
        self.sources()
        self.terms()
        for row in self.conn.execute("SELECT id, mbid FROM tags WHERE type = 'person' AND mbid IS NOT NULL"):
            self.person_by_mbid[row["mbid"]] = row["id"]
        for r in chosen:
            self.log(f"{r['id']} …")
            self.record(r, albums.get(r.get("album")) or {})
        self.put_back(paid)
        self.manual_works({r["id"] for r in chosen})
        self.eras(chosen)
        return self.report

    def paid(self, records: list) -> dict:
        """What the pipeline made for a legacy record (trane-a100): its texts and the links of its harvest. `clear` would
        drop them with the record."""
        ids = [r["id"] for r in records]
        marks = ", ".join("?" for _ in ids)
        return {t: [dict(r) for r in self.conn.execute(f"SELECT * FROM {t} WHERE record IN ({marks}) AND record IN "
                                                       "(SELECT id FROM records WHERE came_from = 'legacy')", ids)]
                for t in ("texts", "record_sources")}

    def put_back(self, paid: dict) -> None:
        records = {r[0] for r in self.conn.execute("SELECT id FROM records")}
        tracks = {r[0] for r in self.conn.execute("SELECT id FROM tracks")}
        for table, rows in paid.items():
            for r in rows:
                if r["record"] not in records or (r.get("track") and r["track"] not in tracks):
                    self.report["unresolved"].append(f"{table}: a row of {r['record']} has lost its record or track")
                    continue
                self.conn.execute(f"INSERT OR IGNORE INTO {table} ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", list(r.values()))

    def clear(self, records: list, whole: bool) -> None:
        """Drop the rows that came from legacy, so the import runs again without harm."""
        ids = [r["id"] for r in records]
        marks = ", ".join("?" for _ in ids)
        self.conn.execute(f"DELETE FROM records WHERE came_from = 'legacy' AND id IN ({marks})", ids)
        if whole:
            self.conn.execute("DELETE FROM quotes WHERE record IS NULL AND (id LIKE 'eras:%' OR id LIKE 'intro:%')")
            # The import writes the work credits of the legacy records again. An ingested record keeps the credits of
            # its works (the legacy records are gone at this point, with their track_works).
            self.conn.execute("DELETE FROM work_credits WHERE mb_work NOT IN (SELECT mb_work FROM track_works)")
            self.conn.execute("DELETE FROM tags WHERE id NOT IN (SELECT tag FROM taggings) AND id NOT IN (SELECT tag FROM credits) "
                              "AND id NOT IN (SELECT tag FROM work_credits) AND type IN ('person', 'label', 'place', 'tune')")
            # A concept that became a style (LEGACY_STYLES) leaves its old term tag behind in an older store.
            old = [f"term:{c}" for c in LEGACY_STYLES]
            marks = ", ".join("?" for _ in old)
            self.conn.execute(f"DELETE FROM taggings WHERE tag IN ({marks})", old)
            self.conn.execute(f"DELETE FROM tags WHERE id IN ({marks}) AND id NOT IN (SELECT tag FROM texts WHERE tag IS NOT NULL)", old)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Import the legacy records into the v2 store (read only on content/).")
    ap.add_argument("--offline", action="store_true", help="MusicBrainz cache only")
    ap.add_argument("--only", nargs="*", help="record ids")
    ap.add_argument("--db", type=Path, default=None)
    args = ap.parse_args(argv)
    with store.writer(args.db) as conn:
        report = Import(conn, offline=args.offline, log=lambda m: print(m, file=sys.stderr)).run(args.only)
        n = {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
             for t in ("records", "tracks", "track_works", "work_credits", "credits", "sources", "quotes", "tags", "taggings")}
    print(" ".join(f"{k}={v}" for k, v in n.items()))
    for k, items in report.items():
        print(f"{k}: {len(items)}")
        for i in items:
            print(f"  {i}")
    snap = store.backup(args.db)
    print(f"snapshot {snap}")


if __name__ == "__main__":
    main()
