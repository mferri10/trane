"""A credit from a stored text: a player whom a text places on a record, and whom the discography does not hold.

The readings of the linking texts (`classify.py`, the table `classes`) state facts about a record, each with its
verbatim words. `write()` turns the player facts into credits. The rules:
  - the discography goes first: a person who already plays on the record gets no second credit;
  - one text is enough when the discography holds no player for the record; else two independent sources must say so
    (Marco, 2026-12-22: a new name in a full line-up is often an error);
  - the name must resolve to one person tag, by the name rule of the import (`import_legacy.same_person`), and it has
    two words at least: a surname alone may be anybody's;
  - the text must state the instrument, and its words must stand in the stored text of the source.
What fails is listed with the reason, not made.

A credit keeps its text as a quote of the store (`credit:<record>:<person>:<source>`), and its fact is `quote:<id>`.
The credits are derived: `write()` drops them and makes them again from the table `classes`, at each run of the engine
and of the classifier. So an import that writes the legacy records again does not lose them.
"""

import collections
import json
import re

from trane import sources as stored
from trane.v2 import musicbrainz as mb
from trane.v2 import store
from trane.v2.connect import settings as S
from trane.v2.connect import texts
from trane.v2.import_legacy import same_person

PREFIX = "credit:"   # the quotes of this module. They are no reading of a record: the critical layer skips them
FORMS = {"sax": "saxophone", "saxophonist": "saxophone", "saxes": "saxophone", "saxist": "saxophone", "pianist": "piano", "drummer": "drums",
         "drum": "drums", "bassist": "bass", "trumpeter": "trumpet", "trombonist": "trombone", "flautist": "flute", "flutist": "flute",
         "clarinetist": "clarinet", "clarinettist": "clarinet", "guitarist": "guitar", "organist": "organ", "percussionist": "percussion",
         "vibraphonist": "vibraphone", "vibes": "vibraphone", "vibist": "vibraphone", "altoist": "alto saxophone", "tenorist": "tenor saxophone",
         "cellist": "cello", "violinist": "violin", "harpist": "harp", "vocalist": "vocals", "singer": "vocals", "keys": "keyboards"}
SAME = {"vocals": ("voc", "sing", "sang", "voice"), "saxophone": ("sax", "tenor", "alto", "soprano", "baritone"),
        "keyboards": ("key",), "vibraphone": ("vib",)}


def names_person(name: str, words: str) -> bool:
    """True when the words hold the surname of the person."""
    last = mb.norm(name).split()[-1:]
    return bool(last) and last[0] in mb.norm(words).split()


def instrument(role: str, words: str) -> str:
    """The instrument as a credit prints it, or "" when the words do not state one."""
    role = " ".join(FORMS.get(w, w) for w in re.sub(r"[^\w\s,/-]", " ", role.lower()).split())
    if not role:
        return ""
    low = words.lower()
    last = re.findall(r"\w+", role)[-1]
    return role if any(p in low for p in SAME.get(last, (last[:4],))) else ""


def found(conn) -> tuple[list, list]:
    """(credits, refused) from the readings: a credit is {record, track, tag, name, role, by}, `by` its texts, one per
    independent source; a refusal is {record, name, why, words}."""
    from trane.v2.connect import social
    from trane.v2.connect.core import Library

    lib = Library(conn)
    lib.credits = [c for c in lib.credits if not c["fact"].startswith("quote:")]
    plays = {rid: {t for t, p in who.items() if p["roles"]} for rid, who in social.people(lib).items()}
    persons = [t for t in lib.tags.values() if t["type"] == "person"]
    sources_of = {r["id"]: r["source"] for r in conn.execute("SELECT id, source FROM quotes")}
    out, refused = collections.defaultdict(dict), {}

    def no(f, why):
        refused.setdefault((f["record"], f["value"], why), {"record": f["record"], "name": f["value"], "why": why, "words": f["words"]})

    text = {}
    for c in conn.execute("SELECT key, ref, pages, facts FROM classes ORDER BY key"):
        kind, _, rest = c["ref"].partition(":")
        sid = sources_of.get(rest) if kind == "quote" else rest
        for f in json.loads(c["facts"]):
            if f["kind"] != "player" or f["record"] not in lib.records:
                continue
            hits = [t for t in persons if same_person(f["value"], t["name"])]
            exact = [t for t in hits if mb.norm(t["name"]) == mb.norm(f["value"])]
            hits = exact if len(exact) == 1 else hits
            if len(hits) == 1 and hits[0]["id"] in plays.get(f["record"], set()):
                continue   # the discography says it already
            if len(mb.norm(f["value"]).split()) < 2:
                no(f, "a surname alone")
            elif not hits:
                no(f, "no person tag")
            elif len(hits) > 1:
                no(f, "more than one person tag")
            elif not f.get("instrument"):
                no(f, "no instrument in the words")
            elif sid not in lib.sources:
                no(f, "the source is gone")
            else:
                if sid not in text:
                    text[sid] = stored.text_of(sid) or ""
                if stored.find(f["words"], text[sid]) is None:
                    no(f, "the words are not in the stored text")
                    continue
                track = f["track"] if f["track"] in lib.tracks else None
                slot = out[(f["record"], track, hits[0]["id"])]
                slot.setdefault(texts.family(lib, sid), {"source": sid, "words": f["words"], "pages": c["pages"], "role": f["instrument"],
                                                         "name": hits[0]["name"], "value": f["value"]})
    credits = []
    for (record, track, tag), by in sorted(out.items(), key=lambda kv: (kv[0][0], kv[0][1] or "", kv[0][2])):
        need = S.CREDIT_SOURCES if plays.get(record) else 1
        if len(by) < need:
            first = next(iter(by.values()))
            no({"record": record, "value": first["value"], "words": first["words"]}, f"one source, and the discography has a line-up without this name")
            continue
        roles = collections.Counter(b["role"] for b in by.values())
        credits.append({"record": record, "track": track, "tag": tag, "name": next(iter(by.values()))["name"],
                        "role": roles.most_common(1)[0][0], "by": list(by.values())})
    return credits, sorted(refused.values(), key=lambda r: (r["record"], r["name"], r["why"]))


def write(conn, log=print) -> dict:
    """Make the credits from texts again, inside the caller's transaction."""
    credits, refused = found(conn)
    conn.execute(f"DELETE FROM credits WHERE fact LIKE 'quote:{PREFIX}%'")
    conn.execute(f"DELETE FROM taggings WHERE origin_ref LIKE 'quote:{PREFIX}%'")
    conn.execute(f"DELETE FROM quotes WHERE id LIKE '{PREFIX}%'")
    for c in credits:
        for b in c["by"]:
            qid = f"{PREFIX}{c['track'] or c['record']}:{c['tag'].split(':', 1)[1]}:{b['source']}"
            conn.execute("INSERT INTO quotes (id, source, quote, page, why, record, track, found) VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
                         (qid, b["source"], b["words"], b["pages"], f"{c['name']} plays {c['role']}", c["record"], c["track"]))
            conn.execute("INSERT INTO credits (record, track, tag, role, fact) VALUES (?, ?, ?, ?, ?)",
                         (c["record"], c["track"], c["tag"], c["role"], f"quote:{qid}"))
            store.add_tagging(conn, c["tag"], c["record"], "quote", f"quote:{qid}", c["track"])
        log(f"credit from {len(c['by'])} text(s): {c['name']}, {c['role']}, on {c['track'] or c['record']}")
    return {"credits": len(credits), "refused": len(refused)}
