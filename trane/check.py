"""Validate the content against itself and the music library.

Run via `uv run python -m trane.check`. Prints one line per problem and exits 1 if there is any.
"""

import json
import re
import sys
from collections import Counter

import mutagen

from trane import content, sources as lit

ANALYSIS = content.ROOT / "data" / "analysis"
STATUSES = ("draft", "checked")
TIERS = ("concept", "term")
SOURCES = ("analysis", "dataset", "literature")
ANCHOR_BY = ("dataset", "chart", "downbeat", "repeat")
QUOTE_WORDS = 80
LANDING_WORDS = 120
# The About tab's annotation steps (trane-a84): each one short, under its picture.
ABOUT_STEP_WORDS = 80
ABOUT_STEP_SENTENCES = 5
ABOUT_LEAD_WORDS = 60
# The copy rules (docs/annotation-guide.md, "The stop texts"; trane-a78).
INTRO_WORDS = 130
SHORT_FIELDS = ("reception", "importance")
SHORT_SENTENCES = 4
RETURN_WORDS = 30
MARKERS_NOTE = "About the markers"
# A time link in a text: [label](#/album/<album>/<track>?t=<seconds>). See docs/architecture.md.
TIME_LINK = re.compile(r"\]\(#/album/([\w-]+)/([\w-]+)\?t=([\d.]+)\)")
# A page link in a text: [label](#/stops/<id>), #/threads/<id>, #/album/<id> or #/concept/<id> (trane-a74).
PAGE_LINK = re.compile(r"\]\(#/(stops|threads|album|concept)/([\w-]+)\)")


def _dupes(ids):
    return sorted(k for k, n in Counter(ids).items() if n > 1)


def _duration(album: dict, track: dict):
    p = ANALYSIS / album["id"] / f"{track['id']}.json"
    if p.exists():
        return json.loads(p.read_text()).get("duration")
    try:
        f = mutagen.File(content.MUSIC_ROOT / album["dir"] / track["file"])
        return f.info.length if f else None
    except Exception:
        return None


def _items(track: dict) -> list:
    return track["notes"] + track["sections"] + track["form"]


def _times(track: dict):
    for n in track["notes"]:
        yield f"note {n['id']} t", n.get("t")
        for r in _motif_ranges(n):
            yield f"note {n['id']} motif range", r[-1]
    for s in track["sections"]:
        yield f"section {s['id']} start", s.get("start")
        yield f"section {s['id']} end", s.get("end")
    for s in track["form"]:
        yield f"form span {s['id']} start", s.get("start")
        yield f"form span {s['id']} anchor", s.get("anchor")
        for x in s.get("barTimes") or []:
            yield f"form span {s['id']} bar time", x


def _motif_ranges(note: dict) -> list:
    m = note.get("motif")
    return [r for r in (m.get("ranges") or []) if isinstance(r, list) and len(r) == 2] if isinstance(m, dict) else []


def check_motif(where: str, note: dict, out: list) -> None:
    """A motif is {label, ranges}: one [start, end] pair per statement or return, in time order."""
    m = note["motif"]
    w = f"{where}: note {note['id']} motif"
    if not isinstance(m, dict) or set(m) - {"label", "ranges"}:
        out.append(f"{w}: must be a map with label and ranges only")
        return
    if not isinstance(m.get("label"), str) or not m["label"].strip():
        out.append(f"{w}: needs a label")
    rs = m.get("ranges")
    if not isinstance(rs, list) or len(rs) < 2:
        out.append(f"{w}: needs at least two ranges (the motif and one return)")
        return
    if len(_motif_ranges(note)) != len(rs) or not all(isinstance(x, (int, float)) for r in rs for x in r):
        out.append(f"{w}: each range is [start, end] in seconds")
        return
    for a, b in rs:
        if not 0 <= a < b:
            out.append(f"{w}: range [{a}, {b}] does not run forward")
    if any(q[0] < p[1] for p, q in zip(rs, rs[1:])):
        out.append(f"{w}: ranges must be in time order and must not overlap")


