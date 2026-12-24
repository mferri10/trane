"""Load authored content (YAML) and merge in edits made from the browser.

Every loader keeps its parsed result in one in-process cache, keyed by the file's resolved path and stamped with
its mtime and size. A changed file shows on the next call; no restart. A loader hands out a deep copy, because
callers write into the records. One lock guards the cache: two threads never parse the same file at once.
"""

import copy
import functools
import json
import os
import posixpath
import re
import threading
import time
import unicodedata
import urllib.parse
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
OVERRIDES = ROOT / "data" / "overrides.json"
MUSIC_ROOT = Path(os.environ.get("TRANE_MUSIC", "/mnt/media1/Music"))

# libyaml parses the same files six times faster than the pure-Python loader. Both return equal dicts.
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

_CACHE: dict = {}  # key -> (stamp, value)
_LOCK = threading.RLock()  # re-entrant: load_albums() builds through load_records() and load_overrides()
_WRITE = threading.Lock()  # one read-modify-write of a data file at a time
FRESH_NS = 100_000_000  # 0.1 s


def _stamp(path: Path):
    """What a file is now: (mtime, size), or None when it does not exist.

    File clocks tick every few milliseconds. A file written twice inside one tick, at the same size, has one stamp.
    So a file younger than FRESH_NS gets a stamp that never matches: it is parsed again until it settles.
    """
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    if time.time_ns() - st.st_mtime_ns < FRESH_NS:
        return st.st_mtime_ns, st.st_size, time.monotonic_ns()
    return st.st_mtime_ns, st.st_size


def _cached(key, stamp, build):
    """A deep copy of `build()`, kept while `stamp` stays the same."""
    with _LOCK:
        hit = _CACHE.get(key)
        if hit is None or hit[0] != stamp:
            hit = (stamp, build())
            _CACHE[key] = hit
        return copy.deepcopy(hit[1])


def forget() -> None:
    """Drop every cached result. The in-process writers call it: a write and a read can share one mtime tick."""
    with _LOCK:
        _CACHE.clear()


def parse_yaml(text: str):
    return yaml.load(text, Loader=LOADER)


def shelf_path(folder: str, file: str) -> str:
    """The path of an audio file under the music root. The file of a track can lie in another folder than its record
    (`../<folder>/<file>`, `content/originals.yaml`)."""
    return posixpath.normpath(f"{folder}/{file}")


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def load_overrides() -> dict:
    path = OVERRIDES.resolve()
    stamp = _stamp(path)
    if stamp is None:
        return {}
    return _cached(("overrides", path), stamp, lambda: json.loads(path.read_text()))


def save_override(key: str, fields: dict) -> None:
    with _WRITE:
        data = load_overrides()
        data.setdefault(key, {}).update(fields)
        OVERRIDES.parent.mkdir(parents=True, exist_ok=True)
        tmp = OVERRIDES.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
        tmp.replace(OVERRIDES)
        forget()


def _apply(items: list, prefix: str, overrides: dict) -> None:
    for item in items:
        item["edited"] = False
        ov = overrides.get(f"{prefix}/{item['id']}")
        if ov:
            item.update(ov)
            item["edited"] = True


SPAN_KINDS = ("chorus", "vamp", "break", "free", "rubato")
GRID_KINDS = ("chorus", "vamp")
# A chorus span takes these from the chorus span before it unless it sets them.
CHORUS_KEYS = ("name", "key", "bars", "perRow", "rows", "beatsPerBar", "chords", "chordsNote", "before")


