"""MusicBrainz, read only: release groups, releases, recordings, works and artists.

MusicBrainz allows one request per second per client and is sometimes down. Every answer is cached on disk
under `data/v2/mb-cache/`, keyed by the request, so a second import makes no request. A failed request is
retried with a growing pause; after the last try it raises `Unavailable`. A search that finds no clear match
returns None. This module never invents an id.
"""

import difflib
import hashlib
import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from trane import content
from trane.v2.store import WORK_ROLES

BASE = "https://musicbrainz.org/ws/2/"
USER_AGENT = "trane/0.2 (https://github.com/mferri10/trane)"
CACHE = content.ROOT / "data" / "v2" / "mb-cache"
GAP = 1.1  # seconds between two requests
TRIES = 8
CANDIDATES = 8  # releases of one release group looked up in full when matching the shelf

_lock = threading.Lock()
_last = 0.0


class Unavailable(RuntimeError):
    """MusicBrainz did not answer after every retry."""


def _key(path: str, params: dict) -> str:
    q = urllib.parse.urlencode(sorted(params.items()))
    return hashlib.sha1(f"{path}?{q}".encode()).hexdigest()


def _fetch(url: str, agent: str = USER_AGENT, tries: int = TRIES) -> dict:
    global _last
    pause = 3.0
    for attempt in range(tries):
        with _lock:
            wait = _last + GAP - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _last = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {"__missing__": True}
            if e.code not in (429, 500, 502, 503, 504) or attempt == tries - 1:
                raise Unavailable(f"{url}: HTTP {e.code}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == tries - 1:
                raise Unavailable(f"{url}: {e}") from e
        time.sleep(pause)
        pause = min(pause * 2, 60.0)
    raise Unavailable(url)


def get(path: str, params: dict | None = None, cache: Path | None = None, agent: str = USER_AGENT, tries: int = TRIES) -> dict | None:
    """One MusicBrainz answer as JSON, from the disk cache when present. None for a 404."""
    params = dict(params or {})
    params["fmt"] = "json"
    folder = cache or CACHE
    file = folder / f"{_key(path, params)}.json"
    if file.exists():
        data = json.loads(file.read_text())
    else:
        data = _fetch(BASE + path + "?" + urllib.parse.urlencode(params), agent, tries)
        folder.mkdir(parents=True, exist_ok=True)
        tmp = file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data))
        tmp.rename(file)
    return None if data.get("__missing__") else data