def check_form(where: str, spans: list, out: list) -> None:
    """Span kinds, order, and the fields each kind needs."""
    for i, s in enumerate(spans):
        w = f"{where}: form span {s['id']}"
        if s["kind"] not in content.SPAN_KINDS:
            out.append(f"{w}: kind {s['kind']!r} is not one of {', '.join(content.SPAN_KINDS)}")
            continue
        if i and s["start"] <= spans[i - 1]["start"]:
            out.append(f"{w}: start {s['start']} is not after the span before it ({spans[i - 1]['start']})")
        if s["kind"] not in content.GRID_KINDS:
            for k in ("anchor", "bars", "chords", "rows", "barTimes", "firstBar"):
                if k in s:
                    out.append(f"{w}: a {s['kind']} span has no grid, so no {k}")
            continue
        if "anchorBy" in s and s["anchorBy"] not in ANCHOR_BY:
            out.append(f"{w}: anchorBy {s['anchorBy']!r} is not one of {', '.join(ANCHOR_BY)}")
        end = s["end"] if s["end"] is not None else float("inf")
        if not s["start"] <= s["anchor"] < end:
            out.append(f"{w}: anchor {s['anchor']} is outside the span ({s['start']}–{s['end']})")
        if s["kind"] == "chorus" and not s.get("bars"):
            out.append(f"{w}: a chorus span needs bars")
            continue
        if "firstBar" in s and not (isinstance(s["firstBar"], int) and 1 <= s["firstBar"] <= (s.get("bars") or 4)):
            out.append(f"{w}: firstBar {s['firstBar']!r} is not a bar of the chorus (1–{s.get('bars') or 4})")
        if s.get("rows") and sum(s["rows"]) != s.get("bars"):
            out.append(f"{w}: rows {s['rows']} add up to {sum(s['rows'])}, not {s.get('bars')} bars")
        if s.get("chords") and len(s["chords"]) != s.get("bars"):
            out.append(f"{w}: {len(s['chords'])} chords for {s.get('bars')} bars")
        bt = s.get("barTimes") or []
        if any(b <= a for a, b in zip(bt, bt[1:])):
            out.append(f"{w}: barTimes must rise")
        if bt and not (s["start"] <= bt[0] and bt[-1] < end):
            out.append(f"{w}: barTimes leave the span ({s['start']}–{s['end']})")


def check_albums(albums, concept_ids, out):
    durations = {}
    for a in albums.values():
        where = f"album {a['id']}"
        if a["status"] not in STATUSES:
            out.append(f"{where}: status {a['status']!r} is not one of {', '.join(STATUSES)}")
        if not (content.MUSIC_ROOT / a["dir"]).is_dir():
            out.append(f"{where}: folder {a['dir']!r} is not in the music library")
        for d in _dupes(t["id"] for t in a["tracks"]):
            out.append(f"{where}: duplicate track id {d!r}")
        for t in a["tracks"]:
            where = f"{a['id']}/{t['id']}"
            if not (content.MUSIC_ROOT / a["dir"] / t["file"]).is_file():
                out.append(f"{where}: audio file {t['file']!r} is missing")
            if not (ANALYSIS / a["id"] / f"{t['id']}.json").exists():
                out.append(f"{where}: no analysis file (run `uv run python -m trane.analyze {t['id']}`)")
            for d in _dupes(i["id"] for i in _items(t)):
                out.append(f"{where}: duplicate item id {d!r} (notes, sections and form spans share one override key space)")
            check_form(where, t["form"], out)
            for n in t["notes"]:
                if "motif" in n:
                    check_motif(where, n, out)
                for c in n.get("concepts", []):
                    if c not in concept_ids:
                        out.append(f"{where}: note {n['id']} names unknown concept {c!r}")
            for i in _items(t):
                if "source" in i and i["source"] not in SOURCES:
                    out.append(f"{where}: item {i['id']} source {i['source']!r} is not one of {', '.join(SOURCES)}")
                if "checked" in i and not isinstance(i["checked"], bool):
                    out.append(f"{where}: item {i['id']} checked must be true or false")
            dur = durations[(a["id"], t["id"])] = _duration(a, t)
            for label, value in _times(t):
                if value is None:
                    continue
                if value < 0 or (dur is not None and value > dur):
                    out.append(f"{where}: {label} {value} is outside the track (0–{dur:.1f} s)")
    return durations


def _check_clip(where, label, clip, albums, durations, out):
    a = albums.get(clip.get("album"))
    if a is None:
        out.append(f"{where}: {label} names missing album {clip.get('album')!r}")
        return
    if not any(t["id"] == clip.get("track") for t in a["tracks"]):
        out.append(f"{where}: {label} names missing track {a['id']}/{clip.get('track')}")
        return
    dur = durations.get((a["id"], clip["track"]))
    start, end = clip.get("start", 0), clip.get("end")
    if end is not None and start >= end:
        out.append(f"{where}: {label} starts at {start} but ends at {end}")
    if dur is not None and end is not None and end > dur:
        out.append(f"{where}: {label} end {end} is past the track end ({dur:.1f} s)")


def check_pairings(pairings, albums, concept_ids, durations, out):
    for d in _dupes(p["id"] for p in pairings):
        out.append(f"pairings: duplicate id {d!r}")
    for p in pairings:
        where = f"pairing {p['id']}"
        if p.get("concept") and p["concept"] not in concept_ids:
            out.append(f"{where}: unknown concept {p['concept']!r}")
        for side in ("a", "b"):
            clip = p.get(side)
            if not clip:
                out.append(f"{where}: clip {side} is missing")
                continue
            _check_clip(where, f"clip {side}", clip, albums, durations, out)


def check_concepts(concepts, albums, durations, out):
    for d in _dupes(c["id"] for c in concepts):
        out.append(f"concepts: duplicate id {d!r}")
    owner = {}
    for c in concepts:
        where = f"concept {c['id']}"
        tier = c.get("tier", "concept")
        if tier not in TIERS:
            out.append(f"{where}: tier {tier!r} is not one of {', '.join(TIERS)}")
        if tier == "term" and not c.get("short"):
            out.append(f"{where}: a term needs a short definition")
        for alias in c.get("aliases") or []:
            k = str(alias).strip().lower()
            if k in owner and owner[k] != c["id"]:
                out.append(f"{where}: alias {alias!r} is also an alias of {owner[k]}")
            elif k in owner:
                out.append(f"{where}: alias {alias!r} is listed twice")
            owner.setdefault(k, c["id"])
        if c.get("clip") is not None:
            _check_clip(where, "clip", c["clip"], albums, durations, out)


