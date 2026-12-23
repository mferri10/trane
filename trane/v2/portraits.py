"""The people of the Players page and their portraits (trane-a112).

`uv run python -m trane.v2.portraits fetch [--only TAG …] [--again]` finds the portrait of every person on the wall and
keeps the file under `data/portraits/<slug>.jpg`, with its record in `data/portraits/index.json`. It may run again: it
asks for the missing ones only. `… show` prints who stands on the wall and who has no portrait.

**By id, never by name.** A search by the name "Don Cherry" gave a hockey commentator. The way is: the MusicBrainz id
of the tag → the Wikidata item that states this id (property P434) → its image (P18) → the file on Wikimedia Commons,
with its author and its licence. One request to Wikidata answers for everybody. MusicBrainz is asked only for a person
that Wikidata does not know by the id: its artist page may still name the item.

`trane/v2/portraits.yaml` holds what a hand chose: another Commons file of the same person, and the crop.

No request carries a name, an address or an account.
"""

import argparse
import collections
import datetime
import functools
import hashlib
import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml
from PIL import Image, ImageOps

from trane import content
from trane.v2 import musicbrainz, store, tags

FOLDER = content.ROOT / "data" / "portraits"
INDEX = "index.json"
PICKS = Path(__file__).with_name("portraits.yaml")
AGENT = "trane/0.2 (python-urllib)"
WIKIDATA = "https://query.wikidata.org/sparql"
COMMONS = "https://commons.wikimedia.org/w/api.php"
THUMBS = (1280, 960, 500, 330, 250)     # widths that Commons keeps ready; it refuses originals much sooner
BATCH = 40          # files per question to Commons (its limit is 50)
PAUSE = 3.0         # seconds between two pictures: Commons answers HTTP 429 to a faster hand
TRIES = 3
RATIO = 4 / 5       # a tile: width by height
HIGH = 0.22         # where a crop with no hand stands: the face is in the upper part of a photograph
WIDTHS = (240, 560)
QUALITY = 80


# ---------------------------------------------------------------- who stands on the wall

# A role that plays nothing.
NO_PLAY = re.compile(r"^(engineer|recording|liner notes|mastering|artwork|photography|design|art direction|graphic design|"
                     r"transfer|remixer|mixer|illustration|booklet editor|compiler|producer|arranger|conductor)\b", re.I)
# A credit that names no instrument.
VAGUE = {"leader", "performer", "performing orchestra", "other instruments", "woodwind", "brass", "membranophone", "horn"}
# The four families are the four stems; the first that matches wins.
FAMILIES = (
    ("bass", re.compile(r"^(double |electric |acoustic )?bass( guitar)?$")),
    ("horn", re.compile(r"sax|clarinet|cornet|trumpet|flute|flugelhorn|trombone|horn|oboe|tuba|bassoon|piccolo|conch|whistle")),
    ("piano", re.compile(r"piano$|organ|keyboard|celest|vibraphone|harmonium|harpsichord|synth")),
    ("drums", re.compile(r"drum|percussion|cymbal|conga|bongo|timpani|gong|djembe|dunun|shekere|tom-tom|wood block|tambourine")),
)


def instruments(role: str) -> list:
    """The instruments a credit names, in its order. The legacy credits are sentences: "bass clarinet (Spiritual)",
    "piano; celeste on Pannonica", "trombone; Johnny Dodds — clarinet" (the last part is another person)."""
    out = []
    for part in re.split(r"[,;]", re.sub(r"\([^()]*\)", "", role)):
        if "—" in part:
            break
        name = re.split(r" (?:on|all but|not on) ", part)[0].strip()
        if name and name.lower() not in VAGUE and not NO_PLAY.match(name) and name not in out:
            out.append(name)
    return out


def family(instrument: str) -> str:
    return next((k for k, rx in FAMILIES if rx.search(instrument)), "other")


def plays(role: str) -> bool:
    """The credit puts a player on the record. "leader" alone says who leads, and a band can."""
    return role.strip().lower() != "leader" and not NO_PLAY.match(role.strip())


def sort_name(name: str, band: bool) -> str:
    """What A to Z reads: the last word of a person's name, the whole name of a band."""
    inner = re.search(r"\[(.+)\]", name)
    name = musicbrainz.norm(inner.group(1) if inner else name)
    if band:
        return re.sub(r"^the ", "", name)
    words = re.sub(r" (jr|sr|ii|iii)$", "", name).split()
    return " ".join(words[-1:] + words[:-1])


