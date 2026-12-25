"""The one model call of the connection engine: what a linking quote or passage says about two records.

Code finds every link of the critical layer (`critical.pool`). This call only reads one such text and answers:
  relation   likens, contrasts, groups (one set, with a stated reason), names (both stand there, no relation), or
             misread (a title stands for something else: a person, a tune played elsewhere, a venue)
  words      the words of the text that carry it, verbatim
  said       one line: what the text says about the pair
  facts      a player with the instrument, a date or a place that the text states about one of the two records
The text is the evidence; the factor says that a model read it. A reply counts only when the words it points at
stand in the text: the model may not add from memory. A misread makes no factor, and a text that is not read yet
makes none.

    uv run python -m trane.v2.connect classify [--budget USD] [--model ID] [--dry-run] [--again RELATION|all]

The readings go into the table `classes` of the store, under `critical.key()`. A text that has one is not sent
again, so the call runs again at each ingest for the new links only. The engine reads the table and calls no model.
A player that a text states can become a credit (`text_credits.py`); a new player can let the name rules find a new
link, so the run looks for unread texts again until there are none.
The spend goes to the ledger `data/v2/connect-ledger.jsonl`. The run stops before it crosses the budget: the first
call shows the price of one call, and each round after it is as large as the budget still allows.
"""

import concurrent.futures
import re

from trane import sources as stored
from trane.ask import model
from trane.v2 import ledger as ledger_mod
from trane.v2 import provider, store
from trane.v2.connect import critical, text_credits
from trane.v2.connect import settings as S
from trane.v2.connect.core import Library

LEDGER = store.DIR / "connect-ledger.jsonl"
WORKERS = 32       # the calls wait on the network, not on the processor
ROUND = 96         # the most calls between two looks at the ledger
PASSES = 3         # new credits can open new links: the most looks for unread texts in one run
HAND = "hand"   # the `model` of a reading that a session corrected by hand: no run drops it
FACT_KINDS = ("player", "date", "place")
EMPTY = re.compile(r"\bno relation\b|\b(?:does|do) not (?:state|relate|compare)|\bwithout relating", re.I)   # a line that says nothing

SYSTEM = """You read one passage from the jazz literature. Code found the titles of two {things} in it, A and B. \
Say what the passage says about the two.

Use only the passage. Do not add what you know about the {things}. The passage may be cut at both ends, may come \
from a bad scan, and may be in any language. Write your own words in English.

Reply with one JSON object:
{{"relation": "...", "words": "...", "said": "...", "facts": [...]}}

"relation" is one of these. Test "misread" first.
- "misread": in this passage at least one of the two titles does not stand for the {thing}. It stands for a person \
("Pharoah" is the player Pharoah Sanders), a venue, a label, a book, a part of another title, another record with the \
same title, or a song as somebody else plays it, as it stands on another record, or as the artist plays it in a later \
concert. When the passage never names one of the two, that is a misread, unless the line "About" says that the passage \
is about it.
  It is no misread when the title is a piece, a suite, a motif or a set of chord changes that the artist of the {thing} \
made known on that {thing}, and the passage speaks about that music: "it opens with a quote from A Love Supreme", "the \
Giant Steps changes", "the way Coltrane reworked My Favorite Things", "titles such as A Love Supreme and Meditations \
imply a religious will". Then the title stands for the {thing}. In doubt between "misread" and another relation, take \
the other one: a misread deletes the link.
- "likens": the passage says that A and B are alike in something, or that one continues, repeats, answers in kind \
or grows out of the other.
- "contrasts": the passage sets A against B: how A differs from B, that one breaks with the other, or that one is \
better than the other. The difference must be between A and B themselves, not about only one of them or about a \
third thing. The order in time (one came out two weeks after the other) is no contrast.
- "groups": the passage puts both in one set and states what the members share: a style, a period of one artist's \
work, a cause, a quality, an influence. "Albums such as A and B reflect the political charge of Civil Rights" \
groups. What they share must be in the music, its idea or its effect. A list with no more than the artist, the \
date (also a famous year), the label, the sales, who wrote the liner notes, or general praise ("landmark recordings", \
"his best albums", "essential jazz records") only names, and so does a career told in order.
- "names": both stand in the passage for the {things}, and it states no relation between them.

"words": the words that show the relation, copied exactly from the passage, one unbroken piece, 25 words at most. \
For a misread: the words where the title stands for something else (empty when the title is not there). For \
"names": the words that come closest to saying something about the two, or empty.

"said": one plain sentence, 25 words at most, that tells a reader what the passage says about A and B together. \
Use the titles, never the letters A and B. State the content, not that a passage mentions them: "Both are named as sources for the modal playing of rock \
groups", not "The passage names both records". Never write "the passage". For "names": what the passage tells about the two, or \
empty when that is nothing. For a misread: what the title stands for.

"facts": what the passage states about the recording of A or of B, or an empty list. Only these kinds:
One fact for each player that the passage places on it: give them all.
- {{"about": "A", "kind": "player", "value": "<full name as the passage gives it>", "instrument": "<the instrument \
in plain English, e.g. tenor saxophone, drums>", "words": "..."}}: this person plays on this {thing}; the words hold the name and the instrument. Only when the \
passage says that the person plays on it. A person who is compared with it, who influenced it, who was in the band \
at another time or who played on another record is no player of it.
- {{"about": "A", "kind": "date", "value": "<the date or year of the recording>", "words": "..."}}
- {{"about": "A", "kind": "place", "value": "<the studio, venue or city of the recording>", "words": "..."}}
Each fact has its own "words", copied exactly from the passage, 25 words at most, and they hold the value. A \
misread can still state facts about the other {thing}."""


