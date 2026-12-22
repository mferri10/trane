"""The critical layer: what the stored literature says that joins two records.

Factors:
  quote      a stored quote about one record names the other (or, between tracks, a quote on a track names a track)
  passage    stored texts name both records within `NAME_WINDOW` characters, in a sentence and not in a list:
             one count per independent source
  contrast   the same quotes and passages, when the text sets the two against each other: oppositional
  terms      stored quotes describe both records with the same term (vamp, pedal point), weighted by how rare it is

`pool()` finds the linking quotes and passages by code (`texts.py` holds the name rules). The quote or the
passage is the evidence, and it stays on the factor with its source and the stance of that source.

**The reading.** A bounded call (`classify.py`) reads each linking quote or passage first and says what it states:
`likens`, `contrasts`, `groups`, only `names` both, or `misread` (a title stands for something else). A text that
states a relation counts `STATED`; one that only names both counts little (`NAMED`); a misread, and a text that
nobody has read yet, make no factor. The reading never makes a link. The readings live in the table `classes` of the
store, so the engine itself runs with no model. `data.said` of a factor holds what each text says, in one line, with
its verbatim words. With `USE_CLASSES` off, every link is aligned (`UNREAD`): this is the engine with no model at all.
"""

import collections
import hashlib
import itertools

from trane.v2 import store
from trane.v2.connect import settings as S
from trane.v2.connect import texts
from trane.v2.connect.core import Library, factor, listing, noisy_or, rarity, title

LAYER = "critical"
RELATIONS = store.READ_RELATIONS
STATED = ("likens", "contrasts", "groups")      # the text states a relation between the two
STATES = (*STATED, "misread")                   # these need words of the text that show them


def key(a: str, b: str, text: str) -> str:
    """The key of one linking text for one pair: the class of a model is stored under it."""
    return hashlib.sha1(f"{a}|{b}|{texts.norm(text)}".encode()).hexdigest()[:20]


def _item(lib, kind, ref, source, text, pages="", about=None, gap=0) -> dict:
    s = lib.sources.get(source) or {}
    return {"kind": kind, "ref": ref, "source": source, "family": texts.family(lib, source), "text": text, "pages": pages,
            "about": about, "gap": gap, "stance": s.get("stance", "unset"), "author": s.get("author") or s.get("venue") or (f"“{s['title']}”" if s.get("title") else source),
            "year": s.get("year")}


def pool(lib: Library, names: texts.Names | None = None, db=None) -> dict:
    """(grain, a, b) -> the linking quotes and passages of the pair, a < b. One passage per independent source:
    the one where the two names stand closest."""
    names = names or texts.Names(lib)
    out = collections.defaultdict(list)
    records = sorted(lib.records)

    # ---- a stored quote about one record that names another record, or a track of another record
    for q in lib.quotes:
        a = q["record"]
        if not a or q["source"] not in lib.sources or q["id"].startswith("credit:"):
            continue   # the words behind a credit from a text (`text_credits.py`) are no reading of the record
        for b in records:
            if b == a:
                continue
            if names.spans(b, q["quote"]) and (names.plain[b] or names.has_person(b, q["quote"]) or names.same_artist(a, b)):
                out[("record", *sorted((a, b)))].append(_item(lib, "quote", f"quote:{q['id']}", q["source"], q["quote"], q["page"], about=a))
            if q["track"]:
                for slug in names.names_tracks(b, q["quote"]):
                    out[("track", *sorted((q["track"], f"{b}/{slug}")))].append(
                        _item(lib, "quote", f"quote:{q['id']}", q["source"], q["quote"], q["page"], about=q["track"]))

    # ---- two records named close together in a stored text
    own = db is None
    db = db or texts.open_index()
    if db is not None:
        try:
            named = collections.defaultdict(dict)   # chunk id -> {record: spans}
            chunk = {}
            for rid in records:
                for c in texts.chunks(db, texts.variants(lib.records[rid]["title"]), lib):
                    spans = names.names_record(rid, c["text"])
                    if spans:
                        named[c["id"]][rid] = spans
                        chunk[c["id"]] = c
        finally:
            if own:
                db.close()
        best: dict = {}
        for cid, recs in named.items():
            c = chunk[cid]
            for a, b in itertools.combinations(sorted(recs), 2):
                gap, sa, sb = min(((max(x[0], y[0]) - min(x[1], y[1])), x, y) for x in recs[a] for y in recs[b])
                if gap < 0 or gap > S.NAME_WINDOW:
                    continue   # one title inside the other, or too far apart
                start, end = min(sa[0], sb[0]), max(sa[1], sb[1])
                inside = sum(1 for spans in recs.values() if any(start <= s[0] and s[1] <= end for s in spans))
                if inside >= S.LIST_LIMIT:
                    continue   # a list of records, not a statement
                words = texts.sentences(c["text"], start, end, S.SNIPPET_WORDS)
                if texts.prose_share(words) < S.PROSE_MIN:
                    continue   # an index, a discography, a list of titles
                item = _item(lib, "passage", f"source:{c['source']}", c["source"], words, c["pages"], gap=gap)
                slot = ("record", a, b, item["family"])
                if slot not in best or (gap, c["source"], c["n"]) < best[slot][0]:
                    best[slot] = ((gap, c["source"], c["n"]), item)
        for (grain, a, b, _), (_, item) in sorted(best.items(), key=lambda kv: (kv[0][:3], kv[1][0])):
            out[(grain, a, b)].append(item)
    return out


