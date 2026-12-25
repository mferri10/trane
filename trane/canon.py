"""The canon: a counted list of records, built from published lists (trane-a88).

Run via `uv run python -m trane.canon <command>`:

    collect [list ...]   Parse each list's stored text into rows: data/canon/lists/<id>.json
    resolve              Give every row a MusicBrainz release group (cached in data/canon/mb.json)
    count                Merge, count, filter; write data/canon/count.json
    table [--top N]      Print the table for Marco (markdown)
    write                Write content/canon.yaml and content/canon-wanted.txt from content/canon-picks.yaml

Every list is a stored source (data/sources/<id>.txt, ignored by git). A row carries a quote that
`sources.find` locates in that text, so every point of the count can be checked. The list rows stay in
data/canon/ and never enter git: a list's selection is the copyrighted part.

The rules are Marco's (pre-brief of trane-a88): eight lists in two families of equal weight; no pop or
jazz-rock fusion (electric Miles to 1975 may enter on its count); a deny list; at most 8 records made
before 1945; a vocal record only with a count in the top 20; at most 4 records per leader.
"""

import argparse
import concurrent.futures
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

from trane import content, sources

DATA = content.ROOT / "data" / "canon"
LISTS_DIR = DATA / "lists"
MB_CACHE = DATA / "mb.json"
COUNT = DATA / "count.json"
PICKS = content.ROOT / "content" / "canon-picks.yaml"
CANON = content.ROOT / "content" / "canon.yaml"
WANTED = content.ROOT / "content" / "canon-wanted.txt"

MB = "https://musicbrainz.org/ws/2/"
USER_AGENT = "trane/0.1 (https://github.com/mferri10/trane)"
SIZE = 100

# One entry per list. `parse` names the parser; `start`/`end` bound the list inside the stored text.
LISTS = [
    {"id": "penguin-core", "family": "mainstream", "source": "cook-2008-core", "parse": "model",
     "name": "Penguin Guide Core Collection (9th ed., 2008)", "start": "Core collection\nCannonball", "end": "\nCrown\n",
     "hint": "A web page that lists the 200 Core Collection albums of the Penguin Guide to Jazz: artist, title (sometimes over two lines), year (sometimes missing or '?'). Take every one of them."},
    {"id": "ratliff", "family": "mainstream", "source": "ratliff-2002-essential", "parse": "model",
     "name": "Ratliff, NYT Essential Library: Jazz (2002)", "start": "Preface", "end": "ANOTHER 100,",
     "hint": "The table of contents of a book of 100 numbered recordings. Each entry: number, ARTIST in capitals, title, years in brackets, page."},
    {"id": "jazzwise", "family": "mainstream", "source": "jazzwise-2006-shook", "parse": "dash",
     "name": "Jazzwise, The 100 Jazz Albums That Shook the World (2006)"},
    {"id": "ejr", "family": "mainstream", "source": ["harrison-1984-essential", "harrison-1978-modern"], "parse": "ejr",
     "name": "Harrison et al., The Essential Jazz Records vol. 1 (1984) and Modern Jazz: The Essential Records 1945–70 (1978)",
     "hint": "Entry headings of a book of numbered essential jazz LPs. Each block starts with an entry number and the LP title (or 'No. N ARTIST' then the TITLE in capitals), then the label or personnel lines. The artist is the leader or band named in the heading, the title or the personnel line; for an anthology of many bands, use 'Various'. OCR glues words together (CHARLIECHRISTIAN): split them."},
    {"id": "wire", "family": "avant", "source": "wire-1998-fire", "parse": "ranked",
     "name": "The Wire, 100 Records That Set the World on Fire (1998)", "start": "Ze staan op volgorde van release",
     "end": "Aanvulling", "max_rank": 102},
    {"id": "jost", "family": "avant", "source": "jost-1974-freejazz", "parse": "model",
     "name": "Jost, Free Jazz (1974), discographical notes", "start": "DISCOGRAPHICAL NOTES", "end": "INDEX",
     "hint": "A discography by chapter. A performer line, then 'Title (year), label number', then track titles and players. A record with no performer line above it belongs to the performer of the chapter or of the record before it."},
    {"id": "litweiler", "family": "avant", "source": "litweiler-1984-freedom", "parse": "model",
     "name": "Litweiler, The Freedom Principle (1984), selected discography", "start": "These records are essential documents", "end": "\nIndex",
     "hint": "A discography by chapter: 'Artist, Title, label number (year)'. A line that starts with a comma or a dash (———,) repeats the artist of the line before."},
    {"id": "moore", "family": "avant", "source": "moore-1995-topten", "parse": "model",
     "name": "Thurston Moore, Top Ten from the Free Jazz Underground (1995)",
     "hint": "A forum page that reproduces Thurston Moore's list of 14 free jazz LPs, numbered 1 to 14. Take only those 14 numbered entries, not records that forum members name in replies."},
]
FAMILIES = ("mainstream", "avant")