def messages(lib: Library, grain: str, a: str, b: str, text: str, about: str | None = None) -> list:
    """`about` is the side that a stored quote is about: the quote need not name it."""
    def name(x):
        r = lib.records[x if grain == "record" else lib.tracks[x]["record"]]
        year = f", {r['year']}" if r["year"] else ""
        if grain == "record":
            return f"the record “{r['title']}” by {r['artist']}{year}"
        return f"the track “{lib.tracks[x]['title']}” on the record “{r['title']}” by {r['artist']}{year}"
    thing = "record" if grain == "record" else "track"
    return [{"role": "system", "content": SYSTEM.format(things=thing + "s", thing=thing)},
            {"role": "user", "content": f"A: {name(a)}\nB: {name(b)}\n"
             + (f"About: the passage comes from a text about {'A' if about == a else 'B'}, and it is about {'A' if about == a else 'B'} "
                "also where it does not name it.\n" if about in (a, b) else "") + f"\nPassage:\n{text}"}]


def _clean(x) -> str:
    return " ".join(str(x or "").split())


def _titled(said: str, titles: dict) -> str:
    """The line with the titles where the model wrote the letters. An "A" that opens the line is an article, and one
    before a capital belongs to a title ("A Love Supreme", "The Creator Has A Master Plan")."""
    return re.sub(r"(?:(?<=[\w,;:] )A|\bB)\b(?!\.\w| [A-Z])", lambda m: titles.get(m.group(0), m.group(0)), said) if titles else said


def _strange(said: str, known: str) -> list:
    """The names and numbers of a line that stand neither in the text nor in the names of the pair: from memory."""
    have = {w.lower() for w in re.findall(r"\w+", known)}
    out = []
    for n, w in enumerate(re.findall(r"[^\W_]+(?:['’][^\W_]+)?", said)):
        base = re.sub(r"['’]s?$", "", w)
        bits = [b.lower() for b in re.findall(r"\w+", base)]
        if (any(ch.isdigit() for ch in w) or (w[0].isupper() and n > 0 and w not in ("A", "B", "I"))) and not all(b in have for b in bits):
            out.append(w)
    return out


def _facts(reply: dict, text: str, sides: dict) -> list:
    """The facts whose words stand in the text and hold the value. `sides` maps A and B to (record, track or None)."""
    out = []
    for f in reply.get("facts") or []:
        if not isinstance(f, dict):
            continue
        kind, value, words, about = _clean(f.get("kind")).lower(), _clean(f.get("value")), _clean(f.get("words")), _clean(f.get("about")).upper()
        if kind not in FACT_KINDS or about not in sides or not value or not words or stored.find(words, text) is None:
            continue
        if stored.find(value, words) is None and not (kind == "player" and text_credits.names_person(value, words) and stored.find(value, text) is not None):
            continue
        record, track = sides[about]
        row = {"kind": kind, "record": record, "track": track, "value": value, "words": words}
        if kind == "player":
            row["instrument"] = text_credits.instrument(_clean(f.get("instrument")), words)
        out.append(row)
    return out


def verified(reply: dict, text: str, sides: dict | None = None, names: str = "", titles: dict | None = None) -> dict:
    """The reading as the store keeps it. A relation or a misread with no words in the text falls back to "names".
    A line that holds a name or a number from outside the text is dropped: the words of the text stay."""
    relation, words, said = _clean(reply.get("relation")).lower(), _clean(reply.get("words")), _titled(_clean(reply.get("said")), titles or {})
    out = {"relation": relation, "words": words, "said": said, "facts": _facts(reply, text, sides or {})}
    refused = []
    if words and stored.find(words, text) is None:
        out["words"] = words = ""
        refused.append("the words are not in the passage")
    if relation not in critical.RELATIONS:
        out["relation"] = "names"
        refused.append(f"unknown relation {relation!r}")
    elif relation in critical.STATES and not words:
        out["relation"] = "names"
        refused.append(f"{relation} with no words")
    if out["relation"] != relation:
        out["said"] = ""   # the line speaks of a relation that did not hold
    elif relation == "names" and EMPTY.search(said):
        out["said"] = ""
    elif _strange(said, f"{text} {names}"):
        out["said"] = ""
        refused.append(f"the line holds what the passage does not: {', '.join(_strange(said, f'{text} {names}'))}")
    if refused:
        out["refused"] = "; ".join(dict.fromkeys(refused))
    return out


