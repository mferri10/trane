"""The one model call of the connection engine: what a linking quote or passage does with two records.

Code finds every link of the critical layer (`critical.pool`). This call only reads one such text and says if it
likens the two, contrasts them, or only names both. The text is the evidence; the factor says that a model
classed it. A reply counts only when the words it points at stand in the text: the model may not add from memory.

    uv run python -m trane.v2.connect classify [--budget USD] [--model ID] [--dry-run]

The classes go into the table `classes` of the store, under `critical.key()`. A text that has a class is not sent
again, so the call runs again at each ingest for the new links only. The engine reads the table and calls no model.
The spend goes to the ledger `data/v2/connect-ledger.jsonl`. The run stops before it crosses the budget: the first
call shows the price of one call, and each round after it is as large as the budget still allows.
"""

import concurrent.futures

from trane import sources as stored
from trane.ask import model
from trane.v2 import ledger as ledger_mod
from trane.v2 import store
from trane.v2.connect import critical
from trane.v2.connect import settings as S
from trane.v2.connect.core import Library

LEDGER = store.DIR / "connect-ledger.jsonl"
PER_PAIR = 8       # passages of one pair that get a class, the closest first; every quote gets one
WORKERS = 8
ROUND = 40         # the most calls between two looks at the ledger

SYSTEM = """You get one passage from the jazz literature and the names of two {things}, A and B. The passage names both. \
Say what the passage does with the two.

Reply with one JSON object: {{"relation": "likens" | "contrasts" | "names", "words": "..."}}

- "likens": the passage says that A and B are alike, or that one continues, repeats or grows out of the other.
- "contrasts": the passage sets A against B: it says how A differs from B, that one breaks with the other, or \
that one is better than the other. The difference must be between A and B themselves. A passage that says one \
combines, follows or uses the other does not contrast them. A passage whose difference is about only one of the \
two, or about a third thing, does not contrast them.
- "names": the passage only names both: a list, a discography, two dates, an order in time, or one statement about \
each with no comparison.

"words": the words of the passage that show the relation, copied exactly from the passage, 25 words at most. \
Leave it empty for "names".

Use only the passage. Do not use what you know about the {things}. When the passage does not compare them, the \
answer is "names"."""


def messages(lib: Library, grain: str, a: str, b: str, text: str) -> list:
    def name(x):
        if grain == "record":
            r = lib.records[x]
            return f"{r['title']} ({r['artist']})"
        t = lib.tracks[x]
        r = lib.records[t["record"]]
        return f"“{t['title']}” on {r['title']} ({r['artist']})"
    things = "records" if grain == "record" else "tracks"
    return [{"role": "system", "content": SYSTEM.format(things=things)},
            {"role": "user", "content": f"A: {name(a)}\nB: {name(b)}\n\nPassage:\n{text}"}]


def verified(reply: dict, text: str) -> dict:
    """The class as the store keeps it. A relation with no words in the text falls back to "names"."""
    relation = str(reply.get("relation") or "").strip().lower()
    words = " ".join(str(reply.get("words") or "").split())
    if relation not in critical.RELATIONS:
        return {"relation": "names", "words": "", "refused": f"unknown relation {relation!r}"}
    if relation == "names":
        return {"relation": "names", "words": ""}
    if not words or stored.find(words, text) is None:
        return {"relation": "names", "words": "", "refused": "the words are not in the passage"}
    return {"relation": relation, "words": words}


def pending(lib: Library, have: set, links: dict | None = None) -> list:
    """The linking texts with no class yet: [{key, grain, a, b, ref, text}]."""
    links = critical.pool(lib) if links is None else links
    out, seen = [], set()
    for (grain, a, b), items in sorted(links.items()):
        quotes = [i for i in items if i["kind"] == "quote"]
        passages = sorted((i for i in items if i["kind"] == "passage"), key=lambda i: (i["gap"], i["ref"]))[:PER_PAIR]
        for i in quotes + passages:
            k = critical.key(a, b, i["text"])
            if k not in have and k not in seen:
                seen.add(k)
                out.append({"key": k, "grain": grain, "a": a, "b": b, "ref": i["ref"], "text": i["text"]})
    return out


def spent(ledger=None) -> float:
    rows = ledger_mod.rows(ledger or LEDGER)
    return ledger_mod.total(rows)["all"]["usd"] if rows else 0.0


def run(budget: float, model_id: str | None = None, db_path=None, ledger=None, chat=None, dry_run: bool = False, log=print,
        again: str | None = None) -> dict:
    """Class every linking text that has no class, within the budget (USD, the whole ledger counts). `again` names
    a relation whose stored classes are dropped first, so those texts are read again (after a change of the prompt)."""
    model_id = model_id or S.CLASSIFIER
    ledger = ledger or LEDGER
    if again and not dry_run:
        with store.writer(db_path) as w:
            n = w.execute("DELETE FROM classes WHERE relation = ?", (again,)).rowcount
        log(f"{n} classes of the relation {again!r} dropped: their texts are read again")
    conn = store.reader(db_path)
    try:
        lib = Library(conn)
        have = {r[0] for r in conn.execute("SELECT key FROM classes")}
        todo = pending(lib, have)
    finally:
        conn.close()
    counts = {"todo": len(todo), "done": 0, "failed": 0, "refused": 0, "likens": 0, "contrasts": 0, "names": 0, "stopped": ""}
    log(f"{len(todo)} linking texts with no class; {spent(ledger):.4f} USD spent so far of {budget:.2f}")
    if dry_run or not todo:
        return counts

    def one(item):
        try:
            reply = ledger_mod.call(model_id, messages(lib, item["grain"], item["a"], item["b"], item["text"]), ledger=ledger,
                                    what="classify", record=f"{item['a']}|{item['b']}", chat=chat)
        except (model.ModelError, ledger_mod.ReplyError) as e:
            return item, None, str(e)[:200]
        return item, verified(reply, item["text"]), ""

    before = spent(ledger)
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
                for item, cls, err in rows:
                    if cls is None:
                        counts["failed"] += 1
                        log(f"  failed {item['a']} | {item['b']}: {err}")
                        continue
                    counts["done"] += 1
                    counts[cls["relation"]] += 1
                    counts["refused"] += 1 if cls.get("refused") else 0
                    w.execute("INSERT OR REPLACE INTO classes (key, grain, a, b, ref, text, relation, words, model) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (item["key"], item["grain"], item["a"], item["b"], item["ref"], item["text"], cls["relation"], cls["words"], model_id))
            log(f"  {counts['done']} of {len(todo)} classed; {spent(ledger):.4f} USD")
    return counts