DENY = ["kamasi washington", "thundercat", "robert glasper", "snarky puppy", "badbadnotgood", "gogo penguin", "kenny g",
        "grover washington"]
FUSION_TAGS = {"jazz fusion", "jazz-rock", "jazz rock", "fusion", "jazz-funk", "jazz funk", "smooth jazz", "pop", "pop rock",
               "soft rock", "contemporary r&b", "neo soul", "crossover jazz"}
ELECTRIC_MILES_END = 1975
VOCAL_TAGS = {"vocal jazz", "vocal"}
# Singers whose records MusicBrainz often leaves without a vocal tag.
VOCALISTS = {"billie holiday", "ella fitzgerald", "sarah vaughan", "betty carter", "cassandra wilson", "bessie smith",
             "carmen mcrae", "abbey lincoln", "dinah washington", "anita o day", "nat king cole", "louis jordan",
             "jon hendricks", "lambert hendricks ross", "chet baker sings", "johnny hartman", "helen merrill"}
VOCAL_TOP = 20
PRE_BEBOP_YEAR = 1945
FUSION_FROM = 1966  # fusion and pop tags count from here on; earlier ones are tag noise
PRE_BEBOP_CAP = 8
LEADER_CAP = 4
STYLE_TAGS = ["new orleans jazz", "dixieland", "stride", "swing", "big band", "bebop", "cool jazz", "west coast jazz",
              "hard bop", "third stream", "modal jazz", "post-bop", "soul jazz", "latin jazz", "bossa nova", "free jazz",
              "avant-garde jazz", "spiritual jazz", "free improvisation", "jazz fusion", "vocal jazz", "chamber jazz",
              "contemporary jazz", "experimental", "ecm style jazz"]
# Stored books whose mentions count as literature (step 6 of the brief).
LIT_SOURCES = ["cook-2008-penguin", "gioia-2011-history", "deveaux-2009-jazz", "giddins-1998-visions",
               "schuller-1989-swing", "schuller-1968-early", "wilmer-1977-serious", "jost-1974-freejazz",
               "litweiler-1984-freedom", "ratliff-2002-essential", "harrison-1984-essential", "harrison-1978-modern",
               "baraka-1963-blues"]


# ---------------- small helpers ----------------

