"""The chapters of a stored text, found by code (trane-a106).

A stored text is a book out of a PDF, an EPUB, a scan or a web page. Nothing marks its chapters. Four signs do, and no
sign holds for every book, so each has its reader. The first whose result passes `sound()` wins:

  contents   the contents page names the chapters; each title is found again as a line of its own further on. A title
             that the scan spoiled is placed by its page number, when the others agree on the offset
  chapter lines   lines "Chapter 7" or "CHAPTER SEVEN: …", in rising order over the text
  heads      the title that a book prints at the top of its pages: a run of pages with one title is a chapter
  headings   short title lines alone between long paragraphs: a web page, an EPUB

A text with no sign that holds gets no chapters. Its readers take windows of a fixed length (`index.chapters`).
A position is a word offset: the same words, in the same order, that `index.chunk` cuts.
"""

import bisect
import collections
import difflib
import re
import statistics
import unicodedata

VERSION = 1              # raise it when a rule changes: the next build marks every text again

MIN_CHAPTERS = 3
MAX_CHAPTERS = 150
HEADED = 0.7             # the pages under a head, of the pages from the first to the last: with fewer, some titles are missing
MIN_WORDS = 250          # a chapter shorter than this joins the next one: a part title, a heading over a heading
LONGEST = 0.45           # no chapter holds more than this share of the text: then headings were missed
COVER = 0.6              # the chapters hold this share of the text, from the first start on
CONTENTS_IN = 0.12       # the contents page stands in this first share of the text
TITLE_WORDS = 16

NUMBER_WORDS = {w: n for n, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
    "nineteen twenty twenty-one twenty-two twenty-three twenty-four twenty-five twenty-six twenty-seven twenty-eight "
    "twenty-nine thirty".split(), 1)}
ROMAN = re.compile(r"^(?=[ivxl])(x{0,3}l?)(x{0,3})(ix|iv|v?i{0,3})$")
CHAPTER = re.compile(r"^\W*chapter\s+([a-z]+(?:-[a-z]+)?|\d{1,2})\b[\s.:—–-]*(.*)$", re.I)
TAIL = re.compile(r"[\s.·…•_+—-](\d{1,3})\W{0,6}$")   # the page number that ends a contents entry
MARK = re.compile(r"\[page (\d+)\]|\[from [^\]]*\]")
# What stands before and after the story of a book. A reader may leave these out.
BACK = re.compile(r"^((end|foot) ?notes|notes\b|index\b|general index|bibliograph|select(ed)? (bibliograph|discograph|listening)|discograph|"
                  r"videograph|filmograph|references|works cited|sources\b|further reading|recommended (listening|records|recordings)|"
                  r"acknowledge?ments|discographical notes|about the author|credits|permissions|copyright|contents|list of|chronology|appendix|"
                  r"glossary|illustrations|photo|also (by|available)|dedication|catalog|title page|cover|abbreviations|biographical notes)", re.I)


TAILS = re.compile(r"^(((end|foot) ?)?notes|((general|name|subject) )?index( of [a-z ]+)?|(selected |select )?(bibliography|discography)|discographical notes|"
                   r"biographical notes|references|works cited|further reading|acknowledge?ments|glossary|appendix( [a-z0-9]+)?)$")


def back_matter(title: str) -> bool:
    """True when a chapter title says that the pages are no part of the story: notes, an index, a discography."""
    return bool(BACK.match(re.sub(r"^\W*(\d+\W+|appendix [a-z0-9]\W+)?", "", title or "")))


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("’", "'").replace("'", "")
    return " ".join(re.findall(r"[^\W_]+", s))


def _number(word: str) -> int | None:
    w = word.lower()
    if w.isdigit():
        return int(w)
    if w in NUMBER_WORDS:
        return NUMBER_WORDS[w]
    if ROMAN.match(w):
        vals = {"i": 1, "v": 5, "x": 10, "l": 50}
        return sum(-vals[c] if i + 1 < len(w) and vals[w[i + 1]] > vals[c] else vals[c] for i, c in enumerate(w))
    return None


