"""Record covers: embedded art for owned albums, the Cover Art Archive for the rest.

Cached in data/covers/<id>.jpg (or .png). A lookup that finds nothing leaves <id>.miss and is
retried after a day. A network failure (`Transient`) is remembered in the process for ten minutes
and retried after that: the lookup takes up to 45 s of timeouts, and the page asks for every
missing cover at once. `GET /api/cover/<id>` falls back to `placeholder()`.
"""

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html import escape

import mutagen
from mutagen.id3 import ID3

from trane import content

COVERS = content.ROOT / "data" / "covers"
AUDIO_EXT = {".mp3", ".flac", ".m4a", ".mp4", ".ogg", ".opus", ".wav", ".aiff"}
FOLDER_IMAGES = ("folder", "cover", "front")
MISS_TTL = 24 * 3600
TRANSIENT_TTL = 10 * 60
USER_AGENT = "trane/0.1 (https://github.com/mferri10/trane)"
MB_SEARCH = "https://musicbrainz.org/ws/2/release-group/"
CAA = "https://coverartarchive.org/release-group/{}/{}"
CAA_SIZES = ("front-500", "front-250", "front")
MB_HITS = 3

_mb_lock = threading.Lock()
_mb_last = 0.0
# record id -> monotonic time of the last network failure; cleared by a later success or a restart.
_transient: dict[str, float] = {}
_transient_lock = threading.Lock()


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()


def media_type(data: bytes) -> str:
    return "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"


MAGIC = (b"\xff\xd8\xff", b"\x89PNG\r\n")


def image(data: bytes | None) -> bytes | None:
    """The picture without the bytes that a tagger left before it. The front picture of *Lawrence of Newark* came out
    of its tags with one NUL byte before the JPEG: no reader took it, and the record had no cover (trane-a98).
    A picture of another kind, or with no start in its first bytes, comes back as it is."""
    if not data:
        return None
    for magic in MAGIC:
        at = data.find(magic, 0, 64)
        if at > 0:
            return data[at:]
    return data


def embedded(path) -> bytes | None:
    """The front picture in an audio file's tags, if it has one."""
    try:
        f = mutagen.File(path)
    except Exception:
        f = None
    if f is None:
        # No readable audio stream; the ID3 block may still carry a picture.
        try:
            apic = ID3(path).getall("APIC")
        except Exception:
            return None
        return apic[0].data if apic else None
    pictures = getattr(f, "pictures", None)  # FLAC
    if pictures:
        front = [p for p in pictures if p.type == 3] or pictures
        return front[0].data
    tags = f.tags
    if tags is None:
        return None
    if hasattr(tags, "getall"):  # ID3
        apic = tags.getall("APIC")
        if apic:
            front = [p for p in apic if p.type == 3] or apic
            return front[0].data
    covr = tags.get("covr") if hasattr(tags, "get") else None  # MP4
    if covr:
        return bytes(covr[0])
    return None


def local(folder) -> bytes | None:
    """Embedded art from the first tagged audio file, else folder.jpg / cover.jpg / front.jpg."""
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    for p in files:
        if p.suffix.lower() in AUDIO_EXT:
            data = image(embedded(p))
            if data:
                return data
    for p in files:
        if p.stem.lower() in FOLDER_IMAGES and p.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            return p.read_bytes()
    return None


def _musicbrainz(url: str) -> bytes:
    global _mb_last
    with _mb_lock:  # MusicBrainz allows one request per second
        wait = _mb_last + 1.1 - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            return _get(url)
        finally:
            _mb_last = time.monotonic()


class Transient(Exception):
    """The network failed. Retry on the next request instead of recording a miss."""


def _caa(mbid: str) -> bytes | None:
    """Front image of a release group. None = it has none. Raises Transient on a server error."""
    for size in CAA_SIZES:
        try:
            return _get(CAA.format(mbid, size))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            failure = e  # archive.org thumbnails fail now and then; try the next size
        except Exception as e:
            failure = e
    raise Transient(failure)


def remote(record: dict) -> bytes | None:
    """Cover Art Archive front for the record's release group. `mbid` in records.yaml pins it.

    Without `mbid`, tries the best MusicBrainz search hits in order. Raises Transient on a
    network failure.
    """
    mbids = [record["mbid"]] if record.get("mbid") else []
    if not mbids:
        q = 'releasegroup:"{}" AND artist:"{}"'.format(
            record["title"].replace('"', ""), record["artist"].replace('"', "")
        )
        url = MB_SEARCH + "?" + urllib.parse.urlencode({"query": q, "fmt": "json", "limit": MB_HITS})
        try:
            groups = json.loads(_musicbrainz(url)).get("release-groups", [])
        except Exception as e:
            raise Transient(e)
        mbids = [g["id"] for g in groups]
    for mbid in mbids:
        data = _caa(mbid)
        if data:
            return data
    return None


def _cached(record_id: str):
    for ext in (".jpg", ".png"):
        p = COVERS / f"{record_id}{ext}"
        if p.exists():
            return p
    return None


def cover(record: dict, folder) -> tuple[bytes, str] | None:
    """(image bytes, media type) for a record, or None. `folder` is its library folder or None."""
    hit = _cached(record["id"])
    if hit:
        data = image(hit.read_bytes())   # a file cached before trane-a98 may start with stray bytes
        return data, media_type(data)
    data = local(folder) if folder and folder.is_dir() else None
    if data is None:
        miss = COVERS / f"{record['id']}.miss"
        if miss.exists() and time.time() - miss.stat().st_mtime < MISS_TTL:
            return None
        with _transient_lock:
            failed = _transient.get(record["id"])
            if failed is not None and time.monotonic() - failed < TRANSIENT_TTL:
                return None
        try:
            data = remote(record)
        except Transient:
            with _transient_lock:
                _transient[record["id"]] = time.monotonic()
            return None
        with _transient_lock:
            _transient.pop(record["id"], None)
        if data is None:
            COVERS.mkdir(parents=True, exist_ok=True)
            miss.touch()
            return None
    kind = media_type(data)
    COVERS.mkdir(parents=True, exist_ok=True)
    (COVERS / f"{record['id']}.miss").unlink(missing_ok=True)
    (COVERS / f"{record['id']}{'.png' if kind == 'image/png' else '.jpg'}").write_bytes(data)
    return data, kind


def placeholder(record: dict) -> str:
    title = escape(record.get("title", ""))
    sub = escape(f"{record.get('artist', '')} · {record.get('year', '')}")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 500">'
        '<rect width="500" height="500" fill="#2c2d31"/>'
        '<text x="250" y="240" text-anchor="middle" fill="#ece7dc" font-family="Georgia, serif" '
        f'font-size="30">{title}</text>'
        '<text x="250" y="285" text-anchor="middle" fill="#9a9486" font-family="Georgia, serif" '
        f'font-size="20">{sub}</text></svg>'
    )
