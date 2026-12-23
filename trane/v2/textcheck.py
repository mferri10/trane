"""The check of a written text against its source pack. Code decides; no model checks a model.

A text of the new version carries no citation per sentence, so the check is what keeps the writer's memory
out of it (`docs/writing-guide.md`). `check()` fails a text that:

    name      names a person, a place, a label, a month or any other capitalised word that the pack does not hold
    number    states a year, a date or a number that the pack does not hold
    quote     prints words in quotation marks that are not verbatim inside a quote of the pack
    citation  carries a citation in the sentence ("(Porter 1998, p. 265)"): the sources stand at the foot
    style     uses praise or rhetoric (STYLE), or a "led to" that no source states (TELEOLOGY)
    limit     is longer than its word limit

`held()` is the same name and number test for one claim of the pack against the passage it came from.
"""

import collections
import re
import sys
import unicodedata
from pathlib import Path

from trane import content, sources

LIFT_WORDS = 5  # words in quotation marks, from this many on, must be verbatim in a pack quote

# Words that open a sentence with a capital and name nothing. A sentence-initial word passes too when it is
# an ordinary word of the literature (`ordinary()`).
COMMON = set("""
a about above after again against all almost alone along already also although always among an and another any
anyone are around as at away back because before behind below beside between beyond both but by can critics
did do does down during each early earlier either elsewhere even every few first five for four from had half
has have he her here his how however if in inside instead into is it its just last late later least less like little
many more most much neither never next no nobody none nor not nothing now of off often on once one only or
other others our out outside over part perhaps players rather same second several she since six so some
soon still such than that the their then there these they third this those though three through throughout
thus to today together too toward towards twice two under unlike until up what when where whether which while
who whose why with within without writers yet
""".split())

ORDINARY_FILE = Path(__file__).with_name("ordinary.txt")
_ORDINARY: set | None = None


def ordinary() -> set:
    """Lower-case words that the stored literature writes far more often without a capital than with one.

    A sentence may open with one of them. "Reviewers" is ordinary; "Bird" is not: jazz writing means Parker.
    The list is `trane/v2/ordinary.txt`; `python -m trane.v2.textcheck ordinary` builds it from data/sources/.
    """
    global _ORDINARY
    if _ORDINARY is None:
        _ORDINARY = set(ORDINARY_FILE.read_text().split()) if ORDINARY_FILE.exists() else set()
    return _ORDINARY


def build_ordinary(least: int = 20, ratio: int = 5) -> list:
    """Count each word inside sentences (the first word of a sentence tells nothing): lower case against capital."""
    lower, capital = collections.Counter(), collections.Counter()
    for path in sorted(sources.SOURCES.glob("*.txt")):
        for sentence in re.split(r"(?<=[.!?:;])\s+|\n+", path.read_text()):
            for w in WORD.findall(sentence)[1:]:
                w = _strip(w)
                if w.islower():
                    lower[w] += 1
                elif w[:1].isupper() and w[1:].islower():
                    capital[w.lower()] += 1
    return sorted(w for w, n in lower.items() if n >= least and n >= ratio * capital[w] and len(w) > 1)


NUMBER_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())} | {
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000}
UNCHECKED_NUMBER_WORDS = {"zero", "one"}  # "one of them", "no one": words, not counts