def check_threads(threads, albums, concept_ids, durations, out):
    """A thread follows a known concept through at least two clips in recording order. A note backs every clip."""
    for d in _dupes(th.get("id") for th in threads):
        out.append(f"threads: duplicate id {d!r}")
    for th in threads:
        where = f"thread {th.get('id')}"
        if not th.get("title"):
            out.append(f"{where}: no title")
        if th["concept"] not in concept_ids:
            out.append(f"{where}: unknown concept {th['concept']!r}")
        if len(th["clips"]) < 2:
            out.append(f"{where}: a thread needs at least two clips")
        year = None
        for i, c in enumerate(th["clips"], 1):
            label = f"clip {i}"
            if not str(c["line"]).strip():
                out.append(f"{where}: {label} has no line")
            if c.get("end") is None:
                out.append(f"{where}: {label} needs an end")
            n = len(out)
            _check_clip(where, label, c, albums, durations, out)
            if len(out) > n:
                continue
            a = albums[c["album"]]
            if year is not None and (a.get("year") or 0) < year:
                out.append(f"{where}: {label} ({a['id']}, {a.get('year')}) comes before the clip above it in time")
            year = a.get("year") or 0
            track = next(t for t in a["tracks"] if t["id"] == c["track"])
            start, end = c.get("start", 0), c.get("end")
            backed = [x.get("t") for x in track["notes"]]
            backed += [e["t"] for e in content.load_literature(a["id"]) if e["track"] == track["id"] and e["t"] is not None]
            if not any(b is not None and start - 0.05 <= b < (end if end is not None else float("inf")) for b in backed):
                out.append(f"{where}: {label} {a['id']}/{track['id']} {start}–{end} holds no note or timed excerpt")


def check_time_links(where, text, albums, out):
    """A time link must land on an existing note or timed excerpt of its track."""
    for album_id, track_id, t in TIME_LINK.findall(text or ""):
        a = albums.get(album_id)
        track = next((x for x in a["tracks"] if x["id"] == track_id), None) if a else None
        if track is None:
            out.append(f"{where}: time link to unknown track {album_id}/{track_id}")
            continue
        backed = [n.get("t") for n in track["notes"]]
        backed += [e["t"] for e in content.load_literature(album_id) if e["track"] == track_id and e["t"] is not None]
        if not any(b is not None and abs(b - float(t)) <= 0.05 for b in backed):
            out.append(f"{where}: time link {album_id}/{track_id}?t={t} matches no note or timed excerpt")


def check_page_links(where, text, pages, out):
    """A page link must name a page that exists: a stop is a classic, a thread, an album or a concept by its id."""
    for kind, pid in PAGE_LINK.findall(text or ""):
        if pid not in pages.get(kind, ()):
            out.append(f"{where}: link to unknown page #/{kind}/{pid}")


def check_records(records, eras, albums, folders, out, pairings=(), srcs=None, pages=None):
    ids = {r["id"] for r in records}
    by_id = {r["id"]: r for r in records}
    for d in _dupes(r["id"] for r in records):
        out.append(f"records: duplicate id {d!r}")
    for d in _dupes(tuple(sorted(r["match"])) for r in records if r["match"]):
        out.append(f"records: two records share the match terms {list(d)}")
    cousins = Counter()
    for r in records:
        where = f"record {r['id']}"
        if r.get("role") not in content.ROLES:
            out.append(f"{where}: role {r.get('role')!r} is not one of {', '.join(content.ROLES)}")
        if not isinstance(r.get("year"), int):
            out.append(f"{where}: year must be a whole number (the recording year)")
        elif not any(e["from"] <= r["year"] <= (e["to"] or 9999) for e in eras):
            out.append(f"{where}: no era covers {r['year']}")
        if r.get("role") == "avant":
            classic = by_id.get(r["cousin_of"])
            if not r["cousin_of"]:
                out.append(f"{where}: an avant record needs cousin_of (or role: also)")
            elif classic is None or classic.get("role") != "classic":
                out.append(f"{where}: cousin_of {r['cousin_of']!r} is not a classic")
            else:
                cousins[r["cousin_of"]] += 1
        elif r["cousin_of"]:
            out.append(f"{where}: only an avant record has cousin_of")
        if r["stop_of"]:
            target = by_id.get(r["stop_of"])
            if r.get("role") != "also":
                out.append(f"{where}: only an also record has stop_of")
            elif target is None or target.get("role") != "classic":
                out.append(f"{where}: stop_of {r['stop_of']!r} is not a classic")
        if not r["match"]:
            out.append(f"{where}: match is empty")
        if r["album"]:
            a = albums.get(r["album"])
            if a is None:
                out.append(f"{where}: album {r['album']!r} has no YAML file")
            else:
                if not content.matches(r, a["dir"]):
                    out.append(f"{where}: match {r['match']} does not hit the album folder {a['dir']!r}")
                if r["featured"] and not any(t["id"] == r["featured"] for t in a["tracks"]):
                    out.append(f"{where}: featured track {r['featured']!r} is not in album {a['id']}")
        elif r["featured"]:
            out.append(f"{where}: featured needs an album")
        if r["pairing"]:
            p = next((x for x in pairings if x.get("id") == r["pairing"]), None)
            if r.get("role") != "classic":
                out.append(f"{where}: only a classic names the stop's pairing")
            elif p is None:
                out.append(f"{where}: pairing {r['pairing']!r} is not in pairings.yaml")
        for text in [r[k] for k in content.RECORD_TEXT]:
            check_time_links(where, text, albums, out)
            if pages is not None:
                check_page_links(where, text, pages, out)
        if srcs is not None:
            for name in content.resolve_cites(content.record_texts(r) + [r["essay"]], srcs)[1]:
                out.append(f"{where}: citation ({name}) matches no source in sources.yaml")
    for classic, n in cousins.items():
        if n > 1:
            out.append(f"record {classic}: {n} avant records name it as cousin_of; the timeline has room for one")
    for a in albums:
        if not any(r["album"] == a for r in records):
            out.append(f"album {a}: no record in records.yaml points to it, so the timeline cannot show it")
    for f in folders:
        hits = [r["id"] for r in records if content.matches(r, f)]
        if len(hits) > 1:
            out.append(f"records: folder {f!r} matches {', '.join(hits)}")