def pending(lib: Library, have: set, links: dict | None = None) -> list:
    """The linking texts that nobody has read yet: [{key, grain, a, b, ref, pages, about, text}]."""
    links = critical.pool(lib) if links is None else links
    out, seen = [], set()
    for (grain, a, b), items in sorted(links.items()):
        for i in sorted(items, key=lambda i: (i["kind"] != "quote", i["gap"], i["ref"])):
            k = critical.key(a, b, i["text"])
            if k not in have and k not in seen:
                seen.add(k)
                out.append({"key": k, "grain": grain, "a": a, "b": b, "ref": i["ref"], "pages": i["pages"], "about": i["about"], "text": i["text"]})
    return out


def spent(ledger=None) -> float:
    rows = ledger_mod.rows(ledger or LEDGER)
    return ledger_mod.total(rows)["all"]["usd"] if rows else 0.0


def read_one(lib: Library, item: dict, model_id: str, ledger=None, chat=None) -> dict:
    """One call, and what of its reply holds."""
    grain, a, b = item["grain"], item["a"], item["b"]
    msgs = messages(lib, grain, a, b, item["text"], item.get("about"))
    reply = ledger_mod.call(model_id, msgs, ledger=ledger, what="classify", record=f"{a}|{b}", chat=chat,
                            effort=provider.classifier_effort())
    side = lambda x: (x, None) if grain == "record" else (lib.record_of(x), x)  # noqa: E731
    title = lambda x: (lib.records if grain == "record" else lib.tracks)[x]["title"]  # noqa: E731
    return verified(reply, item["text"], {"A": side(a), "B": side(b)}, msgs[1]["content"].split("\n\nPassage:")[0], {"A": title(a), "B": title(b)})


def run(budget: float, model_id: str | None = None, db_path=None, ledger=None, chat=None, dry_run: bool = False, log=print,
        again: str | None = None) -> dict:
    """Read every linking text that has no reading, within the budget (USD, the whole ledger counts). `again` names
    a relation whose stored readings are dropped first, or `all` (after a change of the prompt); a reading by hand stays."""
    model_id = model_id or provider.model_of("classifier")
    ledger = ledger or LEDGER
    if again and not dry_run:
        with store.writer(db_path) as w:
            n = w.execute("DELETE FROM classes WHERE model != ? AND (? = 'all' OR relation = ?)", (HAND, again, again)).rowcount
        log(f"{n} readings ({again}) dropped: their texts are read again")
    counts = {"todo": 0, "done": 0, "failed": 0, "refused": 0} | dict.fromkeys(critical.RELATIONS, 0) | {"credits": 0, "stopped": ""}
    before = spent(ledger)
    for _ in range(1 if dry_run else PASSES):
        conn = store.reader(db_path)
        try:
            lib = Library(conn)
            have = {r[0] for r in conn.execute("SELECT key FROM classes")}
            todo = pending(lib, have)
        finally:
            conn.close()
        counts["todo"] += len(todo)
        log(f"{len(todo)} linking texts to read; {spent(ledger):.4f} USD spent so far of {budget:.2f}")
        if dry_run or not todo:
            break
        failed = _round(lib, todo, counts, before, budget, model_id, ledger, chat, db_path, log)
        if counts["stopped"] or failed == len(todo):
            break
        with store.writer(db_path) as w:
            counts["credits"] = text_credits.write(w, log=lambda m: None)["credits"]
    return counts


def _round(lib, todo, counts, before, budget, model_id, ledger, chat, db_path, log) -> int:
    def one(item):
        try:
            return item, read_one(lib, item, model_id, ledger, chat), ""
        except (model.ModelError, ledger_mod.ReplyError) as e:
            return item, None, str(e)[:200]

    failed = 0
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        start = 0
        while start < len(todo):
            cost = spent(ledger)
            # The first call shows the price of one call. After it, a round is as large as the budget still allows.
            each = (cost - before) / counts["done"] if counts["done"] else None
            size = 1 if each is None else min(ROUND, int((budget - cost) / each) if each > 0 else ROUND)
            if cost >= budget or size < 1:
                counts["stopped"] = f"the budget: {cost:.4f} of {budget:.2f} USD spent"
                break
            rows = list(pool.map(one, todo[start:start + size]))
            start += size
            with store.writer(db_path) as w:
                for item, got, err in rows:
                    if got is None:
                        failed += 1
                        counts["failed"] += 1
                        log(f"  failed {item['a']} | {item['b']}: {err}")
                        continue
                    counts["done"] += 1
                    counts[got["relation"]] += 1
                    counts["refused"] += 1 if got.get("refused") else 0
                    w.execute("INSERT OR REPLACE INTO classes (key, grain, a, b, ref, pages, text, relation, words, said, facts, model) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (item["key"], item["grain"], item["a"], item["b"], item["ref"], str(item["pages"] or ""), item["text"],
                               got["relation"], got["words"], got["said"], store.dumps(got["facts"]), model_id))
            log(f"  {counts['done']} read, {max(0, len(todo) - start)} left in this pass; {spent(ledger):.4f} USD")
    return failed