class Close:
    """Titles that a scan spelled differently: the closest key at a ratio of `cutoff`. Shared letter triples choose the
    few keys that are worth a comparison."""

    def __init__(self, keys=()):
        self.by = collections.defaultdict(set)
        for k in keys:
            self.add(k)

    @staticmethod
    def grams(k: str) -> set:
        return {k[i:i + 3] for i in range(len(k) - 2)}

    def add(self, k: str) -> None:
        for g in self.grams(k):
            self.by[g].add(k)

    def get(self, k: str, cutoff: float) -> str | None:
        grams = self.grams(k)
        shared: collections.Counter = collections.Counter()
        for g in sorted(grams, key=lambda g: (len(self.by.get(g, ())), g))[:12]:   # the rarest triples say the most
            shared.update(self.by.get(g, ()))
        near = [(-n, x) for x, n in shared.items() if n >= 3 and abs(len(x) - len(k)) <= 4]
        best = (cutoff, "")
        for _, x in sorted(near)[:8]:
            best = max(best, (difflib.SequenceMatcher(None, k, x, autojunk=False).ratio(), x))
        return best[1] or None


class Line:
    __slots__ = ("at", "page", "top", "text", "words", "key")

    def __init__(self, at, page, top, text):
        self.at, self.page, self.top, self.text = at, page, top, text
        self.words = len(text.split())
        self.key = norm(text) if self.words <= TITLE_WORDS + 4 else ""


def lines_of(text: str) -> tuple[list, int]:
    """([Line], number of words). `at` is the offset of the line's first word; `top` its place on its page, from 0."""
    out, at, page, top = [], 0, None, 0
    for i, part in enumerate(MARK.split(text)):
        if i % 2:
            if part is not None:
                page, top = int(part), 0
            continue
        for raw in (part or "").splitlines():
            t = " ".join(raw.split())
            if not t:
                continue
            out.append(Line(at, page, top, t))
            at += out[-1].words
            top += 1
    return out, at


def _bare(title: str) -> tuple[str, int | None]:
    """A contents entry without its number, its dot leaders and its page: (title, page)."""
    t = title.strip()
    page = None
    m = TAIL.search(t)
    if m and re.search(r"[^\W\d]", t[:m.start()]):
        t, page = t[:m.start()].rstrip(" .·…•_+—-"), int(m[1])
    m = re.match(r"^(\d{1,3})\s+(\d{1,2}[.:)]?\s+.*)$", t)   # "127  5. The Swing Era": the page stands first
    if m and page is None:
        page, t = int(m[1]), m[2]
    t = re.sub(r"^\W*(chapter|part|book)\s+([a-z]+(-[a-z]+)?|\d{1,2})\b[\s.:—–-]*", "", t, flags=re.I)
    t = re.sub(r"^\W*(\d{1,2}|[ivxl]{1,6})\s*[./|:;)—–-]\s*", "", t, flags=re.I)
    t = re.sub(r"^\d{1,3}\s+(?=\D)", "", t)
    t = re.sub(r"[\s,;:.]+[ivxl]{1,6}\W*$", "", t)   # the page of a preface
    return re.sub(r"^[\s,;:.]+|[\s,;=.·…•_—–/|:-]+$", "", t), page


OPENS = re.compile(r"^\W*((chapter|part|book|appendix|section|introduction|epilogue|prologue|preface|foreword|notes|index|"
                   r"bibliography|discography|sources|acknowledg\w+|contents)\b|\d{1,3}\W|\d{1,3}$|[IVXL]+[\s.:)])", re.I)
CAPTION = re.compile(r"^\W*(example|figure|fig|table|plate|chorus|photo|music example|ex)\b", re.I)
BLANK = re.compile(r"^this page (intentionally|has been)")


def _prose(ls: list) -> bool:
    words = [w for x in ls for w in x.text.split() if w[0].isalpha()]
    return len(words) >= 40 and sum(w[0].islower() for w in words) / len(words) > 0.68


def _entries(lines: list, total: int) -> tuple[list, int]:
    """The entries of the contents page, and the index of the first line after it."""
    limit = max(2500, int(total * CONTENTS_IN))
    start = next((i for i, x in enumerate(lines) if x.at < limit and x.key in ("contents", "table of contents", "the contents")), None)
    if start is None:
        # No heading: the first page where most lines end in a page number.
        pages = collections.OrderedDict()
        for i, x in enumerate(lines):
            if x.at >= limit:
                break
            pages.setdefault(x.page, []).append(i)
        for page, on in pages.items():
            ends = sum(bool(TAIL.search(lines[i].text)) for i in on)
            if page is not None and ends >= 5 and ends >= 0.6 * len(on):
                start = on[0] - 1
                break
    if start is None:
        return [], 0
    end = start + 1
    while end < len(lines) and end - start < 500 and lines[end].at < limit + 1500 and not _prose(lines[end:end + 7]):
        end += 1
    # The seven lines looked at can hold the last entries: the page of the first running line is the first after it.
    text = next((i for i in range(end, min(end + 7, len(lines))) if _sentence(lines[i].text)), end)
    if lines[text:] and lines[text].page != lines[min(end, len(lines) - 1)].page:
        end = text - lines[text].top
    elif lines[text:] and lines[text].page is None:
        # No page marks: the contents end where an entry stands for the second time, as the first heading.
        seen: set = set()
        for i in range(start + 1, text):
            if lines[i].key in seen:
                end = max(end, i)
                break
            seen.add(lines[i].key)
    return [x for x in lines[start + 1:end] if not BLANK.match(x.key) and not re.search("[■●▪]", x.text)], end