# Praise and rhetoric. A text states what the sources state, in plain words. Each of these is allowed only
# inside a verbatim quote: praise must be somebody's printed words.
STYLE = {
    "praise": r"\b(masterpieces?|masterworks?|seminal|legendary|iconic|ground-?breaking|timeless|towering|monumental|"
              r"transcendent|visionary|breathtaking|stunning|unforgettable|must-hear|essential listening|tour de force|"
              r"magnum opus|landmarks?|classics?|genius|sublime|astonishing|dazzling|mesmeri[sz]ing|incendiary|searing)\b",
    "filler": r"\b(it is worth noting|it should be noted|needless to say|of course|indeed|arguably|undeniably|unquestionably|"
              r"truly|in many ways|in conclusion|in essence|ultimately|at its core|at the heart of|simply put|"
              r"nothing short of|to be sure|make no mistake|suffice it to say)(?!\w)",
    "figure": r"\b(testament to|tapestry|delves?|sonic (?:journey|landscape|world|palette)|musical (?:journey|landscape)|"
              r"journey|realm|pushe[sd]? the boundaries|pushing the boundaries|boundaries|navigat\w+|resonat\w+ with|underscor\w+|"
              r"showcas\w+|stands as|raw energy|sheer|vibrant|a study in|speaks to|speaks volumes|in the pantheon)\b",
    "contrast": r"\b(not (?:just|only|merely|simply)\b[^.?!]{0,80}?\bbut\b|more than (?:just|merely|simply)|"
                r"it is no (?:accident|coincidence|surprise)|this is not\b[^.?!]{0,60}?[;,:] (?:it|this) is)",
    # Only where it opens a sentence: "in short, sharp phrases" is plain description. Twice a false miss in the bench.
    "summing": re.compile(r"(?:^|(?<=[.!?:;]\s)|(?<=\n))In short,"),
    "question": r"\?",
    "exclamation": r"!",
}
# Charter rule 10, no teleology: allowed only when a quote of the pack says it.
TELEOLOGY = r"\b(led to|paved the way|paving the way|laid the groundwork|ahead of its time|finally|a step toward|pointed the way|the road to)\b"

WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
NUMBER = re.compile(r"\d+:\d\d|\d[\d,]*(?:\.\d+)?")
QUOTED = re.compile(r"“([^”]{2,})”|\"([^\"]{2,})\"")
SENTENCE_END = re.compile(r"[.!?:]$|^$")


def _strip(word: str) -> str:
    return re.sub(r"['’]s?$", "", word)


def words(text: str) -> int:
    return len(re.findall(r"\S+", re.sub(r"\s[—–-]\s", " ", text or "")))


def name_tokens(text: str) -> list:
    """The capitalised words of a text: [(word, opens_a_sentence)]. A script with no capitals gives none."""
    out = []
    for m in WORD.finditer(text):
        w = _strip(m.group())
        if not w or not w[0].isupper() or w == "I":
            continue
        before = text[: m.start()].rstrip(" \t\"“‘'(*_[")
        opens = before == "" or before[-1] in ".!?:\n" or before.endswith("—")
        out.append((w, opens))
    return out


def numbers(text: str) -> list:
    """Every number of a text as it stands: digits ("1965", "3:20", "23") and number words from two on ("two" -> "2")."""
    out = []
    for m in NUMBER.finditer(text):
        n = m.group().replace(",", "")
        out.append(n.rstrip("."))
    for m in WORD.finditer(text):
        w = m.group().lower()
        if w in NUMBER_WORDS and w not in UNCHECKED_NUMBER_WORDS:
            out.append(str(NUMBER_WORDS[w]))
    return out


class Corpus:
    """What a text may name: the words (case kept, and lower case) and the numbers of the given strings."""

    def __init__(self, texts: list):
        blob = unicodedata.normalize("NFC", "\n".join(t for t in texts if t))
        self.words = {_strip(m.group()) for m in WORD.finditer(blob)}
        self.lower = {w.lower() for w in self.words}
        self.numbers = set(numbers(blob))
        self.years = {int(n) for n in self.numbers if re.fullmatch(r"1[89]\d\d|20\d\d", n)}

    def has_name(self, word: str, opens: bool) -> bool:
        if word in self.words:
            return True
        # A hyphen or an apostrophe splits a token differently in two texts: "Abdul-Malik", "O'Gallagher".
        parts = re.findall(r"[^\W\d_]+", word)
        if len(parts) > 1 and all(p in self.words or not p[0].isupper() for p in parts):
            return True
        return opens and (word.lower() in COMMON or word.lower() in ordinary() or word.lower() in self.lower)

    def has_number(self, n: str, decade: bool = False) -> bool:
        if n in self.numbers:
            return True
        if decade and re.fullmatch(r"\d{3}0", n):  # "the 1960s": a year of that decade is in the pack
            return any(int(n) <= y <= int(n) + 9 for y in self.years)
        return False