# --- The copy rules (docs/annotation-guide.md, "The stop texts"; trane-a78) ---------------------------------------
# Every rule is an error. The album Intro tab (trane-a79): the intro length, a citation in a blurb, the sentence count
# of `reception` and `importance`, the names. The stop block (trane-a80): the `returns` lines, the names. The stop's
# `question` is a headline: the name test skips it, and the first paragraph of "The two tracks" gives the full names.

LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# A full stop that ends no sentence: a title, or an initial ("J. J. Johnson").
ABBREV = re.compile(r"(?:\b(?:Mr|Mrs|Ms|Dr|St|Jr|Sr|No|vs|ca|c|a\.m|p\.m)|\b[A-Z])\.$")
SENTENCE_END = re.compile(r"[.!?][\"”’)]*\s+(?=[\"“‘(\[]?[A-Z0-9])")
NAME_PART = re.compile(r"^[A-Z][\w'’.-]*$")
NAME_SPLIT = re.compile(r"\s*(?:,|;|&|/|\band\b|\bwith\b)\s*")
# A source "author" with one of these words is a body, not a person: "KUVO Jazz", "Craft Recordings".
BODY_WORDS = {"The", "You", "Hot", "Jazz", "Music", "Records", "Recordings", "Society", "Arts", "Media", "Press", "Library",
              "Museum", "Foundation", "University", "Magazine", "Radio", "Bros.", "Archive", "Archives", "Project",
              "Institute", "Center", "Centre", "Piano", "Beat", "Times", "Review", "Staff", "Editors"}


# One author-date citation inside brackets, read more loosely than `content.cited`, which misses two authors
# joined by "and": "DeVeaux and Giddins 2009, p. 230".
CITE_LOOSE = re.compile(r"^([A-Z][\w'’.-]*)\b[^()]*?(?<![\w-])(?:\d{4}\b|n\.d\.)")


def cites(text: str) -> int:
    """How many author-date citations a text carries. A month before a year is a date: "(December 1955)"."""
    parts = [p.strip() for g in content.CITE_GROUP.findall(text or "") for p in g.split(";")]
    hits = [CITE_LOOSE.match(p) for p in parts]
    return sum(1 for m in hits if m and m.group(1) not in content.MONTHS and not m.group(1)[:1].isdigit())


def prose(text: str) -> str:
    """A text as the reader reads it: link labels without targets, no author-date citation, no emphasis marks."""
    text = LINK.sub(r"\1", text or "")
    text = content.CITE_GROUP.sub(lambda m: "" if cites(m.group(0)) else m.group(0), text)
    return re.sub(r"\s+", " ", text.replace("*", "")).strip()


def words(text: str) -> int:
    return len(re.findall(r"\w[\w'’-]*", prose(text)))


def sentences(text: str) -> int:
    text = re.sub(r"\s+([.,;:!?])", r"\1", prose(text))
    if not text:
        return 0
    n, last = 1, 0
    for m in SENTENCE_END.finditer(text):
        if not ABBREV.search(text[last:m.start() + 1]):
            n += 1
        last = m.end()
    return n


def people(names) -> dict:
    """Surname -> the full names that end with it. A name needs a given name and capitals throughout."""
    out = {}
    for raw in names:
        raw = re.sub(r"\s*\(.*?\)", "", raw or "")
        for name in NAME_SPLIT.split(raw):
            parts = re.sub(r",?\s+(?:Jr|Sr)\.?$", "", name.strip()).split()
            if len(parts) < 2 or not all(NAME_PART.match(x) for x in (parts[0], parts[-1])) or BODY_WORDS & set(parts):
                continue
            out.setdefault(parts[-1], set()).add(" ".join(parts))
    return out