def _sentence(text: str) -> bool:
    """True for a line of running prose: seven words or more, most of them in lower case."""
    words = text.split()
    return len(words) >= 7 and sum(w[0].islower() for w in words) > 0.6 * len(words)


def _headings(lines: list, start: int) -> dict:
    """norm(title) -> the line indexes where it stands as a line, or as two or three lines, from `start` on."""
    out = collections.defaultdict(list)
    prose = [_sentence(x.text) for x in lines]
    for i in range(start, len(lines)):
        joined, raw = "", ""
        for j in range(i, min(i + 3, len(lines))):
            if prose[j] or not lines[j].key or lines[j].words > TITLE_WORDS:
                break
            raw = f"{raw} {lines[j].text}".strip()
            joined = f"{joined} {lines[j].key}".strip()
            for form in {joined, norm(_bare(raw)[0])}:
                if form and len(form.split()) <= TITLE_WORDS + 4:
                    out[form].append(i)
    return out


def _chain(items: list) -> list:
    """The longest rising chain through [(order, [positions])], one position each, the earliest that serves.
    Returns [(order, position)]."""
    tails: list = []   # tails[k]: (position, node) that ends a chain of k + 1 at the lowest position
    for order, positions in items:
        new = []
        for p in positions:
            k = bisect.bisect_left([t[0] for t in tails], p)
            new.append((k, p, (order, p, tails[k - 1][1] if k else None)))
        for k, p, node in new:
            if k == len(tails):
                tails.append((p, node))
            elif p < tails[k][0]:
                tails[k] = (p, node)
    out, node = [], tails[-1][1] if tails else None
    while node:
        out.append(node[:2])
        node = node[2]
    return out[::-1]


def by_contents(lines: list, total: int) -> list:
    entries, after = _entries(lines, total)
    if len(entries) < MIN_CHAPTERS:
        return []
    found = _headings(lines, after)
    spelled = Close(k for k in found if len(k) >= 8)
    items, titles, pages = [], {}, {}
    skip = 0
    for i, e in enumerate(entries):
        if skip:
            skip -= 1
            continue
        best = None
        for take in (3, 2, 1):   # the longest entry that stands in the text wins
            part = entries[i:i + take]
            if len(part) < take or (take > 1 and (any(re.search(r"\d\W*$", x.text) for x in part[:-1])
                                                  or any(OPENS.match(x.text) for x in part[1:]))):
                continue
            if BLANK.match(part[0].key) or CAPTION.match(part[0].text) or re.fullmatch(r"\W*(chapter|part)\s+\S+\W*", part[0].text, re.I):
                continue
            title, page = _bare(" ".join(x.text for x in part))
            key = norm(title)
            if len(key) < 3 or key.isdigit() or title.count(")") > title.count("("):   # the end of a line above
                continue
            at = found.get(key)
            if not at and len(re.split(r"[:—–]| - ", title)[0].split()) >= 1:
                head = norm(re.split(r"[:—–]| - ", title)[0])   # the page may hold the title without its subtitle
                at = found.get(head) if len(head) >= 5 and head != key else None
            if not at and len(key) >= 8:
                close = spelled.get(key, 0.87)
                at = found[close] if close else None
            if at:
                best = (title, page, at, take)
                break
            if take == 1:
                titles[i], pages[i] = title, page
        if best:
            titles[i], pages[i] = best[0], best[1]
            items.append((i, best[2]))
            skip = best[3] - 1
    chain = _chain(items)
    starts = {i: lines[p].at for i, p in chain}
    # The entries that the scan spoiled: by their page, when the others agree on the offset to the page marks.
    off = collections.Counter(lines[p].page - pages[i] for i, p in chain if pages.get(i) and lines[p].page is not None)
    if off:
        shift, votes = off.most_common(1)[0]
        near = sum(n for o, n in off.items() if abs(o - shift) <= 1)
        if near >= 3 and near >= 0.6 * sum(off.values()):
            first = {}
            for x in lines[after:]:
                if x.page is not None:
                    first.setdefault(x.page, x.at)
            for i, page in pages.items():
                if i in starts or not page or not titles.get(i) or len(norm(titles[i])) < 4:
                    continue
                at = first.get(page + shift)
                lo = max((a for j, a in starts.items() if j < i), default=-1)
                hi = min((a for j, a in starts.items() if j > i), default=total)
                if at is not None and lo < at < hi:
                    starts[i] = at
    return [(starts[i], titles[i]) for i in sorted(starts)]