def _decades(text: str) -> set:
    return {m.group(1) for m in re.finditer(r"\b(\d{3}0)s\b", text)} | {"19" + m.group(1) for m in re.finditer(r"(?<![\d])['’](\d0)s\b", text)}


def held(text: str, corpus: Corpus) -> list:
    """The names and numbers of `text` that the corpus does not hold: [(kind, what)]."""
    miss = []
    for w, opens in name_tokens(text):
        if not corpus.has_name(w, opens) and ("name", w) not in miss:
            miss.append(("name", w))
    decades = _decades(text)
    for n in numbers(re.sub(r"(?<![\d])['’](\d0)s\b", r"19\1s", text)):
        if not corpus.has_number(n, decade=n in decades) and ("number", n) not in miss:
            miss.append(("number", n))
    return miss


def pack_corpus(pack: dict, extra: list | None = None) -> Corpus:
    """Everything the writer saw: the facts, the claims, their quotes, and the bibliographic lines of the sources.
    `extra` adds what one call saw beside the pack: the section map of a track."""
    f = pack["facts"]
    texts = [f["title"], f["artist"], f["recorded"], f["label"], str(f.get("year") or ""), f.get("recorded_on") or ""]
    texts += [t["title"] for t in f["tracks"]] + [str(t["minutes"]) for t in f["tracks"]]
    for p in f["players"] + f.get("staff", []):
        texts += [p["name"]] + p["roles"]
    for c in pack["claims"]:
        texts += [c["text"], c.get("moment") or ""] + [s["quote"] for s in c["support"]] + [s.get("speaker") or "" for s in c["support"]]
    for s in pack["sources"].values():
        texts += [s.get("author", ""), s.get("title", ""), s.get("venue", ""), str(s.get("year") or "")]
    return Corpus(texts + list(extra or []))


SINGLE_QUOTED = re.compile(r"(?<!\w)[‘']([A-Z][^’'\n]{1,60})[’'](?!\w)")   # a reader writes 'My Favorite Things'
SMALL_WORDS = set("a an and as at by for from in into of on or the to with".split())


def title_key(s: str) -> str:
    """A title as the check compares it: lower case, one apostrophe, no punctuation at the end ("My Favorite Things,")."""
    return content.norm(s).replace("’", "'").replace("‘", "'").strip(" .,;:!?'\"").strip()


def _title_like(span: str) -> bool:
    words = re.findall(r"[^\W\d_][\w'’]*", span)
    return bool(words) and len(words) <= 10 and all(w[0].isupper() or w.lower() in SMALL_WORDS for w in words) and words[0][0].isupper()


def pack_titles(pack: dict) -> set:
    """The titles that the claims and quotes of the pack print in quotation marks: a panel of a tag names tracks of
    records it has no facts about ("Chasin' the Trane")."""
    out = set()
    for c in pack["claims"]:
        for text in [c["text"]] + [x["quote"] for x in c["support"]]:
            spans = [(m.group(1) or m.group(2)).strip() for m in QUOTED.finditer(text)] + SINGLE_QUOTED.findall(text)
            out |= {title_key(x) for x in spans if _title_like(x)}
    return out


def _in_quote(span: str, quote: str) -> bool:
    return sources.find(span, quote) is not None


def quoted(text: str) -> list:
    return [(m.group(1) or m.group(2)).strip() for m in QUOTED.finditer(text)]


def _sentence(text: str, at: int) -> str:
    a = max(text.rfind(". ", 0, at), text.rfind("\n", 0, at)) + 1
    b = text.find(". ", at)
    return text[a : b + 1 if b >= 0 else len(text)].strip()


def _blank(m) -> str:
    """Spaces in place of a quoted span. A span that ends its sentence leaves the full stop: the next word opens one."""
    inner = (m.group(1) or m.group(2)).rstrip()
    return " " * (len(m.group()) - 1) + ("." if inner[-1:] in ".!?" else " ")