def _read(item: dict, a: str, b: str, classes: dict | None) -> tuple:
    """(strength, reading or None) of one linking text. With no readings in use: the link as code found it. A misread
    and a text that nobody has read give 0."""
    if classes is None:
        return S.UNREAD[item["kind"]], None
    c = classes.get(key(a, b, item["text"]))
    if c is None or c["relation"] == "misread":
        return 0.0, c
    return (S.STATED if c["relation"] in STATED else S.NAMED[item["kind"]]), c


def _shown(items: list) -> list:
    return [{k: i[k] for k in ("source", "author", "year", "pages", "text", "stance") if i.get(k) not in (None, "")}
            | ({"class": i["class"]["relation"], "words": i["class"]["words"], "classed_by": i["class"]["model"]} if i.get("class") else {})
            for i in items[:S.PASSAGES_KEPT]]


def _said(items: list) -> list:
    """What each text says about the pair: the line of the reader, the verbatim words, the source and its stance."""
    return [{"relation": i["class"]["relation"], "line": i["class"].get("said", ""), "words": i["class"]["words"], "ref": i["ref"]}
            | {k: i[k] for k in ("source", "author", "year", "pages", "stance") if i.get(k) not in (None, "")}
            for i in items[:S.PASSAGES_KEPT] if i.get("class")]


def _line_of(items: list) -> str:
    """The line of a factor whose first text states a relation: who says it, and what. A likeness comes before a group."""
    first = items[0]
    what = first["class"].get("said") or f"“{first['class']['words']}”"
    more = sum(1 for i in items if i["class"]["relation"] in STATED) - 1
    return f"{first['author']}: {what.rstrip('.')}" + (f" (and {more} more source{'s' if more > 1 else ''})" if more else "")


def factors(lib: Library, classes: dict | None = None, links: dict | None = None) -> list:
    """The critical factors. `classes` maps `key()` to {relation, words, said, model}; None runs with no reading."""
    links = pool(lib) if links is None else links
    out = []
    for (grain, a, b), items in sorted(links.items()):
        for i in items:
            i["weight"], i["class"] = _read(i, a, b, classes)
        items = [i for i in items if i["weight"]]
        apart = [i for i in items if i["class"] and i["class"]["relation"] == "contrasts"]
        alike = [i for i in items if i not in apart]
        by_kind = collections.defaultdict(list)
        for i in sorted(alike, key=lambda i: (-i["weight"], not (i["class"] or {}).get("said"), (i["class"] or {}).get("relation") != "likens", i["gap"], i["ref"])):
            by_kind[i["kind"]].append(i)
        for i_kind in ("quote", "passage"):
            mine = by_kind.get(i_kind) or []
            if not mine:
                continue
            fams = collections.OrderedDict()
            for i in mine:
                fams.setdefault(i["family"], i)
            each = list(fams.values())
            authors = listing(list(dict.fromkeys(i["author"] for i in each)))
            if each[0]["class"] and each[0]["class"]["relation"] in STATED:
                line = _line_of(each)
            elif i_kind == "quote":
                about = mine[0]["about"]
                other = b if about == a else a
                named = title(lib, grain, other)
                if named == title(lib, grain, about):   # two tracks of one title: "Bemsha Swing" and "Bemsha Swing"
                    named = f"the one on {title(lib, 'record', lib.record_of(other))}"
                line = f"{authors}, on {title(lib, grain, about)}, name{'' if len(fams) > 1 else 's'} {named}"
            else:
                n = len(fams)
                line = f"{n} independent source{'s' if n > 1 else ''} name{'' if n > 1 else 's'} both in one passage: {authors}"
            out.append(factor(LAYER, grain, a, b, i_kind, noisy_or(i["weight"] for i in each), [i["ref"] for i in each][:8], line, family="named",
                              data={"sources": len(fams), "passages": _shown(each)} | ({"said": _said(each), "classed": True} if classes is not None else {})))
        if apart:
            fams = collections.OrderedDict()
            for i in sorted(apart, key=lambda i: (not i["class"].get("said"), i["gap"], i["ref"])):
                fams.setdefault(i["family"], i)
            each = list(fams.values())
            out.append(factor(LAYER, grain, a, b, "contrast", noisy_or(i["weight"] for i in each), [i["ref"] for i in each][:8],
                              _line_of(each), direction="oppositional", family="contrast",
                              data={"sources": len(fams), "passages": _shown(each), "said": _said(each), "classed": True}))

    # ---- the same term on both records, from stored quotes
    terms = {tag: on for tag, on in lib.tagged("term", origin="quote").items() if 2 <= len(on) <= S.TERM_MAX_SHARE * lib.n}
    shared = collections.defaultdict(list)
    for tag, on in sorted(terms.items()):
        for x, y in itertools.combinations(sorted(on), 2):
            shared[(x, y)].append((rarity(len(on), lib.n) ** S.TERM_POWER, tag))
    for (x, y), found in sorted(shared.items()):
        found.sort(key=lambda f: (-f[0], f[1]))
        found = [f for f in found if S.TERM_UNIT * f[0] >= S.FACTOR_MIN]
        if not found:
            continue
        strength = min(S.TERMS_CAP, noisy_or(S.TERM_UNIT * r for r, _ in found))
        names_ = [lib.tags[t]["name"] for _, t in found]
        evidence = [f"tagging:{terms[t][side][0]}" for _, t in found[:4] for side in (x, y)]
        out.append(factor(LAYER, "record", x, y, "terms", strength, evidence,
                          f"stored quotes describe both with the term{'s' if len(found) > 1 else ''} {listing([n.lower() for n in names_], 4)}",
                          family="terms", data={"terms": [{"tag": t, "name": lib.tags[t]["name"], "records": len(terms[t])} for _, t in found]}))
    return out
