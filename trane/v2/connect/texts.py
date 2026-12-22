"""How the critical and the tune layer read stored words: which record or track a text names, and where.

A crude title match is wrong too often: "Body and Soul" is a tune that many records play, "Ko-Ko" is one tune of
Ellington and another of Parker, "Something Else" is two plain words. The rules, after `trane.v2.pack.matcher`:
  - a record is named when its title stands in the text (case kept) and a person of the record stands there too:
    the surname of the artist or of a player;
  - a title of three words or more that is no tune needs no person ("The Shape of Jazz to Come");
  - a track is named when its title stands in the text, in quotation marks when it is one word, with the surname
    of the artist of its record.
A stored text is read through the Ask index (`trane.ask.index`): passages of about 400 words. Only a source that
the store holds can be evidence, so a text with no row in `sources` is not read.
"""

import collections
import re

from trane import content
from trane import sources as stored
from trane.ask import index
from trane.v2 import pack
from trane.v2.connect.core import Library

SENTENCE_END = re.compile(r"(?<=[.!?…])[\"”’')\]]*\s+(?=[\"“‘'(\[]*[A-Z0-9])")


def variants(title: str) -> list:
    """The forms of a record title that a text may use: the whole title, and its head before a colon, a bracket or
    an exclamation mark ("Reflections: Steve Lacy Plays Thelonious Monk" is "Reflections")."""
    out = [title]
    for cut in (r"\s*\(", r":\s", r"!+\s"):
        head = re.split(cut, title, maxsplit=1)[0].strip()
        if head and head not in out:
            out.append(head)
    return out


class Names:
    """The names of the library: one matcher per record and per track."""

    def __init__(self, lib: Library):
        self.lib = lib
        self.facts = {rid: pack.facts(lib.conn, rid) for rid in lib.records}
        tunes = {pack._words(t["name"]) for t in lib.tags.values() if t["type"] == "tune"}
        track_titles = collections.Counter(pack._words(t["title"]) for t in lib.tracks.values())
        self.title, self.people, self.artist, self.plain, self.tracks = {}, {}, {}, {}, {}
        for rid, f in self.facts.items():
            forms = variants(f["title"])
            self.title[rid] = [pack._title_re(v, bare=True) for v in forms]
            artist = pack._surname_list([f["artist"]])
            side = [s for s in pack._surname_list([p["name"] for p in f["players"]]) if s not in artist]
            self.artist[rid] = pack._names_re(artist) if artist else None
            self.people[rid] = pack._names_re(artist + side) if artist + side else None
            words = pack._words(forms[-1])
            self.plain[rid] = len(words.split()) >= 3 and words not in tunes and words not in track_titles
            self.tracks[rid] = [(t["slug"], pack._title_re(t["title"], bare=False)) for t in f["tracks"]
                                if pack._words(t["title"]) != pack._words(f["title"]) and len(t["title"]) > 3]

    def spans(self, rid: str, text: str) -> list:
        """Where the text names the title of the record: [(start, end)]. No person rule here."""
        out = []
        for rx in self.title[rid]:
            out += [m.span() for m in rx.finditer(text)]
        return sorted(set(out))

    def has_person(self, rid: str, text: str) -> bool:
        return bool(self.people[rid] and self.people[rid].search(text))

    def same_artist(self, a: str, b: str) -> bool:
        """True when the artist of one record is a person of the other: a quote about a Coltrane record that says
        "Giant Steps" means Coltrane's."""
        return bool(self.people[b] and self.people[b].search(self.facts[a]["artist"])) or \
            bool(self.people[a] and self.people[a].search(self.facts[b]["artist"]))

    def names_record(self, rid: str, text: str, around: str | None = None) -> list:
        """The spans where `text` names the record, by the rules above. `around` is the wider text that may hold the
        person (the whole passage around a window)."""
        found = self.spans(rid, text)
        if not found:
            return []
        if self.plain[rid] or self.has_person(rid, around if around is not None else text):
            return found
        return []

    def names_tracks(self, rid: str, text: str) -> list:
        """The slugs of the tracks of the record that the text names, with the artist of the record in the text."""
        if not (self.artist[rid] and self.artist[rid].search(text)):
            return []
        return [slug for slug, rx in self.tracks[rid] if rx.search(text)]


def sentences(text: str, start: int, end: int, most_words: int) -> str:
    """The sentences of `text` that hold the span, cut to `most_words` words around it. The span itself is never cut:
    it holds the two names, and a text without them says nothing about the pair (trane-a105)."""
    cuts = [0] + [m.end() for m in SENTENCE_END.finditer(text)] + [len(text)]
    a = max(c for c in cuts if c <= start)
    b = min(c for c in cuts if c >= end)
    out = text[a:b].strip()
    words = out.split()
    if len(words) <= most_words:
        return " ".join(words)
    # Too long: keep the whole span, and as many words on each side as the limit leaves.
    first = len(text[a:start].split())
    if start > a and not text[start - 1].isspace() and first:
        first -= 1   # the span starts inside a word ("(Karma"): that word stays whole
    last = len(text[a:end].split())
    size = max(most_words, last - first)
    lo = max(0, min(len(words) - size, first - (size - (last - first)) // 2))
    cut = " ".join(words[lo:lo + size])
    return ("… " if lo else "") + cut + (" …" if lo + size < len(words) else "")


def prose_share(text: str) -> float:
    """The share of the words of a text that are plain lower-case words. A sentence is mostly such words; a list of
    titles, an index or a discography is mostly names and numbers."""
    tokens = re.findall(r"[^\W_]+", text)
    return sum(1 for t in tokens if t.isalpha() and t.islower()) / len(tokens) if tokens else 0.0


def family(lib: Library, sid: str) -> str:
    """Two sources of one family are not independent: the same author. (`trane.v2.pack.family`.)"""
    author = content._author_key((lib.sources.get(sid) or {}).get("author") or "").lower()
    return f"author:{author}" if author else f"source:{sid}"


def open_index():
    """The Ask index, or None when it is not built: then no passage is read."""
    if not index.INDEX.exists():
        return None
    db = index.connect()
    try:
        db.execute("SELECT 1 FROM chunks LIMIT 1")
    except Exception:  # noqa: BLE001
        db.close()
        return None
    return db


def phrase(words: str) -> str | None:
    w = re.findall(r"\w+", words)
    return '"' + " ".join(w) + '"' if w else None


def chunks(db, phrases: list, lib: Library) -> list:
    """The passages of the index that hold one of the phrases, from sources that the store holds:
    [{id, source, pages, text}], in a stable order."""
    terms = " OR ".join(dict.fromkeys(p for p in (phrase(x) for x in phrases) if p))
    if not terms:
        return []
    rows = db.execute("SELECT c.id, c.source, c.n, c.page_from, c.page_to, c.text FROM fts JOIN chunks c ON c.rowid = fts.rowid "
                      "WHERE fts MATCH ? ORDER BY c.source, c.n", (terms,))
    return [{"id": r["id"], "source": r["source"], "n": r["n"], "pages": index.pages(dict(r)), "text": r["text"]}
            for r in rows if r["source"] in lib.sources]


def norm(text: str) -> str:
    return stored.norm(text)
