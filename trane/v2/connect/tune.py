"""The tune layer: the two tracks play one tune, or one tune stands on the chords of the other.

Factors, all aligned, between tracks and (weaker) between their records:
  work:<mbid>      the same MusicBrainz work on both tracks. The work id says it, never the title: Coltrane's
                   "Saturn" and Sun Ra's "Saturn" are two works
  composer:<slug>  between records only: a large share of the tracks of each record plays works by one composer
                   (`work_credits`, from MusicBrainz or a hand-made link). Not when the composer leads both records
  contrafact       a stored text says that the tune of one track stands on the chords of the tune of the other
                   (a contrafact is a new theme on the chords of an older tune)
  base:<tune>      stored texts say that both tunes stand on the chords of the same third tune ("I Got Rhythm")

The contrafact statements are found by code: a cue ("based on the chords of", "contrafact") with the title of a
track of the store before it and a title in quotation marks after it. The title before the cue counts only with the
artist of its record in the same passage: Parker's "Ko-Ko" is not Ellington's "Ko-Ko". The passage is the evidence.

A tune factor is audible: between tracks it carries a clip of the first statement of the theme of each.
"""

import collections
import itertools
import re

from trane.v2 import pack
from trane.v2.connect import clips
from trane.v2.connect import settings as S
from trane.v2.connect import social, texts
from trane.v2.connect.core import Library, factor, listing, title

LAYER = "tune"
SAME_BASE = 0.6          # of CONTRAFACT: two tunes on the chords of the same third tune
CUE = re.compile(
    r"contrafact|(?:based|built|written|composed|constructed|improvis\w+|workout|variation|variations|jam)\s+(?:up)?o(?:n|ver)\s+(?:the\s+)?"
    r"(?:chord(?:s|\s+changes|\s+progression|\s+sequence|\s+structure)?|changes|harmon\w+(?:\s+\w+)?|structure)\s+(?:of|to|from)"
    r"|(?:borrow\w*|takes?|took|uses?|used)\s+(?:the\s+)?(?:chords|changes|chord\s+changes)\s+(?:of|to|from)", re.I)
CUE_TERMS = ["contrafact", "chords of", "changes of", "changes to", "chord changes", "chord sequence", "chord progression",
             "harmonic structure", "harmonic progression", "structure of"]
AFTER = re.compile(r"^\W{0,3}(?:the\s+|a\s+|an\s+)?(?:(?:[A-Z][\w.]+\s+){1,3}?[\w.]+[’']s?\s+)?[“\"‘']([^“”\"]{3,50}?)[,.]?[”\"’'](?!\w)")
NAMED_CONTRAFACT = re.compile(r"([A-Z][\w’'.]*(?: [\w’'.]+){0,5}), an? (?:\w+ )?([A-Z][\w’']*(?: [\w’']+){0,5}) contrafact")


def _works(lib: Library) -> list:
    out = []
    on = collections.defaultdict(list)
    for track, works in lib.works.items():
        for w in works:
            on[w["mb_work"]].append((track, w["title"]))
    by_record = collections.defaultdict(list)
    for mbid, tracks in sorted(on.items()):
        for (x, tx), (y, _) in itertools.combinations(sorted(tracks), 2):
            if lib.record_of(x) == lib.record_of(y):
                continue   # two takes on one record
            name = tx or lib.tracks[x]["title"]
            pick = (clips.of_theme(lib, x), clips.of_theme(lib, y))
            out.append(factor(LAYER, "track", x, y, f"work:{mbid}", S.WORK_TRACK, [f"mb:work/{mbid}"], f"both play “{name}”",
                              data={"work": mbid, "title": name}, clips=pick if all(pick) else None, audible=True))
            by_record[(lib.record_of(x), lib.record_of(y), mbid, name)].append((x, y))
    for (rx, ry, mbid, name), pairs in sorted(by_record.items()):
        out.append(factor(LAYER, "record", rx, ry, f"work:{mbid}", S.WORK_RECORD, [f"mb:work/{mbid}"], f"both play “{name}”",
                          data={"work": mbid, "title": name, "tracks": [list(p) for p in pairs]}, audible=True))
    return out