def _title_after(lines: list, i: int, rest: str) -> str:
    """The title of a "Chapter 7" line: the rest of the line, else the short lines under it."""
    if re.search(r"[^\W\d_]{2}", rest):
        return rest.strip()
    out = []
    for x in lines[i + 1:i + 4]:
        if x.words > 12 or (out and not (x.text.isupper() == out[0].isupper() and x.text[:1].isupper())) or _bare(x.text)[0] == "":
            break
        out.append(x.text)
        if len(out) == 2:
            break
    return " ".join(out)


def by_chapter(lines: list, total: int) -> list:
    """The "Chapter 7" lines that count up from 1 or 2 over the most of the text. The same numbers stand in the notes
    too, close together, and a chain may miss one number."""
    items = collections.defaultdict(list)
    after = _entries(lines, total)[1]
    for i, x in enumerate(lines[after:], after):
        m = CHAPTER.match(x.text) if x.words <= 14 else None
        n = _number(m[1]) if m else None
        if n is None or not 0 < n <= 60:
            continue
        items[n].append(i)
    best: list = []
    for n0 in (1, 2):
        for start in items.get(n0, [])[:4]:
            chain, n = [start], n0
            while True:
                step = next(((m, p) for m in (n + 1, n + 2) for p in items.get(m, []) if lines[p].at > lines[chain[-1]].at + MIN_WORDS), None)
                if step is None:
                    break
                n = step[0]
                chain.append(step[1])
            got = [(lines[p].at, _title_after(lines, p, CHAPTER.match(lines[p].text)[2]) or lines[p].text) for p in chain]
            if len(got) >= MIN_CHAPTERS and (not best or got[-1][0] - got[0][0] > best[-1][0] - best[0][0]):
                best = got
    return best


def by_heads(lines: list, total: int) -> list:
    """The titles at the top (or the foot) of the pages. A title on pages all over the book is the book's own."""
    pages = collections.OrderedDict()
    for x in lines:
        if x.page is not None:
            pages.setdefault(x.page, []).append(x)
    if len(pages) < 12:
        return []
    order = {p: k for k, p in enumerate(pages)}
    seen, shown = collections.defaultdict(set), {}
    for p, ls in pages.items():
        for x in [*ls[:2], *(ls[-1:] if len(ls) > 3 else [])]:
            t = re.sub(r"^[\W\d]+|[\W\d]+$", "", x.text)
            k = norm(t)
            if 4 <= len(k) <= 80 and x.words <= 12 and not k.startswith("this page intentionally"):
                seen[k].add(order[p])
                shown.setdefault(k, t)
    # Spellings of the scan join the most frequent one.
    keys = sorted(seen, key=lambda k: (-len(seen[k]), k))
    heads: dict = {}
    spelled = Close()
    for k in keys:
        close = spelled.get(k, 0.86)
        if close:
            heads[close] |= seen[k]
        elif len(seen[k]) >= 3:
            heads[k] = set(seen[k])
            spelled.add(k)
    runs = []
    for k, on in heads.items():
        ps = sorted(on)
        # The densest run: pages at most six apart. A head stands on every second page, and a plate may break it.
        parts, cur = [], [ps[0]]
        for a, b in zip(ps, ps[1:]):
            if b - a <= 6:
                cur.append(b)
            else:
                parts.append(cur)
                cur = [b]
        parts.append(cur)
        run = max(parts, key=len)
        if len(run) < 3 or len(run) < 0.6 * len(ps) or run[-1] - run[0] > 0.45 * len(pages):
            continue
        runs.append((run[0], run[-1], k))
    runs.sort()
    # A short chapter shows no run, and its pages would go under the title before it.
    under = {p for a, b, _ in runs for p in range(a, b + 1)}
    if not runs or len(under) < HEADED * (max(under) - min(under) + 1):
        return []
    names, out, last = list(pages), [], -1
    for a, b, k in runs:
        if b <= last:
            continue   # inside the run before: a part title over its chapters, or the foot of the same pages
        at = pages[names[a]][0].at
        for back in range(1, 4):   # the first page of a chapter carries its title as a heading, not as a head
            if a - back <= last:
                break
            hit = next((x for x in pages[names[a - back]] if x.key and (x.key == k or norm(_bare(x.text)[0]) == k)), None)
            if hit:
                at = hit.at
                break
        else:
            at = pages[names[a - 1]][0].at if a - 1 > last else at
        out.append((at, shown[k]))
        last = b
    return out