def form_spans(form, overrides: dict | None = None, prefix: str = "") -> list:
    """The form of a track as an ordered list of spans. An old single `form` mapping is a list of one.

    Each span gets its `kind` (default `chorus`), `start`, and `end` (the next span's start, or None).
    A grid span (`chorus`, `vamp`) gets `anchor` (default: its start) and `beatsPerBar`.
    A chorus span inherits CHORUS_KEYS from the chorus span before it. Overrides apply first.
    """
    if not form:
        return []
    spans = [dict(s) for s in ([form] if isinstance(form, dict) else form)]
    _apply(spans, prefix, overrides or {})
    prev = {}
    for s in spans:
        s.setdefault("kind", "chorus")
        if s["kind"] == "chorus":
            if "bars" not in s and s.get("rows"):
                s["bars"] = sum(s["rows"])
            for k in CHORUS_KEYS:
                if k not in s and k in prev:
                    s[k] = prev[k]
            s.setdefault("perRow", 4)
            prev = s
        if s["kind"] in GRID_KINDS:
            s.setdefault("beatsPerBar", prev.get("beatsPerBar", 4))
            s.setdefault("start", s.get("anchor", 0))
            s.setdefault("anchor", s["start"])
        else:
            s.setdefault("start", 0)
    for i, s in enumerate(spans):
        s["end"] = spans[i + 1]["start"] if i + 1 < len(spans) else None
    return spans


def load_albums() -> dict:
    """Every album, prepared: ids, defaults, overrides applied, form spans, records attached.

    The cache stamp covers every album file, the overrides and records.yaml, so a new album file, an Edit-mode
    save and a records edit all show on the next call.
    """
    folder = (CONTENT / "albums").resolve()
    paths = sorted(folder.glob("*.yaml"))
    stamp = (tuple((p.name, _stamp(p)) for p in paths), _stamp(OVERRIDES.resolve()), _stamp((CONTENT / "records.yaml").resolve()))
    return _cached(("albums", folder), stamp, lambda: _build_albums(paths))


def _build_albums(paths: list) -> dict:
    overrides = load_overrides()
    albums = {}
    for path in paths:
        album = parse_yaml(path.read_text())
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
            track["form"] = form_spans(track.get("form"), overrides, prefix)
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
    path = (CONTENT / name).resolve()
    stamp = _stamp(path)
    if default is not _MISSING and stamp is None:
        return default
    return _cached(("yaml", path), stamp, lambda: parse_yaml(path.read_text()))


ROLES = ("classic", "avant", "also")
RECORD_TEXT = ("question", "history", "reception", "importance", "relation", "essay", "canon", "why")
RECORD_LISTS = ("personnel", "links", "returns", "match")


@functools.lru_cache(maxsize=4096)
def norm(s: str) -> str:
    """Lower case, no accents, `_` and `-` as spaces. Folder names and match terms meet here.

    Memoized: the timeline matches every record against every library folder (455 folders on the shelf).
    """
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
        for k in ("cousin_of", "stop_of", "album", "featured", "pairing"):
            r.setdefault(k, None)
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

# The school a source speaks from (trane-a89). docs/architecture.md, Literature, says what each value means.
SOURCE_STANCES = ("formal", "social", "interaction", "historiography", "idiom", "musician", "press", "reference", "unset")
STANCE_TABLES = ("speakers", "authors", "kinds", "venues", "sites")


def load_stance_rules() -> dict:
    """The tables of content/stances.yaml. Author keys compare in lower case, without a "(...)" part or "Jr."."""
    raw = load_yaml("stances.yaml", {}) or {}
    raw = raw if isinstance(raw, dict) else {}
    # A table that is not a map counts as empty here; trane.check reports it.
    rules = {k: dict(raw[k]) if isinstance(raw.get(k), dict) else {} for k in STANCE_TABLES}
    rules["authors"] = {_author_key(str(a)).lower(): v for a, v in rules["authors"].items()}
    return rules


def stance_of(source: dict, rules: dict) -> tuple:
    """(stance, origin) of one source. The first rule that places it wins:

    work      the record's own `stance` field: a per-work decision, `unset` included
    speaker   the kind gives the words to the person interviewed (interview, oral history): before the author
    author    the author table
    kind      the kind table (a review is press)
    venue     a venue-table name inside the `in` field
    site      the host of the URL of a web source
    none      no rule places it: `unset`. The rule never guesses.
    """
    if source.get("stance"):
        return source["stance"], "work"
    kind = source.get("kind")
    if kind in rules["speakers"]:
        return rules["speakers"][kind], "speaker"
    author = _author_key(source.get("author") or "").lower()
    if author in rules["authors"]:
        return rules["authors"][author], "author"
    if kind in rules["kinds"]:
        return rules["kinds"][kind], "kind"
    where = (source.get("in") or "").lower()
    for venue, stance in rules["venues"].items():
        if venue.lower() in where:
            return stance, "venue"
    if kind == "web" and source.get("url"):
        host = urllib.parse.urlparse(source["url"]).netloc.lower().removeprefix("www.")
        if host in rules["sites"]:
            return rules["sites"][host], "site"
    return "unset", "none"