def norm(s: str) -> str:
    """A title or a name for comparison: lower case, no accents, no punctuation, `&` as `and`."""
    s = unicodedata.normalize("NFKD", s or "").lower()
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("&", " and ")
    s = re.sub(r"\((take|alternate|alt|version|mono|stereo|remaster)[^)]*\)", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _quote(s: str) -> str:
    return '"' + s.replace("\\", " ").replace('"', " ") + '"'


# --- release groups and releases -------------------------------------------------------------------------------

def _plain_album(rg: dict) -> bool:
    return rg.get("primary-type") == "Album" and not rg.get("secondary-types")


def search_release_group(title: str, artist: str, year: int | None = None) -> dict | None:
    """The one album release group whose title and artist match, or None.

    A hit needs an artist credit that holds the artist's normalised name, and the same normalised title. With no such
    hit, a plain album whose title starts with ours ("Something Else!!!! The Music of Ornette Coleman") counts, when
    it is the only one. Among several hits, plain albums (no compilation, no live tag) come first; then the first
    release year nearest to `year` wins; an equal tie returns None.
    """
    q = f"releasegroup:{_quote(title)} AND artist:{_quote(artist)}"
    data = get("release-group/", {"query": q, "limit": 25}) or {}
    want_t, want_a = norm(title), norm(artist)
    exact, longer = [], []
    for rg in data.get("release-groups", []):
        credit = norm(" ".join(c.get("name", "") + " " + c.get("artist", {}).get("name", "")
                               for c in rg.get("artist-credit", [])))
        if want_a not in credit:
            continue
        t = norm(rg.get("title", ""))
        if t == want_t:
            exact.append(rg)
        elif t.startswith(want_t + " ") and _plain_album(rg):
            longer.append(rg)
    hits = exact or (longer if len(longer) == 1 else [])
    if not hits:
        return None
    albums = [rg for rg in hits if _plain_album(rg)]
    hits = albums or hits
    if len(hits) == 1:
        return hits[0]
    if year is None:
        return None

    def dist(rg):
        y = (rg.get("first-release-date") or "")[:4]
        return abs(int(y) - year) if y.isdigit() else 999
    hits.sort(key=dist)
    if dist(hits[0]) == dist(hits[1]):
        return None
    return hits[0]


def release_group(mbid: str) -> dict | None:
    return get(f"release-group/{mbid}", {"inc": "releases+artist-credits"})


def releases(rg_mbid: str) -> list:
    """Every release of a release group, with its media and track counts."""
    out, offset = [], 0
    while True:
        data = get("release/", {"release-group": rg_mbid, "inc": "media", "limit": 100, "offset": offset}) or {}
        page = data.get("releases", [])
        out += page
        offset += len(page)
        if not page or offset >= data.get("release-count", 0):
            return out


def first_label(rg_mbid: str) -> tuple[dict, dict] | None:
    """(label, release): the label of the first release of the group, the original issue, not the reissue that the
    shelf matched. The earliest dated release with a real label wins; an official one before any other on one date.
    A first release with two labels (ABC Records and its imprint impulse!) gives the one on more releases of the
    group; a holding, a distributor or a manufacturer only when nothing else is listed."""
    found, offset = [], 0
    while True:
        data = get("release/", {"release-group": rg_mbid, "inc": "labels", "limit": 100, "offset": offset}) or {}
        page = data.get("releases", [])
        found += page
        offset += len(page)
        if not page or offset >= data.get("release-count", 0):
            break
    def real(rel):
        out = [i["label"] for i in rel.get("label-info") or [] if (i.get("label") or {}).get("id")
               and i["label"].get("name", "").lower() not in ("[no label]", "no label")]
        trade = [lab for lab in out if lab.get("type") not in ("Holding", "Distributor", "Manufacturer")]
        return trade or out

    on = {}
    for rel in found:
        for lab_id in {lab["id"] for lab in real(rel)}:
            on[lab_id] = on.get(lab_id, 0) + 1
    best = None
    for rel in found:
        labels = sorted(real(rel), key=lambda lab: -on[lab["id"]])
        if not labels or not rel.get("date"):
            continue
        key = (rel["date"].ljust(10, "9"), rel.get("status") != "Official", rel["id"])
        if best is None or key < best[0]:
            best = (key, labels[0], rel)
    return (best[1], best[2]) if best else None


RELEASE_INC = "recordings+artist-credits+labels+recording-level-rels+work-rels+artist-rels+work-level-rels+place-rels"


def release(mbid: str) -> dict | None:
    """One release with its tracks, their recordings, the recordings' works and performer credits."""
    return get(f"release/{mbid}", {"inc": RELEASE_INC})


def recording(mbid: str) -> dict | None:
    return get(f"recording/{mbid}", {"inc": "artist-rels+work-rels+place-rels+artist-credits"})


def work(mbid: str) -> dict | None:
    return get(f"work/{mbid}", {"inc": "artist-rels"})


def artist(mbid: str) -> dict | None:
    return get(f"artist/{mbid}")


def tracks_of(rel: dict) -> list:
    """The tracks of a release in order: `{position, disc, title, length, recording}` (length in seconds)."""
    out = []
    for medium in rel.get("media", []):
        for t in medium.get("tracks", []):
            rec = t.get("recording") or {}
            length = t.get("length") or rec.get("length")
            out.append({
                "disc": medium.get("position", 1),
                "position": t.get("position"),
                "title": t.get("title") or rec.get("title", ""),
                "length": length / 1000 if length else None,
                "recording": rec,
            })
    return out


FUZZY = 0.85  # the least similarity of two squashed titles that still name one track
FUZZY_GAP = 20.0  # seconds: a fuzzy title match must also agree on the duration


def title_score(a: str, b: str) -> float:
    """1.0 for the same normalised title; else the similarity of the two titles with no spaces and no apostrophes
    ("Everytime We Say Good Bye" and "Ev'ry Time We Say Goodbye")."""
    na, nb = norm(a), norm(b)
    if na == nb:
        return 1.0
    sa, sb = na.replace(" ", ""), nb.replace(" ", "")
    if sa == sb:
        return 0.99
    return difflib.SequenceMatcher(None, sa, sb).ratio()


def find_track(title: str, duration: float | None, tracks: list) -> dict | None:
    """The release track that is this local track: the same title, the nearest duration among several; else the
    most similar title above FUZZY whose duration is within FUZZY_GAP. None when nothing fits."""
    exact = [t for t in tracks if norm(t["title"]) == norm(title)]
    if exact:
        if len(exact) == 1 or not duration:
            return exact[0] if len(exact) == 1 else None
        return min(exact, key=lambda t: abs((t["length"] or 0) - duration))
    scored = [(title_score(title, t["title"]), t) for t in tracks]
    scored = [(sc, t) for sc, t in scored if sc >= FUZZY
              and (not duration or not t["length"] or abs(t["length"] - duration) <= FUZZY_GAP)]
    if not scored:
        return None
    scored.sort(key=lambda x: -x[0])
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None
    return scored[0][1]


def match_release(rg_mbid: str, local: list) -> tuple[dict | None, str]:
    """The release of a release group that best fits the local tracks, and why.

    `local` lists `{title, duration}` for the files on the shelf. The release that holds the most local tracks wins
    (`find_track`); it must hold at least half of them. Then the smallest summed duration gap wins, then the smallest
    track count (the plain LP before the deluxe set). No fitting release returns None and the reason.
    """
    best, best_key = None, None
    # A popular record has hundreds of releases. Look closely at the few likeliest: official ones that hold at
    # least as many tracks as the shelf, fewest tracks first, then the earliest date.
    def rank(r):
        n = sum(m.get("track-count", 0) for m in r.get("media", []))
        return (r.get("status") != "Official", n < len(local), abs(n - len(local)), r.get("date") or "9999")
    for r in sorted(releases(rg_mbid), key=rank)[:CANDIDATES]:
        full = release(r["id"])
        if not full:
            continue
        tracks = tracks_of(full)
        held, gap = 0, 0.0
        for t in local:
            hit = find_track(t["title"], t.get("duration"), tracks)
            if hit:
                held += 1
                if t.get("duration") and hit["length"]:
                    gap += abs(hit["length"] - t["duration"])
        if held * 2 < len(local) or held == 0:
            continue
        key = (-held, round(gap), len(tracks))
        if best_key is None or key < best_key:
            best, best_key = full, key
    if best is None:
        return None, "no release of the release group holds half of the local tracks"
    return best, f"{-best_key[0]} of {len(local)} local tracks held, duration gap {best_key[1]} s"


# --- people ----------------------------------------------------------------------------------------------------

# A performer that MusicBrainz names by mistake -> the one who plays (trane-a118). Each pair was looked up by hand.
WRONG_ARTIST = {
    "fc0cd900-7428-431b-a430-11e7e10bb28a": ("2e38e1de-2890-4620-8467-5b0bb4641cb9", "Milt Jackson"),   # Milton Jackson, a DJ from Glasgow
}


def performers(rel: dict) -> dict:
    """Artist id -> {name, roles: set, recordings: set} from the release's and its recordings' artist relations."""
    out: dict = {}

    def add(rel_item, rec_id=None):
        if rel_item.get("target-type") != "artist":
            return
        a = rel_item.get("artist") or {}
        if not a.get("id"):
            return
        aid, name = WRONG_ARTIST.get(a["id"], (a["id"], a.get("name", "")))
        row = out.setdefault(aid, {"name": name, "roles": set(), "recordings": set()})
        role = rel_item.get("type", "")
        attrs = [a for a in rel_item.get("attributes") or [] if a not in ("additional", "guest", "solo", "minor")]
        if role in ("instrument", "vocal") and attrs:
            role = ", ".join(attrs)  # "piano", "tenor saxophone", "lead vocals"
        elif role == "vocal":
            role = "vocals"
        row["roles"].add(role)
        if rec_id:
            row["recordings"].add(rec_id)

    for r in rel.get("relations", []):
        add(r)
    for t in tracks_of(rel):
        rec = t["recording"]
        for r in rec.get("relations", []):
            add(r, rec.get("id"))
    return out


SESSION_RELS = ("recorded at", "recorded in", "performance", "instrument", "vocal", "performer", "performing orchestra")


def session_dates(rel: dict) -> list:
    """The days of the sessions of a release: the full begin dates (`YYYY-MM-DD`) of the relations of its recordings
    that a session dates (recorded at, instrument, performance), sorted. An ingested record takes its `recorded_on`
    and `recorded` from them."""
    out = set()
    for t in tracks_of(rel):
        for r in t["recording"].get("relations", []):
            b = r.get("begin") or ""
            if r.get("type") in SESSION_RELS and re.fullmatch(r"\d{4}-\d\d-\d\d", b):
                out.add(b)
    return sorted(out)


def works_of(rec: dict) -> list:
    """The work ids a recording performs (`performance` relations)."""
    return [r["work"]["id"] for r in rec.get("relations", [])
            if r.get("target-type") == "work" and r.get("type") == "performance" and r.get("work", {}).get("id")]


def writers(work: dict) -> list:
    """Who wrote a work, from its artist relations: [{id, name, role}], role one of `WORK_ROLES`, in the order of
    MusicBrainz. A release asked with `work-level-rels` carries them on each work of each recording."""
    out = []
    for r in work.get("relations") or []:
        a = r.get("artist") or {}
        if r.get("target-type") == "artist" and r.get("type") in WORK_ROLES and a.get("id"):
            row = {"id": a["id"], "name": a.get("name", ""), "role": r["type"]}
            if row not in out:
                out.append(row)
    return out