def wall(conn) -> list:
    """Who stands on the Players page: `{tag, name, mbid, band, instrument, family, records}`, the records by year.

    The type rule of the panels (`tags.by_rule`) admits a leader and a person on two records. Of those the wall takes
    who plays: a producer or an engineer has a pane and no tile (pre-brief q2). A band is a leader with no credit but
    "leader". A band named after a player of its record gives its lead to that player; another band gets a tile (q1).
    """
    rows = collections.defaultdict(list)
    for c in conn.execute("SELECT c.tag, c.record, c.role, t.name, t.mbid FROM credits c JOIN tags t ON t.id = c.tag "
                          "WHERE t.type = 'person' ORDER BY c.rowid"):
        rows[c["tag"]].append(dict(c))
    year = {r["id"]: (r["year"] or 9999, r["id"]) for r in conn.execute("SELECT id, year FROM records")}
    on = {t: {c["record"] for c in cs if c["role"] == "leader" or plays(c["role"])} for t, cs in rows.items()}
    leads = {t for t, cs in rows.items() if any(c["role"] == "leader" for c in cs)}
    bands = {t for t in leads if all(c["role"] == "leader" for c in rows[t])}
    playing = {t for t in on if on[t] and t not in bands}
    named = set()   # the bands that a player's name stands in, and those players
    for b in bands:
        words = f" {musicbrainz.norm(rows[b][0]['name'])} "
        for t in playing:
            name = musicbrainz.norm(rows[t][0]["name"])
            if name and f" {name} " in words and on[t] & on[b]:
                named |= {b, t}
    rule = set(tags.by_rule(conn))
    out = []
    for t, cs in rows.items():
        band = t in bands
        stands = t not in named if band else t in named or (t in playing and t in rule and (t in leads or len(on[t]) >= 2))
        if not stands:
            continue
        seen = [(name, c["record"]) for c in cs for name in instruments(c["role"])]
        if any(name == "double bass" for name, _ in seen):      # one instrument under two names
            seen = [("double bass" if name == "bass" else name, r) for name, r in seen]
        # On the most records; then named by the most credits; then named first.
        names = [name for name, _ in seen]
        main = min(names, key=lambda k: (-len({r for name, r in seen if name == k}), -names.count(k), names.index(k))) if names else ""
        out.append({"tag": t, "name": cs[0]["name"], "mbid": cs[0]["mbid"] or "", "band": band, "instrument": main,
                    "family": family(main) if main else "other", "sort": sort_name(cs[0]["name"], band),
                    "records": sorted(on[t], key=year.get)})
    return sorted(out, key=lambda p: (-len(p["records"]), p["sort"]))


# ---------------------------------------------------------------- the fetch

def slug(tag: str) -> str:
    return tag.split(":", 1)[1]


def index(folder: Path | None = None) -> dict:
    """tag → `{file, page, author, licence, licence_url, item, day}` of each portrait on the disk."""
    folder = folder or FOLDER
    try:
        got = json.loads((folder / INDEX).read_text())
    except (OSError, ValueError):
        return {}
    return {t: r for t, r in got.items() if (folder / f"{slug(t)}.jpg").is_file()}


def picks(path: Path | None = None) -> dict:
    """tag → `{file, crop}`: what a hand chose. `crop` is `[left, top, width]` as shares of the picture."""
    try:
        return yaml.safe_load((path or PICKS).read_text()) or {}
    except OSError:
        return {}


def _open(url: str, data: dict | None = None) -> bytes:
    """One answer. A refusal for too many requests waits and tries again, as long as the server says."""
    body = urllib.parse.urlencode(data).encode() if data else None
    for attempt in range(TRIES):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body, headers={"User-Agent": AGENT}), timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 502, 503, 504) or attempt == TRIES - 1:
                raise
            after = e.headers.get("Retry-After") or ""
            time.sleep(min(int(after), 60) if after.isdigit() else 10 * (attempt + 1))
    raise AssertionError("unreachable")


def _json(url: str, data: dict) -> dict:
    return json.loads(_open(url, data))


def _file_of(url: str) -> str:
    return urllib.parse.unquote(url.rsplit("/", 1)[1]).replace("_", " ")


def _images(prop: str, values: list) -> tuple[dict, dict]:
    """Ask Wikidata: value of `prop` → its item, and → the name of its image file. Of several images the first by name,
    so that two runs agree."""
    if prop == "wdt:P434":
        what = "VALUES ?v { %s } ?item wdt:P434 ?v ." % " ".join(json.dumps(v) for v in values)
    else:
        what = "VALUES ?item { %s } BIND(STRAFTER(STR(?item), 'entity/') AS ?v)" % " ".join(f"wd:{v}" for v in values)
    data = _json(WIKIDATA, {"format": "json", "query": f"SELECT ?v ?item ?img WHERE {{ {what} OPTIONAL {{ ?item wdt:P18 ?img }} }}"})
    item, files = {}, collections.defaultdict(set)
    for b in data["results"]["bindings"]:
        item[b["v"]["value"]] = b["item"]["value"].rsplit("/", 1)[1]
        if "img" in b:
            files[b["v"]["value"]].add(_file_of(b["img"]["value"]))
    return item, {v: min(fs) for v, fs in files.items()}