def load_sources() -> dict:
    """Source id -> bibliographic record from content/sources.yaml, with its `stance` and `stance_from`."""
    sources = {}
    rules = load_stance_rules()
    for s in load_yaml("sources.yaml", []) or []:
        s = dict(s)  # the parsed file is cached: a derived stance must not read as the record's own next time
        for k in ("author", "title", "in", "publisher", "url", "shelf", "note", "isbn", "doi"):
            s.setdefault(k, "")
        s.setdefault("year", None)
        s["stance"], s["stance_from"] = stance_of(s, rules)
        sources[s["id"]] = s
    return sources


def citation(source: dict, page: str = "") -> str:
    """A light-markdown citation: author, title, where, year, page."""
    book = source["kind"] in ("book", "liner")
    title = f"*{source['title']}*" if book else f"“{source['title']}”"
    parts = [p for p in (source["author"], title, f"*{source['in']}*" if source["in"] else "", str(source["year"] or ""), page) if p]
    return ", ".join(parts)


# Author-date citations in the texts: "(Levy 2022, ch. 16; Gleason 1957)". A name, then a year or "n.d.".
# A month before a year is a date, not a citation: "(December 1955)".
CITE_GROUP = re.compile(r"\(([^()]*)\)")
CITE_PART = re.compile(r"^((?:[A-Z][\w'’.-]*,?\s)+?)(\d{4}\b|n\.d\.)")
MONTHS = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"}


def _author_key(author: str) -> str:
    """The part of an author that a citation names: "Eugene Holley Jr." -> "Eugene Holley"."""
    author = re.sub(r"\s*\(.*?\)", "", author)
    return re.sub(r",?\s+Jr\.?$", "", author).strip()


def cited(text: str) -> list:
    """The (name, year) pairs that a text cites, in order of first use. Year is None for "n.d."."""
    out = []
    for group in CITE_GROUP.findall(text or ""):
        for part in group.split(";"):
            m = CITE_PART.match(part.strip())
            name = m.group(1).strip().rstrip(",") if m else ""
            if not m or name in MONTHS:
                continue
            key = (name, None if m.group(2) == "n.d." else int(m.group(2)))
            if key not in out:
                out.append(key)
    return out


def resolve_cites(texts: list, sources: dict) -> tuple:
    """Source ids behind the citations in some texts, plus the citations that match no source.

    A citation matches a source with the same year whose author ends with the cited name.
    Two sources with the same author, year and url are one work: the first one counts.
    """
    ids, missing = [], []
    for text in texts:
        for name, year in cited(text):
            hits = [s for s in sources.values() if s["year"] == year and _author_key(s["author"]).endswith(name)]
            if not hits:
                if f"{name} {year or 'n.d.'}" not in missing:
                    missing.append(f"{name} {year or 'n.d.'}")
                continue
            seen = {(sources[i]["author"], sources[i]["url"]) for i in ids if sources[i]["url"]}
            for s in hits:
                if s["id"] in ids or (s["url"] and (s["author"], s["url"]) in seen):
                    continue
                ids.append(s["id"])
                seen.add((s["author"], s["url"]))
    return ids, missing


# The texts of a record that carry citations, each checked against sources.yaml. The essay is checked apart.
CARD_TEXT = ("history", "reception", "importance", "relation", "canon")
# The texts the stop block shows, whose citations make its sources list (trane-a73: the block is a teaser; the
# history, reception and importance show on the album page's Intro tab).
STOP_TEXT = ("question", "relation")