# A capital word before a surname that is no given name: it opens a sentence or a clause ("For Jost", "In Davis's band").
NOT_GIVEN = {"A", "After", "Also", "An", "And", "As", "At", "Before", "Both", "But", "By", "Even", "For", "From", "Here", "Her",
             "His", "How", "If", "In", "Its", "Later", "Nor", "Not", "Now", "Of", "On", "Once", "Only", "Or", "Since", "So",
             "Still", "That", "The", "Their", "Then", "There", "These", "This", "Those", "To", "What", "When", "Where", "While",
             "Who", "Why", "With", "Yet"}
# A word before a month that makes it a date, not a person: "that May", "in May".
BEFORE_MONTH = {"that", "in", "by", "since", "until", "of", "from", "early", "late", "last", "next", "each", "every"}


def _given(before: str) -> bool:
    """Does the text before a surname end with a given name or an initial? "Charlie Parker", "J. C. Thomas", "St. Thomas"."""
    if not before.endswith(" ") or before.endswith("  ") or not before.split():
        return False
    word = before.split()[-1].lstrip("([“\"‘'")
    if not NAME_PART.match(word) or word in NOT_GIVEN or re.search(r"['’]s$", word):
        return False
    return not word.endswith(".") or len(word) <= 3  # "it. Jost" opens a sentence; "J." and "St." do not


def check_names(where: str, texts: list, names: dict, out: list, titles=()) -> None:
    """The first use of a surname on a page comes with a given name. The role is the writer's to check.

    A known full name passes ("Miles Davis"), and so does any given name or initial before the surname
    ("Richard Davis", "Charlie Parker"): the person is named in full. A track title of the page in curly quotes is
    not prose (“Blue in Green”). The test is a net, not a proof: it knows the surnames of the page's players and of the
    authors in sources.yaml, nobody else.
    """
    text = "\n".join(prose(t) for t in texts if t)
    for title in sorted((t for t in titles if t), key=len, reverse=True):
        text = re.sub("“" + re.escape(title) + "”", "…", text, flags=re.I)
    for surname, full in sorted(names.items()):
        # Not a person: a word of a title ("West End Blues", "Coltrane Plays the Blues") or a month ("26 May", "May 1956").
        for m in re.finditer(rf"(?<![\w-])(?<!\d ){re.escape(surname)}(?![\w-])(?! [A-Z\d])", text):
            before = text[:m.start()]
            if surname in content.MONTHS and before.split()[-1:] and before.split()[-1] in BEFORE_MONTH:
                continue
            if not any(text[:m.end()].endswith(f) for f in full) and not _given(before):
                out.append(f"{where}: {surname!r} comes before a full name ({', '.join(sorted(full))})")
            break


def _player(line: str) -> str:
    return re.split(r"\s+[—–-]\s+|:", line, maxsplit=1)[0]


def check_copy(albums, records, srcs, out):
    authors = people(s["author"] for s in srcs.values())
    by_album = {r["album"]: r for r in records if r["album"]}

    def names(*lists):
        found = {k: set(v) for k, v in authors.items()}
        for k, v in people(_player(p) for lst in lists for p in lst if isinstance(p, str)).items():
            found.setdefault(k, set()).update(v)
        return found

    for a in albums.values():
        where = f"album {a['id']}"
        intro, blurb = a.get("intro") or "", a.get("blurb") or ""
        if MARKERS_NOTE in intro:
            out.append(f"{where}: the intro carries the markers note; the app shows it (album-intro.ts)")
        if words(intro) > INTRO_WORDS:
            out.append(f"{where}: intro has {words(intro)} words; the limit is {INTRO_WORDS}")
        if cites(blurb):
            out.append(f"{where}: the blurb carries a citation; cite the claim in the record's history")
        r = by_album.get(a["id"]) or {}
        page = [blurb, intro] + [r.get(k, "") for k in ("history",) + SHORT_FIELDS]
        titles = [t.get("title") for t in a.get("tracks") or [] if isinstance(t, dict)]
        check_names(f"{where} (Intro tab)", page, names(a.get("personnel") or [], r.get("personnel") or []), out, titles)
    for r in records:
        where = f"record {r['id']}"
        for k in SHORT_FIELDS:
            if sentences(r[k]) > SHORT_SENTENCES:
                out.append(f"{where}: {k} has {sentences(r[k])} sentences; the limit is {SHORT_SENTENCES}")
        ids = [x["id"] if isinstance(x, dict) else x for x in r["returns"]]
        for d in _dupes(ids):
            out.append(f"{where}: returns names {d!r} twice")
        for x in r["returns"]:
            why = x.get("why", "") if isinstance(x, dict) else ""
            w = f"{where}: returns {x['id'] if isinstance(x, dict) else x}"
            if words(why) > RETURN_WORDS:
                out.append(f"{w} has {words(why)} words; the limit is {RETURN_WORDS}")
            if sentences(why) > 1:
                out.append(f"{w} has {sentences(why)} sentences; the limit is 1")
            if cites(why) > 1:
                out.append(f"{w} carries {cites(why)} citations; the limit is 1")
        if r.get("role") == "classic" and r["question"]:
            block = [x for x in records if r["id"] in (x["cousin_of"], x["stop_of"])]
            texts = [x["relation"] for x in block] + [x.get("why", "") for x in r["returns"] if isinstance(x, dict)]
            lists = [x["personnel"] for x in [r] + block] + [(albums.get(x["album"]) or {}).get("personnel") or [] for x in [r] + block]
            check_names(f"stop {r['id']}", texts, names(*lists), out)