def by_headings(lines: list, total: int) -> list:
    """The headings of a web page or an EPUB, where one line is one paragraph: a short title line alone between two
    paragraphs. In a scan such lines are captions, advertisements and the names of speakers, so a scan has none."""
    if not lines or total / len(lines) < 25:
        return []
    count = collections.Counter(re.sub(r"\d+", "", x.key).strip() for x in lines if x.key)
    out = []
    for i, x in enumerate(lines[1:-1], 1):
        plain = re.sub(r"[^\W\d_]|\s", "", x.text)
        if (1 <= x.words <= 10 and lines[i + 1].words > 40 and x.text[:1] in "“\"‘'" + x.text[:1].upper() and not CAPTION.match(x.text)
                and not re.search(r"[.,;!?]$|©|\d{2}|^\W*(by|photo|q|a|[A-Z]{1,3}):?\s*$|^[A-Z][\w.]{0,12}:|[/•|@]", x.text)
                and len(plain) <= 4 and count[re.sub(r"\d+", "", x.key).strip()] == 1 and sum(c.isalpha() for c in x.text) >= 5):
            out.append((x.at, x.text))
    return out


def tidy(starts: list) -> list:
    """In order, one per place; a title with fewer than `MIN_WORDS` words under it gives way to the next."""
    starts = sorted({at: t for at, t in starts}.items())
    out = [s for s, after in zip(starts, starts[1:]) if after[0] - s[0] >= MIN_WORDS] + starts[-1:]
    return [(at, " ".join(t.split())[:160].strip(" !)*") if t.count(")") > t.count("(") else " ".join(t.split())[:160]) for at, t in out]


def sound(starts: list, total: int) -> bool:
    """True when a list of starts can be the chapters of a text of `total` words."""
    if not MIN_CHAPTERS <= len(starts) <= MAX_CHAPTERS:
        return False
    sizes = [b[0] - a[0] for a, b in zip(starts, starts[1:])] + [total - starts[-1][0]]
    return total - starts[0][0] >= COVER * total and max(sizes) <= LONGEST * total and statistics.median(sizes) >= MIN_WORDS


READERS = (("contents", by_contents), ("chapter lines", by_chapter), ("heads", by_heads), ("headings", by_headings))


def with_tail(lines: list, starts: list, total: int) -> list:
    """The starts, and the notes, the discography and the index that follow the last chapter as lines of their own."""
    if not starts:
        return starts
    names = {t for _, t in starts}
    more = [(x.at, x.text) for x in lines if x.at > max(starts[-1][0] + MIN_WORDS, 0.6 * total) and TAILS.match(x.key) and x.text[:1].isupper()
            and x.text[-1] != "." and x.text not in names]
    seen, tail = set(), []
    for at, t in more:
        if norm(t) not in seen:   # the first of its running heads
            seen.add(norm(t))
            tail.append((at, t))
    return tidy([*starts, *tail])


def find(text: str) -> tuple[str, list]:
    """(how, [(word offset, title)]): the sign that held and the chapters. ("", []) when no sign holds."""
    lines, total = lines_of(text)
    for how, read in READERS:
        starts = tidy(read(lines, total))
        if sound(starts, total):
            return how, with_tail(lines, starts, total)
    return "", []


def candidates(text: str) -> dict:
    """What every sign gives, for the check by hand: how -> (sound, starts)."""
    lines, total = lines_of(text)
    out = {}
    for how, read in READERS:
        starts = tidy(read(lines, total))
        out[how] = (sound(starts, total), starts)
    return out