def record_texts(r: dict) -> list:
    return [r[k] for k in CARD_TEXT]


# Literature files that belong to no album: quotes for the intro and for the eras. Nothing renders them yet.
LITERATURE_EXTRA = ("intro", "eras")


def load_literature(album_id: str) -> list:
    """Excerpts in content/literature/<album>.yaml, each with its citation and link out."""
    if album_id in LITERATURE_EXTRA:
        return []
    path = (CONTENT / "literature" / f"{album_id}.yaml").resolve()
    stamp = (_stamp(path), _stamp((CONTENT / "sources.yaml").resolve()))
    return _cached(("literature", path), stamp, lambda: _build_literature(album_id))


def _build_literature(album_id: str) -> list:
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
    """The folder names on the shelf. Cached on the root's own mtime: it changes when a folder comes or goes.

    A host that holds only the annotated albums reads the home shelf from `TRANE_SHELF`: a text file, one folder name a
    line, that the push writes. Without it, a record owned at home would read as not owned there.
    """
    shelf = os.environ.get("TRANE_SHELF")
    if shelf:
        p = Path(shelf)
        return _cached(("shelf", p), _stamp(p), lambda: sorted({ln.strip() for ln in p.read_text().splitlines() if ln.strip()}))
    root = MUSIC_ROOT.resolve()
    return _cached(("folders", root), _stamp(root), lambda: sorted(p.name for p in root.iterdir() if p.is_dir()))


def record_folder(record: dict, folders: list):
    return next((f for f in folders if matches(record, f)), None)


def records_index(albums: dict | None = None) -> list:
    """Every record in time order, with its `state`, `folder`, `cousin` and `others`. All its fields, no cites."""
    albums = load_albums() if albums is None else albums
    records = load_records()
    folders = music_folders()
    cousins = {r["cousin_of"]: r["id"] for r in records if r["role"] == "avant" and r["cousin_of"]}
    others = {}
    for r in records:
        if r["role"] == "also" and r["stop_of"]:
            others.setdefault(r["stop_of"], []).append(r["id"])
    for r in records:
        r["folder"] = record_folder(r, folders)
        if r["album"] in albums:
            r["state"] = albums[r["album"]]["status"]
        else:
            r["state"] = "owned" if r["folder"] else "not_owned"
        r["recorded_on"] = first_session(albums[r["album"]].get("recorded")) if r["album"] in albums else None
        r["cousin"] = r["cousin_of"] if r["role"] == "avant" else cousins.get(r["id"])
        r["others"] = others.get(r["id"], [])
    records.sort(key=lambda r: (r["year"], ROLES.index(r["role"]) if r["role"] in ROLES else 9, r["title"]))
    return records


_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_SEASONS = {"spring": 3, "summer": 6, "autumn": 9, "fall": 9, "winter": 12}
_DATE_TOKEN = re.compile(r"\b(" + "|".join(_MONTHS + tuple(_SEASONS)) + r")\b|\b(1[89]\d\d|20\d\d)\b|\b(\d{1,2})\b", re.I)


def first_session(recorded: str | None) -> str | None:
    """The earliest recording date in an album's `recorded` line, as `YYYY-MM-DD`, or None.

    The line is free text: `June 22, 1956 · Van Gelder Studio …`, `21, 24 and 26 October 1960 · …`,
    `11 October 1939 · …; 20 January 1956 · …`. Each `;` clause is read up to its first ` · ` (the place), with the
    parentheses (sources, track lists) dropped. A clause that opens with a digit is day-month-year: the days stand
    before their month; otherwise month-day-year: the days stand after it. A month takes the next year in the clause.
    A season stands for its first month; a month without a day is its first. The Albums tab sorts by this (trane-a71).
    """
    if not recorded:
        return None
    best = None
    for clause in str(recorded).split(";"):
        part = re.sub(r"\([^)]*\)", " ", clause.split(" · ")[0]).strip()
        toks = [(m.start(), "month" if m.group(1) else "year" if m.group(2) else "day", m.group(0)) for m in _DATE_TOKEN.finditer(part)]
        dmy = part[:1].isdigit()
        for i, (_, kind, text) in enumerate(toks):
            if kind != "month":
                continue
            w = text.lower()
            month = _MONTHS.index(w) + 1 if w in _MONTHS else _SEASONS[w]
            year = next((int(t) for _, k, t in toks[i + 1:] if k == "year"), None)
            if year is None:
                continue
            if dmy:
                j = i - 1
                days = []
                while j >= 0 and toks[j][1] == "day":
                    days.append(int(toks[j][2]))
                    j -= 1
            else:
                days = []
                for _, k, t in toks[i + 1:]:
                    if k != "day":
                        break
                    days.append(int(t))
            days = [d for d in days if 1 <= d <= 31] if w in _MONTHS else []
            date = f"{year:04d}-{month:02d}-{min(days) if days else 1:02d}"
            best = date if best is None or date < best else best
    return best