def key(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"\b(the|a|an|and|&)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def leader_name(artist: str) -> str:
    """The leader's whole name, without the band words: 'Louis Armstrong and His Hot Five' is 'louis armstrong'."""
    a = re.sub(r"[‘’'\"][^‘’'\"]+[‘’'\"]", " ", artist or "")  # nicknames: Joe 'King' Oliver
    a = re.split(r"\s+(?:and|&|with|featuring|feat\.?|/)\s+|,|/", a, flags=re.I)[0]
    a = re.sub(r"\b(double|trio|quartet|quintet|sextet|septet|octet|orchestra|band|big band|and his.*|& his.*|ensemble|"
               r"group|unit|arkestra|plus \d+)\b.*$", "", a, flags=re.I)
    return " ".join(w for w in key(a).split() if w != "the")


def surname(artist: str) -> str:
    a = re.split(r"\s+(?:and|&|with|featuring|feat\.?|/)\s+|,", artist or "", flags=re.I)[0]
    a = re.sub(r"\b(double|trio|quartet|quintet|sextet|septet|octet|orchestra|band|big band|and his.*|& his.*|ensemble|group|"
               r"unit|arkestra|plus \d+)\b.*$", "", a, flags=re.I).strip()
    words = key(a).split()
    return words[-1] if words else ""


def section(text: str, start: str | None, end: str | None) -> str:
    """The text from `start` to `end`. A run of white space in a marker matches any run of white space."""
    def rx(marker):
        return re.compile(r"\s+".join(re.escape(w) for w in marker.split()) if marker.strip() else re.escape(marker))
    if start:
        m = rx(start).search(text)
        if not m:
            raise SystemExit(f"start marker not found: {start!r}")
        text = text[m.start():]
    if end:
        m = rx(end).search(text, 200)
        if m:
            text = text[:m.start()]
    return text


def stored(source_id: str) -> str:
    t = sources.text_of(source_id)
    if t is None:
        raise SystemExit(f"no stored text for {source_id}: fetch or ingest it first")
    return t


def year_of(s) -> int | None:
    m = re.search(r"(1[89]\d\d|20[0-4]\d)", str(s or ""))
    return int(m.group(1)) if m else None


# ---------------- collect: one parser per list shape ----------------

def parse_triples(text: str) -> list:
    """muzieklijstjes: artist, title (one line or more), year."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()][1:]
    rows, buf = [], []
    for ln in lines:
        if re.fullmatch(r"\d{4}", ln) and len(buf) >= 2:
            rows.append({"artist": buf[0], "title": " ".join(buf[1:]), "year": int(ln), "quote": buf[1]})
            buf = []
        elif ln.startswith("|") or ln in ("Home", "Crown"):
            break
        else:
            buf.append(ln)
    return rows


def parse_ranked(text: str) -> list:
    """muzieklijstjes with ranks: rank, artist, title (one line or more), year. Ranks run 1, 2, 3 ..."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()][1:]
    rows, rank, buf = [], 1, None
    for ln in lines + [str(10**6)]:
        if ln == str(rank) or ln == str(10**6):
            if buf and len(buf) >= 3 and re.fullmatch(r"\d{4}", buf[-1]):
                rows.append({"artist": buf[0], "title": " ".join(buf[1:-1]), "year": int(buf[-1]), "quote": buf[1],
                             "rank": rank - 1})
            buf, rank = [], rank + 1
        elif buf is not None:
            buf.append(ln)
    return rows


def parse_dash(text: str) -> list:
    """listchallenges: 'A - B' then the rank. The page mixes 'artist - title' and 'title - artist'."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    rows, seen = [], set()
    for a, b in zip(lines, lines[1:]):
        if " - " in a and re.fullmatch(r"\d{1,3}", b) and int(b) <= 100 and int(b) not in seen:
            seen.add(int(b))
            left, right = a.split(" - ", 1)
            rows.append({"artist": left, "title": right, "year": None, "quote": a, "rank": int(b), "either": True})
    return sorted(rows, key=lambda r: r["rank"])


MODERN_HEAD = re.compile(r"^\s*N[o0][\.,j:]?\s*[\dlIjOo!]{0,3}\s*[A-Z][A-Z'’ .&/\-]{3,}")


def ejr_blocks(text: str) -> str:
    """The entry blocks of The Essential Jazz Records: a numbered title line over a label line.

    Modern Jazz: The Essential Records (1978) heads each entry 'No. N ARTIST' over the TITLE instead.
    """
    lines = text.splitlines()
    out = []
    for i in range(len(lines) - 1):
        if MODERN_HEAD.match(lines[i]):
            out.append("\n".join(lines[i:i + 4]))
        elif re.match(r"^\s*\d[\d ]{0,4}\s+\S", lines[i]) and re.search(r"\((?:E|A|F|G|J|I|D|H|Sd|Dan|Sw|Au|Can|It|Sp|Neth)\)",
                                                                      lines[i + 1]):
            out.append("\n".join(lines[i:i + 5]))
    return "\n\n".join(out)


PROMPT = """You extract a list of jazz records from a stored text. {hint}

Return JSON only: {{"records": [{{"artist": "...", "title": "...", "year": 1959, "quote": "..."}}]}}

- artist: the leader or group as printed, in normal capitalisation. Resolve a ditto mark to the artist it repeats.
- title: the album or LP title as printed.
- year: the recording year printed with the entry; the first one if there is a span; null if none is printed.
- quote: 3 to 10 words copied exactly from the text, holding the title. Copy OCR errors as they are.
- Only records the text lists as entries. Never add a record that is not in the text.

The text:
---
{chunk}
---"""


def chunks(text: str, size: int = 7000) -> list:
    out, cur = [], ""
    for para in re.split(r"(\n\s*\n)", text):
        if len(cur) + len(para) > size and cur.strip():
            out.append(cur)
            cur = ""
        cur += para
    if cur.strip():
        out.append(cur)
    return out


def extract(chunk: str, hint: str) -> tuple[list, float]:
    from trane.ask import model
    from trane.v2 import provider
    reader = provider.model_of("reader")
    for attempt in range(3):
        try:
            r = provider.chat_for(reader)(reader, [{"role": "user", "content": PROMPT.format(hint=hint, chunk=chunk)}])
            body = r["message"].get("content") or ""
            body = body[body.find("{"): body.rfind("}") + 1]
            return json.loads(body).get("records", []), r["cost"]
        except (model.ModelError, ValueError) as e:
            last = e
            time.sleep(2)
    print(f"  extraction failed on a chunk: {last}", file=sys.stderr)
    return [], 0.0


def parse_model(text: str, hint: str) -> tuple[list, float]:
    parts = chunks(text)
    rows, spent = [], 0.0
    with concurrent.futures.ThreadPoolExecutor(6) as ex:
        for got, cost in ex.map(lambda c: extract(c, hint), parts):
            rows += got
            spent += cost
    return rows, spent


def collect(lst: dict) -> dict:
    srcs = lst["source"] if isinstance(lst["source"], list) else [lst["source"]]
    texts = {s: sources.text_of(s) for s in srcs}
    missing = [s for s, t in texts.items() if t is None]
    texts = {s: t for s, t in texts.items() if t is not None}
    if not texts:
        raise SystemExit(f"{lst['id']}: no stored text ({', '.join(srcs)})")
    rows, spent = [], 0.0
    for sid, full in texts.items():
        text = section(full, lst.get("start"), lst.get("end"))
        if lst["parse"] == "triples":
            got = parse_triples(text)
        elif lst["parse"] == "ranked":
            got = [r for r in parse_ranked(text) if r["rank"] <= lst.get("max_rank", 10**6)]
        elif lst["parse"] == "dash":
            got = parse_dash(text)
        else:
            body = ejr_blocks(text) if lst["parse"] == "ejr" else text
            got, cost = parse_model(body, lst.get("hint", ""))
            spent += cost
        for r in got:
            r["source"] = sid
        rows += got
    kept, dropped, seen = [], [], set()
    for r in rows:
        if not r.get("title") or not r.get("quote"):
            dropped.append(r)
            continue
        if sources.find(r["quote"], texts[r["source"]]) is None:
            dropped.append(r)
            continue
        r["year"] = year_of(r.get("year"))
        k = (key(r.get("artist", "")), key(r["title"]))
        if k in seen:
            continue
        seen.add(k)
        kept.append(r)
    out = {"id": lst["id"], "name": lst["name"], "family": lst["family"], "sources": list(texts), "missing": missing,
           "rows": kept, "dropped": dropped, "cost_usd": round(spent, 4)}
    LISTS_DIR.mkdir(parents=True, exist_ok=True)
    (LISTS_DIR / f"{lst['id']}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


# ---------------- resolve: MusicBrainz release groups ----------------

_last = 0.0


def mb_get(path: str, params: dict) -> dict:
    global _last
    url = MB + path + "?" + urllib.parse.urlencode(params | {"fmt": "json"})
    for attempt in range(40):
        wait = _last + 1.2 - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:
            # 503 = rate limit. The home line is behind carrier-grade NAT, so other users' requests count against
            # this IP and about half of all requests get a 503 at any pace. Short, patient retries get through.
            last = e
            time.sleep(min(10, 2 + attempt * 0.5))
    raise RuntimeError(f"MusicBrainz failed: {last}")


def load_cache() -> dict:
    return json.loads(MB_CACHE.read_text()) if MB_CACHE.exists() else {"search": {}, "group": {}}


def save_cache(c: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = MB_CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, ensure_ascii=False))
    tmp.replace(MB_CACHE)


def _clean_title(t: str) -> str:
    t = re.sub(r"\((?:\d{4}[^)]*|[^)]*(?:recordings|sessions|vol\.?[^)]*))\)", " ", t, flags=re.I)
    return re.sub(r"\s+", " ", t.replace('"', "").replace("“", "").replace("”", "")).strip(" ,.-")


def _score_hit(g: dict, artist: str, title: str) -> int:
    s = int(g.get("score", 0))
    credit = " ".join(c.get("name", "") + " " + c.get("artist", {}).get("name", "") for c in g.get("artist-credit", []))
    if artist and surname(artist) and surname(artist) not in key(credit):
        s -= 40
    if key(_clean_title(title)) != key(g.get("title", "")):
        s -= 10
    return s


def search(artist: str, title: str, cache: dict) -> dict | None:
    """The best release group for (artist, title), or None."""
    artist = re.sub(r"\s*\([^)]*\)", "", artist or "").strip()
    ck = f"{key(artist)}|{key(title)}"
    if ck in cache["search"]:
        return cache["search"][ck]
    t = _clean_title(title)
    best = None
    queries = []
    if artist and key(artist) not in ("various", "various artists"):
        queries.append(f'releasegroup:"{t}" AND artist:"{artist}"')
        queries.append(f'releasegroup:({t}) AND artist:({surname(artist) or artist})')
    queries.append(f'releasegroup:"{t}"')
    for q in queries:
        hits = mb_get("release-group/", {"query": q, "limit": 8}).get("release-groups", [])
        scored = sorted(((_score_hit(g, artist, title), g) for g in hits), key=lambda x: -x[0])
        if scored and scored[0][0] >= 80:
            g = scored[0][1]
            best = {"id": g["id"], "title": g.get("title"), "artist": "".join(
                c.get("name", "") + c.get("joinphrase", "") for c in g.get("artist-credit", [])),
                "date": g.get("first-release-date", ""), "type": g.get("primary-type"),
                "secondary": g.get("secondary-types", []), "score": scored[0][0]}
            break
    cache["search"][ck] = best
    return best


_fetched = {"n": 0}


def group(mbid: str, cache: dict) -> dict:
    if mbid not in cache["group"]:
        g = mb_get(f"release-group/{mbid}", {"inc": "tags genres artist-credits"})
        _fetched["n"] += 1
        if _fetched["n"] % 10 == 0:
            save_cache(cache)
            print(f"  groups: {_fetched['n']} fetched", file=sys.stderr, flush=True)
        cache["group"][mbid] = {
            "tags": sorted({t["name"].lower() for t in g.get("tags", []) if t.get("count", 0) > 0}
                           | {t["name"].lower() for t in g.get("genres", [])}),
            "leader": (g.get("artist-credit") or [{}])[0].get("artist", {}).get("name", ""),
            "leader_id": (g.get("artist-credit") or [{}])[0].get("artist", {}).get("id", ""),
        }
    return cache["group"][mbid]


def resolve_rows(rows: list, cache: dict, label: str) -> int:
    n = 0
    for i, r in enumerate(rows):
        if pre_bebop(r):
            r["mb"] = None
            continue
        hit = search(r.get("artist", ""), r["title"], cache)
        if hit is None and r.get("either"):
            hit = search(r["title"], r.get("artist", ""), cache)
            if hit:
                r["artist"], r["title"] = r["title"], r["artist"]
        r["mb"] = hit
        n += hit is not None
        if i % 10 == 9:
            save_cache(cache)
            print(f"  {label}: {i + 1}/{len(rows)}", file=sys.stderr)
    save_cache(cache)
    return n


def resolve() -> None:
    cache = load_cache()
    for lst in LISTS:
        p = LISTS_DIR / f"{lst['id']}.json"
        if not p.exists():
            print(f"{lst['id']}: not collected", file=sys.stderr)
            continue
        data = json.loads(p.read_text())
        n = resolve_rows(data["rows"], cache, lst["id"])
        p.write_text(json.dumps(data, indent=1, ensure_ascii=False))
        print(f"{lst['id']}: {n}/{len(data['rows'])} rows resolved")
    held = held_records()
    n = resolve_rows(held, cache, "held")
    (DATA / "held.json").write_text(json.dumps(held, indent=1, ensure_ascii=False))
    print(f"held: {n}/{len(held)} resolved")


def held_records() -> list:
    """The records the app holds today, as rows. An `mbid` in records.yaml pins the release group."""
    out = []
    for r in content.load_records():
        row = {"id": r["id"], "artist": r["artist"], "title": str(r["title"]), "year": r.get("year"), "match": r["match"]}
        if r.get("mbid"):
            row["pin"] = r["mbid"]
        out.append(row)
    return out


# ---------------- count ----------------

def pre_bebop(row: dict) -> bool:
    """Made before 1945: by its year, by a year span in its title, or because it comes from the pre-bebop volume."""
    if row.get("source") == "harrison-1984-essential":
        return True
    # A span in the title ("1944-1948") dates the record by its last year: Parker's Savoy and Dial sides are bebop.
    spans = [int(x) for x in re.findall(r"\b(19\d\d)\b", row.get("title", ""))]
    year = max(spans) if spans else row.get("year")
    return bool(year) and year < PRE_BEBOP_YEAR


def record_key(row: dict) -> str:
    """A release group id; else surname and title.

    A record made before 1945 is a compilation of 78s: every list picks another reissue. It counts by its leader
    (`pre:<surname>`), and Marco picks the reissue at the table.
    """
    if row.get("pre") or pre_bebop(row):
        return f"pre:{leader_name(row.get('artist', ''))}"
    if row.get("pin"):
        return row["pin"]
    if row.get("mb"):
        return row["mb"]["id"]
    return f"x:{surname(row.get('artist', ''))}|{key(_clean_title(row['title']))}"


BOX_WORDS = {"complete", "sessions", "session", "recordings", "recording", "more", "vol", "volume", "vols", "edition",
             "deluxe", "master", "takes", "original", "legendary", "expanded", "remastered", "plus", "box", "set", "cd",
             "lp", "studio", "years", "of", "in"}


def box_key(artist: str, title: str) -> str:
    """Surname plus the title without box-set words and numbers: 'The Complete In a Silent Way Sessions' meets 'In a
    Silent Way'. 'Ornette on Tenor' stays apart from 'Ornette!', because 'on' and 'tenor' are not box words."""
    words = [w for w in key(_clean_title(title)).split() if w not in BOX_WORDS and not w.isdigit()]
    return f"{surname(artist)}|{' '.join(words)}" if words else ""


def merge_boxes(recs: dict) -> dict:
    """Join the records whose box_key is the same: a box set and the album it holds count as one record."""
    groups: dict = {}
    for k, rec in recs.items():
        if k.startswith("pre:"):
            continue
        base = rec.get("held_row") or rec["rows"][0]
        bk = box_key(base.get("artist", ""), base["title"])
        if bk:
            groups.setdefault(bk, []).append(k)
    for keys in groups.values():
        if len(keys) < 2:
            continue
        # The held record, else the one with the most lists, absorbs the others.
        keys.sort(key=lambda k: (-bool(recs[k].get("held")), -len(recs[k]["lists"])))
        head = recs[keys[0]]
        for k in keys[1:]:
            other = recs.pop(k)
            head["rows"] += other["rows"]
            head["lists"] += [l for l in other["lists"] if l not in head["lists"]]
            if other.get("held") and not head.get("held"):
                head["held"], head["held_row"] = other["held"], other["held_row"]
    return recs


def literature(artist: str, title: str, texts: dict) -> int:
    """How many stored books name both the title and the artist's surname."""
    t, s = key(_clean_title(title)), surname(artist)
    if len(t) < 4 or not s:
        return 0
    return sum(1 for hay in texts.values() if t in hay and s in hay)


def in_library(artist: str, title: str, folders: list) -> str | None:
    s = surname(artist)
    words = [w for w in key(_clean_title(title)).split() if len(w) > 2][:3]
    if not s or not words:
        return None
    for f in folders:
        k = key(f.replace("__", " ").replace("_", " "))
        if s in k and all(w in k for w in words):
            return f
    return None


def count() -> dict:
    cache = load_cache()
    lists = {lst["id"]: json.loads((LISTS_DIR / f"{lst['id']}.json").read_text())
             for lst in LISTS if (LISTS_DIR / f"{lst['id']}.json").exists()}
    held = json.loads((DATA / "held.json").read_text())
    per_family = {f: sum(1 for d in lists.values() if d["family"] == f) for f in FAMILIES}
    weight = {f: (len(lists) / len(FAMILIES)) / per_family[f] if per_family[f] else 0 for f in FAMILIES}
    recs: dict = {}
    # Wire's records from before 1945 are blues and gospel 78s, not jazz.
    for d in lists.values():
        if d["family"] == "avant":
            d["rows"] = [r for r in d["rows"] if not (r.get("source", "").startswith("wire") and pre_bebop(r))]
    # A later compilation of a pre-bebop leader's 78s (Hot Fives on a 2006 box) joins that leader.
    pre_leaders = {leader_name(r.get("artist", "")) for d in lists.values() for r in d["rows"] if pre_bebop(r)}
    pre_leaders |= {leader_name(h.get("artist", "")) for h in held if pre_bebop(h)}
    pre_leaders.discard("")
    for d in lists.values():
        for r in d["rows"]:
            mb = r.get("mb") or {}
            if leader_name(r.get("artist", "")) in pre_leaders and (not mb or "Compilation" in mb.get("secondary", [])):
                r["pre"] = True
    for lid, d in lists.items():
        for row in d["rows"]:
            k = record_key(row)
            rec = recs.setdefault(k, {"key": k, "rows": [], "lists": []})
            rec["rows"].append(row | {"list": lid})
            if lid not in rec["lists"]:
                rec["lists"].append(lid)
    for h in held:
        k = record_key(h)
        rec = recs.setdefault(k, {"key": k, "rows": [], "lists": []})
        rec["held"] = h["id"]
        rec["held_row"] = h
    recs = merge_boxes(recs)
    folders = content.music_folders()
    lit_texts = {s: key(sources.text_of(s) or "") for s in LIT_SOURCES if sources.text_of(s)}
    for rec in recs.values():
        base = rec.get("held_row") or rec["rows"][0]
        mb = base.get("mb") or (None if rec["key"].startswith("pre:") else
                                next((r.get("mb") for r in rec["rows"] if r.get("mb")), None))
        gid = (rec.get("held_row") or {}).get("pin") or (mb or {}).get("id")
        g = group(gid, cache) if gid and (rec["lists"] or rec.get("held")) and len(rec["lists"]) + bool(rec.get("held")) >= 2 else None
        rec["artist"] = (mb or {}).get("artist") or base.get("artist", "")
        rec["title"] = (mb or {}).get("title") or base["title"]
        rec["mbid"] = (mb or {}).get("id") or base.get("pin")
        if rec.get("held_row"):
            # A held record keeps the app's own name and year, and its pin wins over the search: the search
            # took Al Hirt's Carnegie Hall for Jazz at Massey Hall.
            h = rec["held_row"]
            rec["artist"], rec["title"] = h["artist"], h["title"]
            rec["mbid"] = h.get("pin") or rec["mbid"]
        years = [y for y in [base.get("year")] + [r.get("year") for r in rec["rows"]] if y]
        rec["year"] = min(years) if years else year_of((mb or {}).get("date"))
        if (rec.get("held_row") or {}).get("year"):
            rec["year"] = rec["held_row"]["year"]
        rec["tags"] = (g or {}).get("tags", [])
        rec["leader"] = (g or {}).get("leader") or rec["artist"]
        rec["score"] = round(sum(weight[lists[l]["family"]] for l in rec["lists"]), 2)
        rec["families"] = sorted({lists[l]["family"] for l in rec["lists"]})
        rec["style"] = next((s for s in STYLE_TAGS if s in rec["tags"]), "")
        rec["vocal"] = bool(VOCAL_TAGS & set(rec["tags"])) or leader_name(rec["artist"]) in VOCALISTS
        rec["library"] = None
        if rec.get("held_row"):
            rec["library"] = content.record_folder({"match": rec["held_row"]["match"]}, folders)
        rec["library"] = rec["library"] or in_library(rec["artist"], rec["title"], folders)
        rec["lit"] = literature(rec["artist"], rec["title"], lit_texts) if (rec["lists"] and len(rec["lists"]) >= 2) or rec.get("held") else None
        rec["drop"] = drop_reason(rec)
        rec.pop("held_row", None)
    ranked = sorted(recs.values(), key=lambda r: (-bool(r.get("held")), -r["score"], -(r["lit"] or 0), r["year"] or 9999))
    apply_caps(ranked)
    overlap = list_overlap(lists, recs)
    out = {"lists": {l: {"name": d["name"], "family": d["family"], "rows": len(d["rows"]), "missing": d["missing"]}
                     for l, d in lists.items()},
           "weight": weight, "overlap": overlap, "records": ranked}
    COUNT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    save_cache(cache)
    return out


def drop_reason(rec: dict) -> str:
    if rec.get("held"):
        return ""
    name = key(rec["artist"])
    if any(key(d) in name for d in DENY):
        return "deny list"
    fusion = FUSION_TAGS & set(rec["tags"])
    if fusion and (rec["year"] or 9999) >= FUSION_FROM:
        if "miles davis" in key(rec["leader"]) and (rec["year"] or 9999) <= ELECTRIC_MILES_END:
            return ""
        return "fusion/pop: " + ", ".join(sorted(fusion))
    return ""


def apply_caps(ranked: list) -> None:
    """Mark, in rank order, what the caps keep out. The held records always stay and count toward the caps."""
    leaders: dict = {}
    pre = 0
    for r in ranked:
        if r.get("held"):
            lk = leader_name(r["leader"])
            leaders[lk] = leaders.get(lk, 0) + 1
            pre += r["key"].startswith("pre:")
    rank = 0
    for r in ranked:
        r["cap"] = ""
        if r.get("held") or r["drop"]:
            continue
        rank += 1
        r["rank"] = rank
        lk = leader_name(r["leader"])
        if r["vocal"] and rank > VOCAL_TOP:
            r["cap"] = "vocal outside the top 20"
        elif leaders.get(lk, 0) >= LEADER_CAP:
            r["cap"] = f"leader cap ({r['leader']})"
        elif r["key"].startswith("pre:") and pre >= PRE_BEBOP_CAP:
            r["cap"] = "pre-bebop cap"
        else:
            leaders[lk] = leaders.get(lk, 0) + 1
            pre += r["key"].startswith("pre:")


def list_overlap(lists: dict, recs: dict) -> list:
    sets = {l: {r["key"] for r in recs.values() if l in r["lists"]} for l in lists}
    out = []
    ids = list(sets)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            inter = len(sets[a] & sets[b])
            small = min(len(sets[a]), len(sets[b])) or 1
            out.append({"a": a, "b": b, "shared": inter, "share_of_smaller": round(inter / small, 2)})
    return sorted(out, key=lambda o: -o["share_of_smaller"])


# ---------------- table ----------------

def table(top: int) -> str:
    d = json.loads(COUNT.read_text())
    recs = d["records"]
    held = [r for r in recs if r.get("held")]
    open_ = [r for r in recs if not r.get("held") and not r["drop"] and not r["cap"] and r["lists"]]
    capped = [r for r in recs if not r.get("held") and (r["drop"] or r["cap"]) and r["score"] >= 2]
    short = {l: l for l in d["lists"]}
    lines = [f"Lists: " + "; ".join(f"`{l}` {v['name']} ({v['rows']} rows)" for l, v in d["lists"].items()),
             "", "Copy pairs (share of the smaller list): " + ", ".join(
                 f"{o['a']}–{o['b']} {o['share_of_smaller']:.0%}" for o in d["overlap"][:5]), ""]

    def row(i, r):
        lib = "yes" if r["library"] else "no"
        lit = "thin" if (r["lit"] or 0) <= 1 else str(r["lit"])
        mark = r["drop"] or r["cap"]
        return (f"| {i} | {r['artist']} | {r['title']} | {r['year'] or '?'} | {r['score']:g} | "
                f"{' '.join(short[l] for l in r['lists'])} | {r['style'] or '–'} | {lit} | {lib} | {mark} |")

    head = "| # | Artist | Title | Year | Count | Lists | Style | Lit | Audio | Mark |\n|---|---|---|---|---|---|---|---|---|---|"
    lines += [f"**Held today ({len(held)})**", "", head] + [row(i + 1, r) for i, r in enumerate(held)]
    lines += ["", f"**Candidates (top {top} of {len(open_)})**", "", head] + [row(i + 1, r) for i, r in enumerate(open_[:top])]
    lines += ["", f"**Kept out by a rule (count ≥ 2)**", "", head] + [row(i + 1, r) for i, r in enumerate(capped)]
    return "\n".join(lines)


# ---------------- write ----------------

def write() -> None:
    """content/canon.yaml and the wanted list from Marco's picks (content/canon-picks.yaml: keys of count.json, overrides, and by-hand rows)."""
    d = json.loads(COUNT.read_text())
    by_key = {r["key"]: r for r in d["records"]}
    picks = yaml.safe_load(PICKS.read_text())
    out, wanted = [], []
    for p in picks:
        if isinstance(p, str):
            p = {"key": p}
        if "key" in p:
            # A counted record. Overrides name the reissue of a pre-bebop record; `also` joins the lists of other keys.
            r = by_key[p["key"]]
            lists = list(r["lists"])
            for k in p.get("also", []):
                lists += [l for l in by_key[k]["lists"] if l not in lists]
            entry = {"id": r.get("held") or content.slug(p.get("title", r["title"])),
                     "artist": p.get("artist", r["artist"]), "title": p.get("title", r["title"]),
                     "year": p.get("year", r["year"]), "mbid": p.get("mbid", r["mbid"]), "lists": lists,
                     "by_hand": False}
            if r.get("held"):
                entry["held"] = True
            lib = r["library"] or in_library(entry["artist"], entry["title"], content.music_folders())
        else:
            entry = {"id": p.get("id") or content.slug(p["title"]), "artist": p["artist"], "title": p["title"],
                     "year": p["year"], "mbid": p.get("mbid"), "lists": [], "by_hand": True}
            lib = in_library(p["artist"], p["title"], content.music_folders())
        out.append(entry)
        if not lib:
            wanted.append(f"{entry['artist']} - {entry['title']}\t{entry['mbid'] or ''}")
    ids = [e["id"] for e in out]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise SystemExit(f"duplicate ids: {sorted(dup)}")
    head = ("# The canon of the new trane (trane-a88): 100 records counted from eight published lists.\n"
            "# `lists` names the lists that hold the record (trane/canon.py, LISTS). `by_hand`: added by Marco, in no list.\n"
            "# `held`: a record the legacy app already holds. Built by `uv run python -m trane.canon write`.\n")
    CANON.write_text(head + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=120))
    WANTED.write_text("# Canon records with no audio in the library, in kay's form: `Artist - Album<TAB>release group id`.\n"
                      + "\n".join(wanted) + "\n")
    print(f"{CANON}: {len(out)} records; {WANTED}: {len(wanted)} wanted")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="trane.canon", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("collect")
    p.add_argument("lists", nargs="*")
    sub.add_parser("resolve")
    sub.add_parser("count")
    p = sub.add_parser("table")
    p.add_argument("--top", type=int, default=150)
    sub.add_parser("write")
    a = ap.parse_args(argv)
    if a.cmd == "collect":
        todo = [l for l in LISTS if not a.lists or l["id"] in a.lists]
        for lst in todo:
            d = collect(lst)
            miss = f"; missing {d['missing']}" if d["missing"] else ""
            print(f"{d['id']}: {len(d['rows'])} rows, {len(d['dropped'])} dropped, {d['cost_usd']} USD{miss}")
    elif a.cmd == "resolve":
        resolve()
    elif a.cmd == "count":
        d = count()
        print(f"{len(d['records'])} records counted")
    elif a.cmd == "table":
        print(table(a.top))
    elif a.cmd == "write":
        write()


if __name__ == "__main__":
    main()