def check_eras(eras, out):
    for d in _dupes(e["id"] for e in eras):
        out.append(f"eras: duplicate id {d!r}")
    for e in eras:
        if e["to"] is not None and e["from"] > e["to"]:
            out.append(f"era {e['id']}: from {e['from']} is after to {e['to']}")
        for field in ("places", "people"):
            check_era_entries(e["id"], field, e[field], out)
        if not isinstance(e["sources"], list):
            out.append(f"era {e['id']} sources: must be a list")
        else:
            for n, s in enumerate(e["sources"], 1):
                if not isinstance(s, str) or not s.strip():
                    out.append(f"era {e['id']} sources {n}: must be a non-empty citation line")


ERA_ENTRY_KEYS = ("name", "url", "note")


def check_era_entries(era_id, field, entries, out):
    """Places and people: a string, or {name, url, note}. A stray key is usually an unquoted comma in a flow map."""
    if not isinstance(entries, list):
        out.append(f"era {era_id} {field}: must be a list")
        return
    for n, x in enumerate(entries, 1):
        where = f"era {era_id} {field} {n}"
        if isinstance(x, str):
            if not x.strip():
                out.append(f"{where}: empty entry")
            continue
        if not isinstance(x, dict):
            out.append(f"{where}: must be a string or a mapping of {', '.join(ERA_ENTRY_KEYS)}")
            continue
        for k in x:
            if k not in ERA_ENTRY_KEYS:
                out.append(f"{where}: unknown key {k!r} (an unquoted comma in a flow map?)")
        if not isinstance(x.get("name"), str) or not x["name"].strip():
            out.append(f"{where}: name is empty")
        url = x.get("url")
        if url is not None and not (isinstance(url, str) and url.startswith(("http://", "https://"))):
            out.append(f"{where}: url {url!r} must start with http:// or https://")


def check_sources(srcs, out):
    for d in _dupes(s.get("id") for s in content.load_yaml("sources.yaml", []) or []):
        out.append(f"sources: duplicate id {d!r}")
    for s in srcs.values():
        where = f"source {s['id']}"
        if s.get("kind") not in content.SOURCE_KINDS:
            out.append(f"{where}: kind {s.get('kind')!r} is not one of {', '.join(content.SOURCE_KINDS)}")
        if not s["title"]:
            out.append(f"{where}: title is empty")
        if s["year"] is not None and not isinstance(s["year"], int):
            out.append(f"{where}: year must be a whole number")
        if s["isbn"] and not _isbn_ok(s["isbn"]):
            out.append(f"{where}: isbn {s['isbn']!r} is not a valid ISBN-10 or ISBN-13 (quote it in YAML)")
        if s["doi"] and not (isinstance(s["doi"], str) and re.fullmatch(r"10\.\d{4,9}/\S+", s["doi"])):
            out.append(f"{where}: doi {s['doi']!r} must look like 10.NNNN/suffix, without https://doi.org/")
        if s["stance"] not in content.SOURCE_STANCES:
            out.append(f"{where}: stance {s['stance']!r} is not one of {', '.join(content.SOURCE_STANCES)}")
    check_stance_rules(out)


def check_stance_rules(out):
    """content/stances.yaml: known tables, string keys, every value in the vocabulary."""
    raw = content.load_yaml("stances.yaml", {}) or {}
    if not isinstance(raw, dict):
        out.append("stances: must be a map of tables")
        return
    for k in raw:
        if k not in content.STANCE_TABLES:
            out.append(f"stances: unknown table {k!r}; the tables are {', '.join(content.STANCE_TABLES)}")
    for table in content.STANCE_TABLES:
        rows = raw.get(table) or {}
        if not isinstance(rows, dict):
            out.append(f"stances {table}: must be a map")
            continue
        for key, stance in rows.items():
            if not isinstance(key, str) or not key.strip():
                out.append(f"stances {table}: key {key!r} must be a non-empty string")
            if stance not in content.SOURCE_STANCES:
                out.append(f"stances {table} {key}: stance {stance!r} is not one of {', '.join(content.SOURCE_STANCES)}")