# What the timeline index carries per record and per era: ids, one-line fields, nothing longer. `recorded_on` is the
# album's first session (`first_session`), null for a record without an album.
TIMELINE_RECORD = ("id", "title", "artist", "year", "role", "album", "cousin", "others", "state", "why", "question", "pairing", "featured", "recorded_on")
TIMELINE_ERA = ("id", "from", "to", "title", "short")


def timeline(albums: dict | None = None) -> dict:
    """The board's index: every record and every era, one line each. No texts, no refs, no heard marks."""
    records = [{k: r[k] for k in TIMELINE_RECORD} for r in records_index(albums)]
    eras = [{k: e[k] for k in TIMELINE_ERA} for e in load_eras()]
    return {"records": records, "eras": eras}


def intro_text() -> str:
    intro = CONTENT / "intro.md"
    return intro.read_text() if intro.exists() else ""


# The landing's four panes, in the order of the `## ` sections of content/landing.md.
LANDING_PANES = ("pairing", "strip", "thread", "page")
EMPTY_LANDING = {"pairing": None, "strip": None, "thread": None, "lead": "", "panes": [], "words": 0}
_FRONT = re.compile(r"\A---\n(.*?)\n---\n?", re.S)


def parse_landing(text: str) -> dict:
    """The landing text: a front matter with the ids its pictures use, a lead, one `## ` section per pane.

    `words` counts the lead and the bodies: every word on the screen that the file puts there."""
    front = {}
    m = _FRONT.match(text)
    if m:
        front = parse_yaml(m.group(1)) or {}
        text = text[m.end():]
    parts = re.split(r"^## +", text, flags=re.M)
    lead = parts[0].strip()
    panes = []
    for i, part in enumerate(parts[1:]):
        title, _, body = part.partition("\n")
        pid = LANDING_PANES[i] if i < len(LANDING_PANES) else f"pane{i + 1}"
        panes.append({"id": pid, "title": title.strip(), "body": body.strip()})
    words = len(" ".join([lead, *(p["body"] for p in panes)]).split())
    return {"pairing": front.get("pairing"), "strip": front.get("strip"), "thread": front.get("thread"),
            "lead": lead, "panes": panes, "words": words}


def load_landing() -> dict | None:
    """The landing from content/landing.md, or None when there is no file."""
    path = CONTENT / "landing.md"
    stamp = _stamp(path)
    if stamp is None:
        return None
    return _cached(("landing", path), stamp, lambda: parse_landing(path.read_text()))


# How a track is annotated (trane-a84): the About tab's steps, in the order of the `## ` sections of content/about.md.
ABOUT_STEPS = ("recording", "stems", "beats", "notes", "truth", "reading", "literature", "note")
EMPTY_ABOUT = {"album": None, "track": None, "note": None, "excerpt": None, "digest": "", "lead": "", "steps": []}