def _composers(lib: Library) -> list:
    """Two records whose tracks are, for a large share, tunes by one composer: *Reflections* and *Brilliant Corners*.

    A track counts once for a composer, also when it plays two of the composer's works. The tracks of a record with no
    work count in its total: a record is "4 of 5 tracks", not "4 of 4 known"."""
    on = collections.defaultdict(lambda: collections.defaultdict(dict))   # tag -> record -> track -> [facts]
    for track, works in lib.works.items():
        for w in works:
            for c in lib.writers.get(w["mb_work"], []):
                if c["role"] in S.COMPOSER_ROLES:
                    facts = on[c["tag"]][lib.record_of(track)].setdefault(track, [])
                    if c["fact"] not in facts:
                        facts.append(c["fact"])
    leads = {rid: {tag for tag, p in persons.items() if p["cls"] == "leader"} for rid, persons in social.people(lib).items()}
    out = []
    for tag, records in sorted(on.items()):
        side = {}
        for rid, tracks in records.items():
            n = len(lib.by_record[rid])
            if n and len(tracks) >= S.COMPOSER_MIN_TRACKS and len(tracks) / n >= S.COMPOSER_MIN:
                order = lib.by_record[rid]
                side[rid] = {"tracks": sorted(tracks, key=order.index), "of": n, "share": round(len(tracks) / n, 4)}
        name = lib.tags[tag]["name"]
        for x, y in itertools.combinations(sorted(side), 2):
            if tag in leads.get(x, ()) and tag in leads.get(y, ()):
                continue   # the same leader again: the social layer has it
            sx, sy = side[x], side[y]
            facts = [f for t in sx["tracks"] for f in records[x][t]] + [f for t in sy["tracks"] for f in records[y][t]]
            line = (f"{len(sx['tracks'])} of {sx['of']} tracks of {title(lib, 'record', x)} and {len(sy['tracks'])} of {sy['of']} "
                    f"of {title(lib, 'record', y)} are tunes by {name}")
            out.append(factor(LAYER, "record", x, y, f"composer:{tag.split(':', 1)[1]}", S.COMPOSER * min(sx["share"], sy["share"]),
                              facts, line, family="composer", data={"composer": tag, "name": name}, sides=(sx, sy)))
    return out


def discography(lib: Library) -> list:
    """The tune factors that the store's works make by themselves, with no stored text."""
    return _works(lib) + _composers(lib)


def statements(lib: Library, names: texts.Names, db) -> list:
    """What stored texts say about the chords of a track of the store:
    [{track, base (the words of the older tune), base_title, source, family, pages, text}]."""
    out = []
    by_words = collections.defaultdict(list)
    for t in lib.tracks.values():
        by_words[pack._words(t["title"])].append(t["id"])
    for c in texts.chunks(db, CUE_TERMS, lib):
        text = c["text"]
        here = [rid for rid in lib.records if names.artist[rid] and names.artist[rid].search(text)]
        found = []
        for m in CUE.finditer(text):
            before, after = text[max(0, m.start() - 160): m.start()], text[m.end(): m.end() + 110]
            t = AFTER.match(after)
            best = None
            for rid in here:
                for slug, rx in names.tracks[rid]:
                    hits = list(rx.finditer(before))
                    if hits and (best is None or hits[-1].end() > best[0]):
                        best = (hits[-1].end(), f"{rid}/{slug}")
            if t and best:
                found.append((best[1], t.group(1).strip(" ,."), max(0, m.start() - 160) + 0, m.end() + t.end()))
        for m in NAMED_CONTRAFACT.finditer(text):
            for track in by_words.get(pack._words(m.group(1)), []):
                if lib.record_of(track) in here:
                    found.append((track, m.group(2), m.start(), m.end()))
        for track, base_title, start, end in found:
            base = pack._words(base_title)
            if base and base != pack._words(lib.tracks[track]["title"]):
                out.append({"track": track, "base": base, "base_title": base_title, "source": c["source"], "family": texts.family(lib, c["source"]),
                            "pages": c["pages"], "text": texts.sentences(text, start, end, S.SNIPPET_WORDS)})
    return out


