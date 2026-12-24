"""Source texts for the literature harvest: search, fetch, ingest, quote verification.

Run via `uv run python -m trane.sources <command>`:

    search <query>              Google results through Oxylabs: title, URL, snippet
    fetch <source-id> <url>     Store the page text in data/sources/<id>.txt (Oxylabs; --direct skips it)
    ingest <source-id> <file>   Store the text of a PDF, EPUB, HTML or text file you fetched
    find <source-id> <quote>    Is the quote in the stored text? Prints the context
    verify [album]              Test every excerpt quote against its stored source text
    wanted                      Sources without a stored text: the list of things to fetch
    stances [stance]            How many sources each stance and each rule holds; with a stance, those sources

Every quote in content/literature/ must be found in its source text. The texts stay on this
machine: data/sources/ is ignored by git.
"""

import argparse
import base64
import collections
import datetime
import io
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from html.parser import HTMLParser
from pathlib import Path

from trane import content

SOURCES = content.ROOT / "data" / "sources"
ENV_FILE = content.ROOT / ".env"
OXYLABS = "https://realtime.oxylabs.io/v1/queries"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36"
GOOGLE_HOPS = 5
STANCE_RULES = ("work", "speaker", "author", "kind", "venue", "site", "none")  # content.stance_of, in order


# ---------------- text ----------------