def _isbn_ok(isbn) -> bool:
    """A quoted ISBN-10 or ISBN-13 whose check digit holds. Hyphens and spaces are allowed."""
    if not isinstance(isbn, str):
        return False
    d = re.sub(r"[\s-]", "", isbn).upper()
    if re.fullmatch(r"\d{9}[\dX]", d):
        return sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(d)) % 11 == 0
    if re.fullmatch(r"97[89]\d{10}", d):
        return sum((3 if i % 2 else 1) * int(c) for i, c in enumerate(d)) % 10 == 0
    return False


def check_literature(albums, srcs, concept_ids, durations, era_ids, out, unverified):
    """Excerpts: each names a known source and a real target, and its quote is in the stored source text.

    A file is an album's, or one of content.LITERATURE_EXTRA (intro, eras): no track there, and an era only in eras."""
    folder = content.CONTENT / "literature"
    raw = {}
    for name in content.LITERATURE_EXTRA:
        if name in albums:
            out.append(f"literature {name}: album id {name!r} is reserved for a non-album literature file")
    for p in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        if p.stem not in albums and p.stem not in content.LITERATURE_EXTRA:
            out.append(f"literature {p.stem}: no album has this id")
            continue
        raw[p.stem] = content.load_yaml(f"literature/{p.name}", []) or []
    for file_id, excerpts in raw.items():
        a = albums.get(file_id) if file_id not in content.LITERATURE_EXTRA else None
        for d in _dupes(e.get("id") for e in excerpts):
            out.append(f"literature {file_id}: duplicate id {d!r}")
        for e in excerpts:
            where = f"literature {file_id}/{e.get('id')}"
            quote = (e.get("quote") or "").strip()
            if not e.get("id"):
                out.append(f"{where}: id is missing")
            if e.get("source") not in srcs:
                out.append(f"{where}: unknown source {e.get('source')!r}")
            if not quote:
                out.append(f"{where}: quote is empty")
            elif len(quote.split()) > QUOTE_WORDS:
                out.append(f"{where}: quote has {len(quote.split())} words; keep quotes under {QUOTE_WORDS}")
            if not (e.get("why") or "").strip():
                out.append(f"{where}: why is empty")
            for c in e.get("concepts") or []:
                if c not in concept_ids:
                    out.append(f"{where}: unknown concept {c!r}")
            track, t, era = e.get("track"), e.get("t"), e.get("era")
            if era is not None and file_id != "eras":
                out.append(f"{where}: era is allowed only in literature/eras.yaml")
            elif era is not None and era not in era_ids:
                out.append(f"{where}: unknown era {era!r}")
            if a is None:
                for k in ("track", "t"):
                    if e.get(k) is not None:
                        out.append(f"{where}: {k} is not allowed in a non-album file")
            elif track is not None and not any(x["id"] == track for x in a["tracks"]):
                out.append(f"{where}: track {track!r} is not in album {file_id}")
            elif t is not None and track is None:
                out.append(f"{where}: t needs a track")
            elif t is not None:
                dur = durations.get((file_id, track))
                if not isinstance(t, (int, float)) or t < 0 or (dur is not None and t > dur):
                    out.append(f"{where}: t {t} is outside the track")
            if quote and e.get("source") in srcs:
                status = lit.excerpt_status(e)
                if status == "missing":
                    out.append(f"{where}: quote not found in data/sources/{e['source']}.txt")
                elif status == "no-text":
                    unverified.append(f"{file_id}/{e.get('id')}")


def check_landing(landing, albums, pairings, threads, out):
    """The landing: one section per pane, the ids its pictures use, and at most LANDING_WORDS words on the screen."""
    if landing is None:
        return
    n, want = len(landing["panes"]), len(content.LANDING_PANES)
    if n != want:
        out.append(f"landing: {n} sections; the landing has {want} panes ({', '.join(content.LANDING_PANES)})")
    if landing["words"] > LANDING_WORDS:
        out.append(f"landing: {landing['words']} words; keep the whole screen within {LANDING_WORDS}")
    if landing["pairing"] not in {p.get("id") for p in pairings}:
        out.append(f"landing: unknown pairing {landing['pairing']!r}")
    if landing["thread"] not in {th.get("id") for th in threads}:
        out.append(f"landing: unknown thread {landing['thread']!r}")
    s = landing["strip"]
    if not isinstance(s, dict) or not all(s.get(k) for k in ("album", "track", "note")):
        out.append("landing: strip needs album, track and note")
        return
    a = albums.get(s["album"])
    track = next((t for t in a["tracks"] if t["id"] == s["track"]), None) if a else None
    if track is None:
        out.append(f"landing: strip names missing track {s['album']}/{s['track']}")
    elif not any(x.get("id") == s["note"] for x in track["notes"]):
        out.append(f"landing: strip names missing note {s['album']}/{s['track']}/{s['note']}")