def _item_from_musicbrainz(mbid: str) -> str | None:
    """The Wikidata item that the MusicBrainz page of an artist links to. None: no link, or no answer today."""
    try:
        data = musicbrainz.get(f"artist/{mbid}", {"inc": "url-rels"}, agent=AGENT, tries=2) or {}
    except musicbrainz.Unavailable:
        return None
    for r in data.get("relations", []):
        m = re.search(r"wikidata\.org/wiki/(Q\d+)", (r.get("url") or {}).get("resource", ""))
        if m:
            return m.group(1)
    return None


def _plain(s: str | None, most: int = 90) -> str:
    """The text of a field that Commons gives as HTML, on one line."""
    s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()
    s = re.sub(r"^(Unknown author)\s*Unknown author$", r"\1", s)
    return s if len(s) <= most else s[:most].rsplit(" ", 1)[0] + "…"


def _about(files: list) -> dict:
    """Commons file name → `{url, page, author, licence, licence_url}`. The url is the widest ready picture that is
    narrower than the file. A name that Commons does not know is absent."""
    def ask(names: list, **more):
        for i in range(0, len(names), BATCH):
            q = _json(COMMONS, {"action": "query", "format": "json", "prop": "imageinfo", **more,
                                "titles": "|".join(f"File:{f}" for f in names[i:i + BATCH])})["query"]
            for page in q["pages"].values():
                for info in page.get("imageinfo") or []:
                    yield page["title"].split(":", 1)[1], info

    out, by_width = {}, collections.defaultdict(list)
    for name, info in ask(files, iiprop="url|size|extmetadata"):
        m = {k: v.get("value") for k, v in (info.get("extmetadata") or {}).items()}
        out[name] = {"url": info["url"], "page": info["descriptionurl"], "author": _plain(m.get("Artist")),
                     "licence": _plain(m.get("LicenseShortName")), "licence_url": m.get("LicenseUrl") or ""}
        width = next((w for w in THUMBS if w < info["width"]), None)
        if width:
            by_width[width].append(name)
    for width, names in by_width.items():
        for name, info in ask(names, iiprop="url", iiurlwidth=width):
            out[name]["url"] = info.get("thumburl") or info["url"]
    return out


def _jpeg(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data)) as im:
        im = ImageOps.exif_transpose(im)
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=92)
        return buf.getvalue()