BLOCK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "blockquote", "section", "article", "pre", "dd", "dt"}
SKIP = {"script", "style", "noscript", "svg", "template", "head"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_text(html: str) -> str:
    p = _Text()
    p.feed(html)
    lines = (re.sub(r"[ \t\r\f\v\xa0]+", " ", line).strip() for line in "".join(p.out).split("\n"))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    pages = PdfReader(io.BytesIO(data)).pages
    return "".join(f"\n[page {i}]\n{p.extract_text() or ''}\n" for i, p in enumerate(pages, 1))


def epub_text(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = sorted(n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm")))
        return "\n".join(html_text(z.read(n).decode("utf-8", "replace")) for n in names)


def to_text(data: bytes, name: str = "") -> str:
    name = name.lower()
    if data.startswith(b"%PDF") or name.endswith(".pdf"):
        return pdf_text(data)
    if data.startswith(b"PK") and (name.endswith(".epub") or b"epub" in data[:200]):
        return epub_text(data)
    s = data.decode("utf-8", "replace")
    return html_text(s) if "<" in s[:2000] and re.search(r"<(html|body|p|div)\b", s, re.I) else s


# ---------------- quote matching ----------------

ELLIPSIS = re.compile(r"\s*(?:\.\s?\.\s?\.|…)\s*")


SOFT_HYPHEN = re.compile("\u00ad\\s*")
LIGATURE_SPLIT = re.compile(r"(?<=Th|ff|fi|fl)\s+(?=[a-z])")


def norm(s: str, join: bool | str = False, fold: bool = False) -> str:
    """Lower case, no accents, no soft hyphens, every run of non-word characters as one space.

    `join` joins words split by a hyphen at a line end ("improvi-\\nsation"), and "all" also by the "¬" of some scans. A real hyphen at a
    line end ("major-\\nkey") needs the plain form, so `find` tries both.
    `fold` drops the space a PDF puts after a ligature ("ﬁ rst", "Th e"). It also joins a real
    "Sufi poetry", so `find` tries it last, on the quote and the text alike.
    """
    s = SOFT_HYPHEN.sub("", s)
    s = unicodedata.normalize("NFKD", s)
    if fold:
        s = LIGATURE_SPLIT.sub("", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    if join:
        s = re.sub(r"(\w)(?:-[ \t]*| -)\n\s*(\w)", r"\1\2", s)
    if join == "all":
        s = re.sub(r"(\w)¬\s*(\w)", r"\1\2", s)
    s = re.sub(r"[^\w]+", " ", s)
    return s.strip()


TRIES = ((False, False), (False, True), (False, "all"), (True, False), (True, True), (True, "all"))     # (fold, join)


def _find_in(quote: str, hay: str, fold: bool):
    pos, first = 0, None
    for part in (norm(p, fold=fold) for p in ELLIPSIS.split(quote)):
        if not part:
            continue
        i = hay.find(part, pos)
        if i < 0:
            return None
        first = i if first is None else first
        pos = i + len(part)
    return first


def _locate(quote: str, text: str):
    for fold, join in TRIES:
        hay = norm(text, join, fold)
        i = _find_in(quote, hay, fold)
        if i is not None:
            return i, hay
    return None, ""


def find(quote: str, text: str):
    """The position of the quote in the text, or None. `...` or `…` in the quote skips ahead in the text."""
    return _locate(quote, text)[0]


def lost(quotes: list, text: str) -> list:
    """The quotes that do not stand in the text. As `find`, but it normalises the text once for all of them."""
    left = list(quotes)
    for fold, join in TRIES:
        if not left:
            break
        hay = norm(text, join, fold)
        left = [q for q in left if _find_in(q, hay, fold) is None]
    return left


def context(quote: str, text: str, width: int = 300) -> str:
    i, hay = _locate(quote, text)
    if i is None:
        return ""
    return "…" + hay[max(0, i - width) : i + len(norm(quote)) + width] + "…"


MIN_WORDS = 50
MIN_WORDS_PER_PAGE = 20
MARKS = re.compile(r"\[page \d+\]|\[from [^\]]*\]")


def words(text: str) -> int:
    """Words in a stored text, without its `[page N]` and `[from …]` marks."""
    return len(MARKS.sub(" ", text).split())


def thin(text: str) -> bool:
    """Too little text to verify against: an empty page, a login wall, or a scan without a text layer."""
    n, pages = words(text), len(re.findall(r"\[page \d+\]", text))
    return n < MIN_WORDS or (pages > 0 and n / pages < MIN_WORDS_PER_PAGE)


def text_of(source_id: str):
    p = SOURCES / f"{source_id}.txt"
    return p.read_text() if p.exists() else None


def store(source_id: str, text: str, meta: dict) -> Path:
    SOURCES.mkdir(parents=True, exist_ok=True)
    p = SOURCES / f"{source_id}.txt"
    p.write_text(text)
    (SOURCES / f"{source_id}.json").write_text(json.dumps(meta | {"stored": datetime.date.today().isoformat(), "chars": len(text)}, indent=2))
    return p


def excerpt_status(e: dict) -> str:
    """`verified`, `missing` (the quote is not in the text) or `no-text` (no usable stored text here)."""
    text = text_of(e["source"])
    if text is None or thin(text):
        return "no-text"
    return "verified" if find(e["quote"], text) is not None else "missing"


# ---------------- network ----------------


def env(name: str) -> str:
    if os.environ.get(name):
        return os.environ[name]
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() == name:
                return v.strip().strip("\"'")
    raise SystemExit(f"{name} is not set (environment or .env)")


def _oxylabs(payload: dict) -> dict:
    auth = base64.b64encode(f"{env('OXYLABS_USERNAME')}:{env('OXYLABS_PASSWORD')}".encode()).decode()
    req = urllib.request.Request(
        OXYLABS, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", "Authorization": f"Basic {auth}"}
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Oxylabs {e.code}: {e.read()[:300].decode('utf-8', 'replace')}") from e


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _direct(url: str, follow: bool = True):
    """GET without Oxylabs. Returns (status, headers, body)."""
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en"})
    try:
        with opener.open(req, timeout=60) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def resolve_google(url: str) -> str:
    """Google's `/goto?url=` and `/url?q=` links -> the page they point at. Oxylabs refuses google.com."""
    if url.startswith(("/goto", "/url")):
        url = "https://www.google.com" + url
    parsed = urllib.parse.urlparse(url)
    if "google." not in parsed.netloc:
        return url
    q = urllib.parse.parse_qs(parsed.query)
    if parsed.path == "/url" and (q.get("q") or q.get("url")):
        return (q.get("q") or q.get("url"))[0]
    for _ in range(GOOGLE_HOPS):
        status, headers, _ = _direct(url, follow=False)
        nxt = headers.get("Location") if 300 <= status < 400 else None
        if not nxt:
            break
        url = urllib.parse.urljoin(url, nxt)
        if "google." not in urllib.parse.urlparse(url).netloc:
            return url
    return url


def search(query: str, pages: int = 1) -> list:
    hits = []
    for page in range(1, pages + 1):
        r = _oxylabs({"source": "google_search", "query": query, "parse": True, "start_page": page, "pages": 1})
        for res in r["results"]:
            body = res.get("content")
            # An unparsed or failed page comes back as a string or a list, not a dict.
            organic = body.get("results", {}).get("organic", []) if isinstance(body, dict) else []
            for o in organic:
                try:
                    url = resolve_google(o["url"])
                except OSError:
                    url = o["url"]
                hits.append({"title": o.get("title", ""), "url": url, "desc": o.get("desc", "")})
    return hits


def fetch(url: str, direct: bool = False):
    """(bytes, how). PDFs and `direct` go straight to the site; pages go through Oxylabs, then direct."""
    url = resolve_google(url)
    if not direct and not url.lower().split("?")[0].endswith(".pdf"):
        try:
            r = _oxylabs({"source": "universal", "url": url})
            res = r["results"][0]
            body = res["content"]
            if res.get("status_code", 200) < 400 and len(str(body)) > 400:
                return (body.encode() if isinstance(body, str) else json.dumps(body).encode()), "oxylabs"
        except RuntimeError as e:
            print(f"oxylabs failed, trying direct: {e}", file=sys.stderr)
    status, _, body = _direct(url)
    if status >= 400:
        raise SystemExit(f"{url}: HTTP {status}")
    return body, "direct"


def fetch_text(url: str, direct: bool = False) -> tuple:
    """The `fetch` command as a function: (text, meta, raw bytes). Stores nothing; a thin text is the caller's to refuse.

    Raises RuntimeError for a page that cannot be had (an error status, a network failure).
    """
    try:
        data, how = fetch(url, direct)
    except SystemExit as e:  # fetch() speaks to the command line
        raise RuntimeError(str(e)) from None
    except OSError as e:
        raise RuntimeError(f"{url}: {e}") from None
    return to_text(data, url), {"url": url, "via": how}, data


# ---------------- commands ----------------


def all_excerpts(album: str | None = None):
    albums = [album] if album else sorted(p.stem for p in (content.CONTENT / "literature").glob("*.yaml"))
    for a in albums:
        for e in content.load_yaml(f"literature/{a}.yaml", []) or []:
            yield a, e


def wanted() -> list:
    """Sources without a usable stored text. A thin one carries `thin`: its word count."""
    out = []
    for s in content.load_sources().values():
        text = text_of(s["id"])
        if text is None or thin(text):
            out.append(s | {"thin": None if text is None else words(text)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="trane.sources", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("search")
    p.add_argument("query", nargs="+")
    p.add_argument("--pages", type=int, default=1)
    p = sub.add_parser("fetch")
    p.add_argument("source")
    p.add_argument("url")
    p.add_argument("--direct", action="store_true", help="skip Oxylabs")
    p.add_argument("--append", action="store_true", help="add to the stored text (a source spread over several pages)")
    p.add_argument("--force", action="store_true", help="store a thin text anyway")
    p = sub.add_parser("ingest")
    p.add_argument("source")
    p.add_argument("file", type=Path)
    p.add_argument("--force", action="store_true", help="store a thin text anyway")
    p = sub.add_parser("find")
    p.add_argument("source")
    p.add_argument("quote", nargs="+")
    p = sub.add_parser("verify")
    p.add_argument("album", nargs="?")
    sub.add_parser("wanted")
    p = sub.add_parser("stances")
    p.add_argument("stance", nargs="?", choices=content.SOURCE_STANCES)
    a = ap.parse_args(argv)

    if a.cmd == "search":
        for h in search(" ".join(a.query), a.pages):
            print(f"{h['title']}\n  {h['url']}\n  {h['desc']}\n")
    elif a.cmd in ("fetch", "ingest"):
        if a.cmd == "fetch":
            data, how = fetch(a.url, a.direct)
            text, meta = to_text(data, a.url), {"url": a.url, "via": how}
        else:
            text, meta = to_text(a.file.read_bytes(), a.file.name), {"file": str(a.file.resolve())}
        if thin(text) and not a.force:
            sys.exit(f"{a.source}: only {words(text)} words; nothing stored. A scan without a text layer needs OCR; "
                     "a login wall or an empty page needs another copy. --force stores it anyway.")
        if getattr(a, "append", False) and text_of(a.source):
            text = text_of(a.source) + f"\n\n[from {meta.get('url')}]\n" + text
        path = store(a.source, text, meta)
        print(f"{path}: {len(text)} characters, {words(text)} words")
    elif a.cmd == "find":
        text = text_of(a.source)
        if text is None:
            raise SystemExit(f"no stored text for {a.source}")
        found = context(" ".join(a.quote), text)
        if not found:
            sys.exit("not found")
        print(found)
    elif a.cmd == "verify":
        bad = 0
        for album, e in all_excerpts(a.album):
            status = excerpt_status(e)
            bad += status == "missing"
            print(f"{status:9} {album}/{e['id']} ({e['source']})")
        if bad:
            sys.exit(1)
    elif a.cmd == "wanted":
        for s in wanted():
            mark = f" (thin: {s['thin']} words)" if s["thin"] is not None else ""
            ids = "".join(f" {k}:{s[k]}" for k in ("isbn", "doi") if s[k])
            print(f"{s['id']:28} {s['kind']:12} {s['author']}, {s['title']} ({s['year'] or 'n.d.'}){ids}{' ' + s['shelf'] if s['shelf'] else ''}{' ' + s['url'] if s['url'] else ''}{mark}")
    elif a.cmd == "stances":
        srcs = content.load_sources().values()
        if a.stance:
            for s in srcs:
                if s["stance"] == a.stance:
                    print(f"{s['id']:34} {s['stance_from']:8} {s['kind']:12} {s['author']}, {s['title']} ({s['year'] or 'n.d.'})")
            return
        for label, key, order in (("stance", "stance", content.SOURCE_STANCES), ("rule", "stance_from", STANCE_RULES)):
            counts = collections.Counter(s[key] for s in srcs)
            print(f"{label}: " + ", ".join(f"{k} {counts[k]}" for k in order if counts[k]))


if __name__ == "__main__":
    main()