def check_about(about, albums, srcs, out):
    """The About tab (content/about.md; none is no problem, as for the landing): one section per step, the track, note and excerpt its pictures use, the digest, short steps,
    and the names rule over the whole page (the players of the track's album, the authors of sources.yaml)."""
    if about is None:
        return
    n, want = len(about["steps"]), len(content.ABOUT_STEPS)
    if n != want:
        out.append(f"about: {n} sections; the About tab has {want} steps ({', '.join(content.ABOUT_STEPS)})")
    if words(about["lead"]) > ABOUT_LEAD_WORDS:
        out.append(f"about: the lead has {words(about['lead'])} words; the limit is {ABOUT_LEAD_WORDS}")
    for st in about["steps"]:
        if not st["body"]:
            out.append(f"about {st['id']}: the step has no text")
        if words(st["body"]) > ABOUT_STEP_WORDS:
            out.append(f"about {st['id']}: {words(st['body'])} words; the limit is {ABOUT_STEP_WORDS}")
        if sentences(st["body"]) > ABOUT_STEP_SENTENCES:
            out.append(f"about {st['id']}: {sentences(st['body'])} sentences; the limit is {ABOUT_STEP_SENTENCES}")
    if not about["digest"].strip():
        out.append("about: the digest is empty; paste rows of `trane.listen` for the track")
    a = albums.get(about["album"] or "")
    if a is None:
        out.append(f"about: unknown album {about['album']!r}")
        return
    t = next((x for x in a.get("tracks") or [] if isinstance(x, dict) and x.get("id") == about["track"]), None)
    if t is None:
        out.append(f"about: album {a['id']} has no track {about['track']!r}")
        return
    if about["note"] not in {x.get("id") for x in t.get("notes") or []}:
        out.append(f"about: track {a['id']}/{t['id']} has no note {about['note']!r}")
    if about["excerpt"] not in {e.get("id") for e in content.load_literature(a["id"]) or []}:
        out.append(f"about: literature {a['id']} has no excerpt {about['excerpt']!r}")
    names = {k: set(v) for k, v in people(s["author"] for s in srcs.values()).items()}
    for k, v in people(_player(p) for p in a.get("personnel") or [] if isinstance(p, str)).items():
        names.setdefault(k, set()).update(v)
    titles = [x.get("title") for x in a.get("tracks") or [] if isinstance(x, dict)]
    check_names("about", [about["lead"]] + [st["body"] for st in about["steps"]], names, out, titles)


CANON_SIZE = 100


def check_canon(canon, records, out):
    """content/canon.yaml (trane-a88): unique ids, the held records kept, a release group each, a known origin each."""
    if canon is None:
        return
    from trane.canon import LISTS
    list_ids = {lst["id"] for lst in LISTS}
    ids = [c.get("id") for c in canon]
    for i in _dupes(ids):
        out.append(f"canon: duplicate id {i}")
    if len(canon) != CANON_SIZE:
        out.append(f"canon: {len(canon)} records, not {CANON_SIZE}")
    held = {c["id"] for c in canon if c.get("held")}
    for r in records:
        if r["id"] not in held:
            out.append(f"canon: the held record {r['id']} is missing")
    for c in canon:
        where = f"canon {c.get('id')}"
        for field in ("artist", "title", "year"):
            if not c.get(field):
                out.append(f"{where}: no {field}")
        if not c.get("mbid"):
            out.append(f"{where}: no MusicBrainz release group id")
        elif not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", c["mbid"]):
            out.append(f"{where}: mbid is not a MusicBrainz id: {c['mbid']}")
        unknown = set(c.get("lists") or []) - list_ids
        if unknown:
            out.append(f"{where}: unknown lists {sorted(unknown)}")
        if not c.get("lists") and not c.get("by_hand") and not c.get("held"):
            out.append(f"{where}: in no list and not marked by_hand")


def problems(unverified=None) -> list:
    out = []
    albums = content.load_albums()
    concepts = content.load_yaml("concepts.yaml", []) or []
    pairings = content.load_yaml("pairings.yaml", []) or []
    records = content.load_records()
    eras = content.load_eras()
    concept_ids = {c["id"] for c in concepts}
    durations = check_albums(albums, concept_ids, out)
    check_concepts(concepts, albums, durations, out)
    check_pairings(pairings, albums, concept_ids, durations, out)
    threads = content.load_threads()
    check_threads(threads, albums, concept_ids, durations, out)
    check_landing(content.load_landing(), albums, pairings, threads, out)
    srcs = content.load_sources()
    pages = {"stops": {r["id"] for r in records if r.get("role") == "classic"}, "threads": {t["id"] for t in threads},
             "album": set(albums), "concept": concept_ids}
    check_records(records, eras, albums, content.music_folders(), out, pairings, srcs, pages)
    check_copy(albums, records, srcs, out)
    check_about(content.load_about(), albums, srcs, out)
    check_eras(eras, out)
    check_sources(srcs, out)
    check_canon(content.load_yaml("canon.yaml", None), records, out)
    check_literature(albums, srcs, concept_ids, durations, {e["id"] for e in eras}, out,
                     unverified if unverified is not None else [])
    return out


def main():
    unverified = []
    found = problems(unverified)
    for p in found:
        print(p)
    if unverified:
        print(f"{len(unverified)} quote(s) not tested: no source text in data/sources/ on this machine", file=sys.stderr)
    if found:
        print(f"{len(found)} problem(s)", file=sys.stderr)
        sys.exit(1)
    print("ok")


if __name__ == "__main__":
    main()