def _write(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.rename(path)


def fetch(people: list, folder: Path | None = None, again: bool = False, echo=print) -> dict:
    """Fetch the portrait of each of `people` (rows of `wall`) that has none, or whose file a hand has changed. Returns
    `{new, none, failed}`: lists of tags. One picture that fails leaves the others; the next run asks for it again."""
    folder = folder or FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    have, chosen = index(folder), picks()
    pick = lambda p: (chosen.get(p["tag"]) or {}).get("file")  # noqa: E731
    want = [p for p in people if again or p["tag"] not in have or (pick(p) and pick(p) != have[p["tag"]]["file"])]
    file = {p["tag"]: pick(p) for p in want if pick(p)}
    ask = {p["mbid"]: p["tag"] for p in want if p["mbid"] and p["tag"] not in file}
    item: dict = {}
    if ask:
        items, files = _images("wdt:P434", sorted(ask))
        item = {ask[m]: q for m, q in items.items()}
        file |= {ask[m]: f for m, f in files.items()}
        linked = {q: ask[m] for m in sorted(set(ask) - set(items)) if (q := _item_from_musicbrainz(m))}
        if linked:
            _, files = _images("item", sorted(linked))
            item |= {t: q for q, t in linked.items()}
            file |= {linked[q]: f for q, f in files.items()}
    about = _about(sorted(set(file.values()))) if file else {}
    out: dict = {"new": [], "none": [p["tag"] for p in want if p["tag"] not in file], "failed": []}
    for n, (tag, f) in enumerate(sorted(file.items())):
        a = about.get(f)
        try:
            if a is None:
                raise ValueError(f"Commons has no file {f!r}")
            if n:
                time.sleep(PAUSE)
            _write(folder / f"{slug(tag)}.jpg", _jpeg(_open(a["url"])))
        except (OSError, ValueError) as e:   # a refusal of the server, a broken picture
            echo(f"{tag}: {e}")
            out["failed"].append(tag)
            continue
        have[tag] = {"file": f, **{k: a[k] for k in ("page", "author", "licence", "licence_url")}, "item": item.get(tag, ""),
                     "day": datetime.date.today().isoformat()}
        _write(folder / INDEX, json.dumps(have, indent=1, ensure_ascii=False, sort_keys=True).encode())
        out["new"].append(tag)
    return out


def fetch_missing(db: Path | None = None, echo=print) -> dict:
    """The fetch for everybody on the wall of the store."""
    conn = store.reader(db)
    try:
        people = wall(conn)
    finally:
        conn.close()
    return fetch(people, echo=echo)


# ---------------------------------------------------------------- the pictures of the bundle

def box(size: tuple, crop: list | None = None) -> tuple:
    """The part of a picture that a tile shows, in pixels: `crop` of a hand, else the widest part in the middle, near
    the top. It has the ratio of a tile and never leaves the picture."""
    w, h = size
    cw = min(w * (crop[2] if crop else 1), h * RATIO, w)
    ch = cw / RATIO
    left = crop[0] * w if crop else (w - cw) / 2
    top = crop[1] * h if crop else (h - ch) * HIGH
    left, top = max(0, min(left, w - cw)), max(0, min(top, h - ch))
    return tuple(round(v) for v in (left, top, left + cw, top + ch))


@functools.cache
def _digest(path: Path, stamp: int, crop: str) -> str:
    return hashlib.sha1(path.read_bytes() + crop.encode()).hexdigest()[:8]


def write(tmp: Path, current: Path, tags_: list) -> tuple[dict, dict]:
    """The portrait files of the bundle, as the covers: `{tag: {"240": path, "560": path, page, author, licence,
    licence_url}}` and `{path: bytes}`. The name carries a hash of the picture and its crop, so a portrait of the
    present bundle is linked into the new one and never encoded twice."""
    out, files = {}, {}
    have, chosen = index(), picks()
    for tag in tags_:
        if tag not in have:
            continue
        src, crop = FOLDER / f"{slug(tag)}.jpg", (chosen.get(tag) or {}).get("crop")
        digest = _digest(src, src.stat().st_mtime_ns, json.dumps(crop))
        names = {w: f"portrait/{slug(tag)}-{w}.{digest}.webp" for w in WIDTHS}
        try:
            cut = None
            for w, name in names.items():
                (tmp / name).parent.mkdir(parents=True, exist_ok=True)
                if (current / name).is_file():
                    os.link(current / name, tmp / name)
                    continue
                if cut is None:
                    with Image.open(src) as im:
                        cut = im.convert("RGB").crop(box(im.size, crop))
                small = cut.copy()
                small.thumbnail((w, round(w / RATIO)), Image.LANCZOS)
                small.save(tmp / name, "WEBP", quality=QUALITY, method=4)
        except (OSError, ValueError):     # not a picture: the person keeps the initials
            continue
        files |= {name: (tmp / name).stat().st_size for name in names.values()}
        out[tag] = {str(w): name for w, name in names.items()} | {k: have[tag].get(k, "") for k in ("page", "author", "licence", "licence_url")}
    return out, files


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="The portraits of the Players page.")
    ap.add_argument("what", choices=("fetch", "show"))
    ap.add_argument("--db", type=Path, default=None)
    ap.add_argument("--only", nargs="+", metavar="TAG", help="these persons only")
    ap.add_argument("--again", action="store_true", help="fetch a portrait that is there already")
    args = ap.parse_args(argv)
    conn = store.reader(args.db)
    try:
        people = wall(conn)
    finally:
        conn.close()
    if args.only:
        gone = set(args.only) - {p["tag"] for p in people}
        if gone:
            sys.exit(f"not on the wall: {', '.join(sorted(gone))}")
        people = [p for p in people if p["tag"] in args.only]
    if args.what == "show":
        have = index()
        for p in people:
            print(f"{len(p['records']):3} {p['name']} · {p['instrument'] or ('a band' if p['band'] else 'leader')} ({p['family']})"
                  + ("" if p["tag"] in have else " · no portrait"))
        print(f"{len(people)} on the wall, {sum(p['tag'] in have for p in people)} with a portrait")
        return
    got = fetch(people, again=args.again)
    print(f"{len(got['new'])} new, {len(got['none'])} with no picture, {len(got['failed'])} failed")
    for t in got["none"]:
        print(f"  no picture: {t}")
    if got["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