def parse_about(text: str) -> dict:
    """The About tab's annotation part: a front matter with the track its pictures use, a lead, one `## ` section
    per step. `album`, `track`: the one track every picture shows. `note`: the note of the last step. `excerpt`: the
    literature excerpt of the literature step. `digest`: rows of `trane.listen` for that track, as the model reads them."""
    front = {}
    m = _FRONT.match(text)
    if m:
        front = parse_yaml(m.group(1)) or {}
        text = text[m.end():]
    parts = re.split(r"^## +", text, flags=re.M)
    steps = []
    for i, part in enumerate(parts[1:]):
        title, _, body = part.partition("\n")
        sid = ABOUT_STEPS[i] if i < len(ABOUT_STEPS) else f"step{i + 1}"
        steps.append({"id": sid, "title": title.strip(), "body": body.strip()})
    return {"album": front.get("album"), "track": front.get("track"), "note": front.get("note"),
            "excerpt": front.get("excerpt"), "digest": (front.get("digest") or "").rstrip(),
            "lead": parts[0].strip(), "steps": steps}


def load_about() -> dict | None:
    """The About tab's annotation part from content/about.md, or None when there is no file."""
    path = CONTENT / "about.md"
    stamp = _stamp(path)
    if stamp is None:
        return None
    return _cached(("about", path), stamp, lambda: parse_about(path.read_text()))


def stop_id(record: dict, records: list):
    """The classic whose stop a record belongs to: itself, the classic of its cousin, or its `stop_of`."""
    if record["role"] == "classic":
        return record["id"]
    if record["role"] == "avant":
        return record["cousin_of"]
    return record["stop_of"]


def load_threads() -> list:
    """Threads from content/threads.yaml: a concept followed across albums, one clip after another."""
    threads = load_yaml("threads.yaml", []) or []
    for th in threads:
        th.setdefault("concept", None)
        th.setdefault("intro", "")
        th.setdefault("clips", [])
        for c in th["clips"]:
            c.setdefault("line", "")
            c.setdefault("label", "")
            c["key"] = clip_key(c)
    return threads


def clip_key(clip: dict) -> str:
    """A thread clip's stable id: `<album>/<track>@<start>`, the start in seconds with no trailing zeros. It keeps a
    listened mark on its clip when a thread's clips change order (trane-a76)."""
    start = f"{float(clip.get('start') or 0):.2f}".rstrip("0").rstrip(".")
    return f"{clip['album']}/{clip['track']}@{start}"


def mark_ids() -> dict:
    """What a user can mark as listened (trane-a76): {kind: set of ids}. A stop is its classic's record id, a clip its
    `clip_key`, an album the id of an album page a record points to."""
    records, albums = load_records(), load_albums()
    return {
        "stop": {r["id"] for r in records if r["role"] == "classic"},
        "clip": {c["key"] for th in load_threads() for c in th["clips"]},
        "album": {r["album"] for r in records if r["album"] in albums},
    }


def concept_uses(concept_id: str) -> dict:
    """Every note and excerpt that names a concept, tracks in album order.

    Albums sort by year, then by the order of their records in records.yaml, which lists records as they were made.
    """
    order = {r["id"]: i for i, r in enumerate(load_records())}
    albums = sorted(load_albums().values(), key=lambda a: (a.get("year") or 0, order.get(a["record"], len(order)), a["title"]))
    notes, excerpts = [], []
    for a in albums:
        head = {"album": a["id"], "albumTitle": a["title"], "artist": a.get("artist", ""), "year": a.get("year")}
        titles = {t["id"]: t["title"] for t in a["tracks"]}
        for t in a["tracks"]:
            for n in t["notes"]:
                if concept_id in (n.get("concepts") or []):
                    notes.append(head | {"track": t["id"], "trackTitle": t["title"], "t": n.get("t", 0), "id": n["id"], "title": n.get("title", "")})
        for e in load_literature(a["id"]):
            if concept_id in e["concepts"]:
                excerpts.append(head | {"trackTitle": titles.get(e["track"], "")} | e)
    return {"notes": notes, "excerpts": excerpts}


def warm() -> None:
    """Parse everything once, so the first request after a start is as fast as the rest."""
    for album_id in load_albums():
        load_literature(album_id)
    load_sources()
    load_eras()
    load_threads()
    load_yaml("concepts.yaml", [])
    load_yaml("pairings.yaml", [])