def check(text: str, pack: dict, limit: int | None = None, corpus: Corpus | None = None) -> dict:
    """Returns {ok, words, problems: [{kind, what, where}], lifts: [{quote, source}]}."""
    text = unicodedata.normalize("NFC", text or "")
    corpus = corpus or pack_corpus(pack)
    problems, lifts = [], []

    def add(kind, what, at=None):
        problems.append({"kind": kind, "what": what, "where": _sentence(text, at) if at is not None else ""})

    n = words(text)
    if limit is not None and n > limit:
        add("limit", f"{n} words; the limit is {limit}")
    if not text.strip():
        add("limit", "the text is empty")

    # Quotation marks: a title of the record, or verbatim words of a pack quote.
    titles = {title_key(pack["facts"]["title"])} | {title_key(t["title"]) for t in pack["facts"]["tracks"]} | pack_titles(pack)
    all_quotes = [(s["quote"], s["source"], c["id"]) for c in pack["claims"] for s in c["support"]]
    for m in QUOTED.finditer(text):
        span = (m.group(1) or m.group(2)).strip()
        if title_key(span) in titles:
            continue
        hit = next(((q, sid, cid) for q, sid, cid in all_quotes if _in_quote(span, q)), None)
        if hit:
            if len(span.split()) >= LIFT_WORDS:
                lifts.append({"quote": span, "source": hit[1], "claim": hit[2]})
        elif len(span.split()) >= LIFT_WORDS or not _short_ok(span, pack):
            add("quote", f"not verbatim in a quote of the pack: “{span}”", m.start())

    # Names and numbers, outside the verbatim quotes (those are checked above).
    bare = QUOTED.sub(_blank, text)
    for kind, what in held(bare, corpus):
        at = bare.find(what)
        add(kind, what, at if at >= 0 else None)

    if content.cited(bare) or re.search(r"\([^()]*\b(?:1[89]|20)\d\d[a-z]?(?:,\s*(?:pp?\.|ch\.)[^()]*)?\)", bare):
        add("citation", "a citation stands in the sentence; the sources stand at the foot")

    # A title may carry a mark of its own ("Out to Lunch!", the label "impulse!"), or a word that the style rules
    # refuse in running text ("Journey in Satchidananda"): a name is no rhetoric.
    plain = bare
    named = [pack["facts"]["title"]] + [t["title"] for t in pack["facts"]["tracks"]]
    named += [x for r in pack["facts"].get("records") or [] for x in (r["title"], r.get("label") or "")]
    for t in sorted({t for t in named if t}, key=len, reverse=True):
        if re.search(r"[?!]", t) or any((rx.search(t) if isinstance(rx, re.Pattern) else re.search(rx, t, re.I)) for rx in STYLE.values()):
            plain = re.sub(re.escape(t), lambda m: re.sub(r"[^\W\d_]|[?!]", "x", m.group()), plain, flags=re.I)
    for name, rx in STYLE.items():
        for m in (rx.finditer(plain) if isinstance(rx, re.Pattern) else re.finditer(rx, plain, re.I)):
            add("style", f"{name}: “{m.group().strip()}”", m.start())
    said = " ".join(q for q, _, _ in all_quotes).lower()
    for m in re.finditer(TELEOLOGY, plain, re.I):
        if m.group().lower() not in said:
            add("style", f"teleology: “{m.group()}” (no quote of the pack says it)", m.start())
    return {"ok": not problems, "words": n, "problems": problems, "lifts": lifts}


def _short_ok(span: str, pack: dict) -> bool:
    """A short span in quotation marks (a nickname, a term) must stand somewhere in the pack."""
    needle = content.norm(span)
    return any(needle in content.norm(c["text"]) for c in pack["claims"])


def tell(problems: list) -> str:
    """The problems as lines for the writer's second call."""
    return "\n".join(f"- {p['kind']}: {p['what']}" + (f" — in: {p['where']}" if p["where"] else "") for p in problems)


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["ordinary"]:
        found = build_ordinary()
        ORDINARY_FILE.write_text("\n".join(found) + "\n")
        print(f"{len(found)} ordinary words -> {ORDINARY_FILE}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