def _passages(items: list) -> list:
    fams = collections.OrderedDict()
    for i in sorted(items, key=lambda i: (i["source"], i["text"])):
        fams.setdefault(i["family"], i)
    return list(fams.values())


def _contrafacts(lib: Library, names: texts.Names, db) -> list:
    out = []
    said = collections.defaultdict(lambda: collections.defaultdict(list))   # track -> base words -> statements
    for s in statements(lib, names, db):
        said[s["track"]][s["base"]].append(s)
    by_words = collections.defaultdict(list)
    for t in lib.tracks.values():
        by_words[pack._words(t["title"])].append(t["id"])

    def shown(items):
        return [{k: i[k] for k in ("source", "pages", "text")} for i in items[:S.PASSAGES_KEPT]]

    def who(items):
        return listing(list(dict.fromkeys((lib.sources[i["source"]].get("author") or i["source"]) for i in items)))

    # one tune stands on the chords of a tune that another record plays
    for x, bases in sorted(said.items()):
        for base, items in sorted(bases.items()):
            items = _passages(items)
            for y in sorted(by_words.get(base, [])):
                if lib.record_of(y) == lib.record_of(x):
                    continue
                pick = (clips.of_theme(lib, x), clips.of_theme(lib, y))
                line = f"“{lib.tracks[x]['title']}” stands on the chords of “{lib.tracks[y]['title']}” ({who(items)})"
                refs = [f"source:{i['source']}" for i in items][:6]
                out.append(factor(LAYER, "track", x, y, "contrafact", S.CONTRAFACT, refs, line, family="chords",
                                  data={"new": x, "old": y, "sources": len(items), "passages": shown(items)},
                                  clips=pick if all(pick) else None, audible=True))
                out.append(factor(LAYER, "record", lib.record_of(x), lib.record_of(y), f"contrafact:{x.split('/')[1]}",
                                  S.CONTRAFACT * S.WORK_RECORD / S.WORK_TRACK, refs, line, family="chords",
                                  data={"new": x, "old": y, "sources": len(items), "passages": shown(items)}, audible=True))
    # two tunes stand on the chords of the same third tune
    on_base = collections.defaultdict(dict)
    for x, bases in said.items():
        for base, items in bases.items():
            if not by_words.get(base):
                on_base[base][x] = _passages(items)
    for base, tracks in sorted(on_base.items()):
        for x, y in itertools.combinations(sorted(tracks), 2):
            if lib.record_of(x) == lib.record_of(y):
                continue
            items = tracks[x] + tracks[y]
            name = tracks[x][0]["base_title"]
            pick = (clips.of_theme(lib, x), clips.of_theme(lib, y))
            refs = [f"source:{i['source']}" for i in items][:6]
            line = f"both stand on the chords of “{name}” ({who(items)})"
            out.append(factor(LAYER, "track", x, y, f"base:{base.replace(' ', '-')}", S.CONTRAFACT * SAME_BASE, refs, line, family="chords",
                              data={"base": name, "passages": shown(items)}, clips=pick if all(pick) else None, audible=True))
            out.append(factor(LAYER, "record", lib.record_of(x), lib.record_of(y), f"base:{base.replace(' ', '-')}:{x.split('/')[1]}:{y.split('/')[1]}",
                              S.CONTRAFACT * SAME_BASE * S.WORK_RECORD / S.WORK_TRACK, refs, line, family="chords",
                              data={"base": name, "tracks": [x, y], "passages": shown(items)}, audible=True))
    return out


def factors(lib: Library, names: texts.Names | None = None, db=None) -> list:
    out = discography(lib)
    own = db is None
    db = db or texts.open_index()
    if db is not None:
        try:
            out += _contrafacts(lib, names or texts.Names(lib), db)
        finally:
            if own:
                db.close()
    return out
