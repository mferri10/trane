"""The Ask loop: a cheap model, five tools over the literature and the track content, and a code check on every citation.

The model answers with two kinds of marks:

    [[q <ref> | <verbatim quote>]]    a literature claim; <ref> is a chunk id (`<source>#<n>`) or a source id
    [[t <album>/<track> <seconds>]]   a music claim at a moment

Code checks each mark (`check`). A quote must sit in the text it names (the matcher of `trane.sources`), and the
model must have seen that text through a tool. A time must sit on a note, section, form span or timed excerpt the
model read, or inside an evidence window it read. A sentence with a failed mark drops. An answer with no checked
mark left becomes a fixed line that names the best place to read.
"""

import asyncio
import json
import re
import time
import uuid

from trane import content, sources
from trane.ask import index, model

MAX_STEPS = 6
TOKEN_BUDGET = 150_000
USD_CAP = 1.0
WALL_S = 60.0
ANSWER_WORDS = 400
QUOTE_WORDS = 40
# A quote this short is found in any book: at least 3 words, or 2 words of 15 characters.
QUOTE_MIN_WORDS, QUOTE_MIN_CHARS = 3, 15
TIME_SLACK = 1.5
LISTEN_MAX_S = 90.0
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
LOG = content.ROOT / "data" / "ask" / "runs.jsonl"

SYSTEM = f"""You answer one question from a listener of a jazz listening app. You answer only from what your tools return.

Tools: `search` the literature on this machine (books, articles, reviews, interviews, liner notes), `read` a passage,
`excerpts` (quotes already checked for a record), `notes` (the app's timed notes and sections for a track),
`listen` (a machine digest of the audio: bars, who is active, energy, notes; approximate).

Rules:
- Tool ids are the lowercase ids given on screen (album=..., track=...), never titles.
- Search before you answer. Call several tools at once when you can. Use several short searches with the words a writer would use. Read the best passages.
- Every claim from the literature carries a mark with a short verbatim quote (at most {QUOTE_WORDS} words) from a text
  you saw: [[q <chunk-id or source-id> | exact words]]. Copy the words exactly. Use "..." to skip words.
  The mark is shown as the quote, so write the sentence around it: Schuller calls it [[q schuller-1958#3 | a new way]].
- Every claim about a moment in a track carries a time mark: [[t <album>/<track> <seconds>]], at a note, a section
  start or inside a listen window you read. The mark shows the time itself: do not also write the time in words.
- No mark, no claim. Do not add facts from memory.
- If the tools do not answer the question, say so in one sentence. Do not guess.
- At most {ANSWER_WORDS} words. Plain prose, no headings, no lists unless the question asks for one.
- Do not name source ids or chunk ids in your prose; the marks carry the sources."""

TOOLS = [
    {"type": "function", "function": {
        "name": "search", "description": "Full-text search (BM25) over the literature. Returns chunk ids, citation, pages and a snippet.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "a few key words; \"quoted phrase\" for an exact phrase"},
            "k": {"type": "integer", "description": "number of hits, 1-10 (default 6)"},
            "source": {"type": "string", "description": "optional: search inside one source id only"}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "read", "description": "The full text of a chunk and its neighbours (about 1,200 words).",
        "parameters": {"type": "object", "properties": {"chunk_id": {"type": "string"}}, "required": ["chunk_id"]}}},
    {"type": "function", "function": {
        "name": "excerpts", "description": "The checked quotes about an album (or one track of it): source id, page, quote, why it matters, time.",
        "parameters": {"type": "object", "properties": {"album": {"type": "string"}, "track": {"type": "string"}}, "required": ["album"]}}},
    {"type": "function", "function": {
        "name": "notes", "description": "The app's notes, sections and form for a track, with their times in seconds.",
        "parameters": {"type": "object", "properties": {"album": {"type": "string"}, "track": {"type": "string"}}, "required": ["album", "track"]}}},
    {"type": "function", "function": {
        "name": "listen", "description": f"A machine digest of a stretch of a track (at most {LISTEN_MAX_S:.0f} s): one row per bar or 2 s.",
        "parameters": {"type": "object", "properties": {
            "album": {"type": "string"}, "track": {"type": "string"},
            "start": {"type": "number", "description": "seconds"}, "end": {"type": "number", "description": "seconds"}},
            "required": ["album", "track", "start", "end"]}}},
]

QUOTE_MARK = re.compile(r"\[\[\s*q\s+([^\]|]+?)\s*\|\s*(.+?)\s*\]\]", re.S)
TIME_MARK = re.compile(r"\[\[\s*t\s+([\w-]+)/([\w-]+)\s+(\d+(?:\.\d+)?)\s*\]\]")
ANY_MARK = re.compile(r"\[\[.*?\]\]", re.S)


class Seen:
    """What the model saw through its tools: texts (for quotes) and times (for music claims)."""

    def __init__(self):
        self.chunks: set[str] = set()
        self.sources: set[str] = set()
        self.points: dict[str, list[float]] = {}
        self.windows: dict[str, list[tuple[float, float]]] = {}
        self.here: float | None = None  # the player's position: the listener can check it without a mark

    def point(self, key, t):
        if isinstance(t, (int, float)):
            self.points.setdefault(key, []).append(float(t))

    def time_ok(self, key: str, t: float) -> bool:
        return any(abs(p - t) <= TIME_SLACK for p in self.points.get(key, [])) or \
            any(a - 0.05 <= t <= b + 0.05 for a, b in self.windows.get(key, []))


# ---------------- tools ----------------


class BadArgs(ValueError):
    pass


def _track(album_id, track_id):
    albums = content.load_albums()
    a = albums.get(album_id or "")
    if a is None:
        raise BadArgs(f"unknown album id {album_id!r}. Album ids: {', '.join(sorted(albums))}")
    if track_id is None:
        return a, None
    t = next((x for x in a["tracks"] if x["id"] == track_id), None)
    if t is None:
        raise BadArgs(f"unknown track id {track_id!r} on {album_id}. Track ids: {', '.join(x['id'] for x in a['tracks'])}")
    return a, t


def _fmt(t):
    t = max(0, int(t or 0))
    return f"{t // 60}:{t % 60:02d}"


def tool_search(db, seen, catalogue, query="", k=6, source=None):
    if not isinstance(query, str) or not query.strip():
        raise BadArgs("query must be a non-empty string")
    k = max(1, min(10, int(k or 6)))
    hits = index.search(db, query, k, source or None)
    if not hits:
        return "no hits. Try other words, or fewer."
    out = []
    for h in hits:
        seen.chunks.add(h["id"])
        info = index.source_info(h["source"], catalogue)
        out.append(f"[{h['id']}] {info['short']}{', ' + index.pages(h) if index.pages(h) else ''}: {h['snip']}")
    return "\n".join(out)


def tool_read(db, seen, catalogue, chunk_id=""):
    c = index.get(db, chunk_id or "")
    if c is None:
        raise BadArgs(f"no chunk {chunk_id!r}. Chunk ids look like `levy-2022-colossus#12` and come from search.")
    info = index.source_info(c["source"], catalogue)
    parts = [f"Source {c['source']}: {info['cite']}"]
    for n in index.neighbours(db, c["source"], int(c["n"])):
        seen.chunks.add(n["id"])
        parts.append(f"--- [{n['id']}] {index.pages(n)}\n{n['text']}")
    return "\n".join(parts)


def tool_excerpts(db, seen, catalogue, album="", track=None):
    a, t = _track(album, track)
    ex = [e for e in content.load_literature(a["id"]) if t is None or e["track"] == t["id"]]
    if not ex:
        return "no checked excerpts here."
    out = []
    for e in ex:
        seen.sources.add(e["source"])
        if e["track"] and e["t"] is not None:
            seen.point(f"{a['id']}/{e['track']}", e["t"])
        when = f" at {e['track']} {e['t']} s" if e["track"] and e["t"] is not None else (f" on {e['track']}" if e["track"] else "")
        out.append(f"- source {e['source']} ({e['cite']}){when}: \"{e['quote']}\" — {e['why']}")
    return "\n".join(out)


def tool_notes(db, seen, catalogue, album="", track=""):
    a, t = _track(album, track)
    key = f"{a['id']}/{t['id']}"
    out = [f"{t['title']} ({key})"]
    for s in t["form"]:
        seen.point(key, s.get("start"))
        out.append(f"form span {s['id']} {s['kind']} from {s.get('start')} s" + (f", {s['bars']} bars" if s.get("bars") else ""))
    for s in t["sections"]:
        seen.point(key, s.get("start"))
        seen.point(key, s.get("end"))
        out.append(f"section {s.get('label') or s['id']}: {s.get('start')}–{s.get('end')} s")
    for n in t["notes"]:
        seen.point(key, n.get("t"))
        text = re.sub(r"\s+", " ", n.get("text") or "")[:600]
        out.append(f"note at {n.get('t')} s ({_fmt(n.get('t'))}): {n.get('title', '')}. {text}")
    return "\n".join(out) if len(out) > 1 else f"{key} has no notes or sections."


def tool_listen(db, seen, catalogue, album="", track="", start=0, end=None):
    from trane import listen as digest_mod
    from trane.evidence import core

    a, t = _track(album, track)
    try:
        start = float(start)
        end = float(end) if end is not None else start + 60
    except (TypeError, ValueError):
        raise BadArgs("start and end are numbers of seconds")
    if end <= start:
        raise BadArgs("end must be after start")
    end = min(end, start + LISTEN_MAX_S)
    try:
        text = digest_mod.digest(core.track(a["id"], t["id"]), start, end)
    except SystemExit:
        return "no evidence for this track. Use the notes and the literature."
    seen.windows.setdefault(f"{a['id']}/{t['id']}", []).append((start, end))
    return text


RUNNERS = {"search": tool_search, "read": tool_read, "excerpts": tool_excerpts, "notes": tool_notes, "listen": tool_listen}


def run_tool(db, seen, catalogue, name, args) -> str:
    fn = RUNNERS.get(name)
    if fn is None:
        return f"error: no tool {name!r}. Tools: {', '.join(RUNNERS)}"
    try:
        return fn(db, seen, catalogue, **args)
    except BadArgs as e:
        return f"error: {e}"
    except TypeError as e:
        return f"error: bad arguments ({e}). Check the tool's parameters."


def short_arg(name, args) -> str:
    if name == "search":
        return args.get("query", "")
    if name == "read":
        return args.get("chunk_id", "")
    if name == "listen":
        return f"{args.get('album')}/{args.get('track')} {_fmt(args.get('start'))}–{_fmt(args.get('end'))}"
    return "/".join(str(args[k]) for k in ("album", "track") if args.get(k))


# ---------------- the check ----------------


def _quote_hit(db, seen, catalogue, ref: str, quote: str):
    """(source id, pages) when the quote sits in a source the model saw, else None.

    The pages are those of the chunk that holds the quote. A wrong chunk id in a seen source still passes:
    the quote is verbatim in that source, which is what the check proves.
    """
    n = len(re.findall(r"\w+", quote))
    if n > QUOTE_WORDS + 5 or n < 2 or (n < QUOTE_MIN_WORDS and len(quote) < QUOTE_MIN_CHARS):
        return None
    sid = ref.split("#")[0]
    if sid not in seen.sources and not any(x.split("#")[0] == sid for x in seen.chunks):
        return None
    if "#" in ref and (c := index.get(db, ref)):
        for n in index.neighbours(db, c["source"], int(c["n"])):
            if sources.find(quote, n["text"]) is not None:
                return n["source"], index.pages(n)
    for n in index.of_source(db, sid):
        if sources.find(quote, n["text"]) is not None:
            return sid, index.pages(n)
    return None


# A sentence ends at . ! ? or …, maybe followed by a closing quote or bracket, before a capital or an opening quote.
# In the check, a held mark (\0n\0) at a sentence end also ends it.
SENTENCE = re.compile(r"(?:(?<=[.!?…])|(?<=[.!?…][\"”’)])|(?<=\u0000))\s+(?=[A-Z“\"(])")


def check(raw: str, db, seen: Seen, catalogue: dict) -> dict:
    """Check every mark in the model's answer. Returns {paragraphs, citations, kept, dropped, sentences_dropped}.

    A paragraph is light markdown: a quote mark becomes “quote” [n]; a time mark becomes a time link.
    """
    citations, by_key = [], {}
    kept = dropped = sentences_dropped = 0
    albums = content.load_albums()
    paragraphs = []
    for para in re.split(r"\n\s*\n", raw.strip()):
        # Hold marks aside so a full stop inside a quote does not cut the sentence.
        marks = []
        held = ANY_MARK.sub(lambda m: f"\u0000{marks.append(m.group(0)) or len(marks) - 1}\u0000", para.strip())
        held = re.sub(r"[\"“](\u0000\d+\u0000)[\"”]", r"\1", held)
        out_sentences = []
        for sent in SENTENCE.split(held):
            ok, bad, rendered = 0, 0, sent
            for i in map(int, re.findall(r"\u0000(\d+)\u0000", sent)):
                mark = marks[i]
                rep = None
                if (m := QUOTE_MARK.fullmatch(mark)):
                    ref, quote = m.group(1).strip(), m.group(2).strip().strip("\"“”")
                    hit = _quote_hit(db, seen, catalogue, ref, quote)
                    if hit:
                        key = hit
                        if key not in by_key:
                            info = index.source_info(hit[0], catalogue)
                            by_key[key] = len(citations) + 1
                            citations.append({"n": by_key[key], "source": hit[0], "cite": info["cite"], "short": info["short"],
                                              "pages": hit[1], "href": info["href"]})
                        rep = f"“{quote}” [{by_key[key]}]"
                elif (m := TIME_MARK.fullmatch(mark)):
                    album_id, track_id, t = m.group(1), m.group(2), float(m.group(3))
                    a = albums.get(album_id)
                    if a and any(x["id"] == track_id for x in a["tracks"]) and seen.time_ok(f"{album_id}/{track_id}", t):
                        # The app's time link shows the time after its label; the label is a play mark.
                        rep = f"[▸](#/album/{album_id}/{track_id}?t={t:g})"
                if rep is None:
                    bad += 1
                else:
                    ok += 1
                    rendered = rendered.replace(f"\u0000{i}\u0000", rep)
            kept += ok
            dropped += bad
            bare = re.sub(r"\u0000\d+\u0000", "", sent)
            if bad or _unmarked_claim(bare, seen) or (not ok and ATTRIBUTION.search(bare)):
                sentences_dropped += 1
                continue
            out_sentences.append(rendered)
        text = _bare_ids(" ".join(out_sentences).strip(), seen, catalogue)
        if text:
            paragraphs.append(text)
    paragraphs = _cap_words(paragraphs, ANSWER_WORDS)
    used = {int(n) for p in paragraphs for n in re.findall(r"\[(\d+)\](?!\()", p)}
    return {"paragraphs": paragraphs, "citations": [c for c in citations if c["n"] in used], "kept": kept,
            "dropped": dropped, "sentences_dropped": sentences_dropped}


BARE_TIME = re.compile(r"\b(\d{1,2}):([0-5]\d)\b")
# A writer's words without a mark: a name, then a verb of saying. "notes" and "calls" are music nouns too, so only "notes that".
ATTRIBUTION = re.compile(r"\b[A-Z][\w'’-]+\b[^.]*?\b(?:says|said|writes|wrote|argues|argued|recalls|recalled|observes|observed|"
                         r"claims|claimed|describes|described|noted|notes that|puts it)\b")


def _unmarked_claim(text: str, seen: Seen) -> bool:
    """A sentence (marks taken out) that still claims a time or a writer's words without a mark.

    A bare time ("at 2:30") passes only where the model read something at that time, or at the player's position.
    A sentence that has a mark is checked by its mark; this only looks at the text the marks do not cover.
    """
    for m in BARE_TIME.finditer(text):
        t = int(m.group(1)) * 60 + int(m.group(2))
        if not (seen.here is not None and abs(seen.here - t) <= 2) and \
                not any(seen.time_ok(k, t) or seen.time_ok(k, t + 0.5) for k in set(seen.points) | set(seen.windows)):
            return True
    return False


def _bare_ids(text: str, seen: Seen, catalogue: dict) -> str:
    """A source or chunk id the model left in its prose reads as the author-date tag."""
    ids = seen.sources | {x.split("#")[0] for x in seen.chunks}
    for sid in sorted(ids, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(sid)}(?:#\d+)?\b", index.source_info(sid, catalogue)["short"], text)
    return text


def _cap_words(paragraphs: list[str], cap: int) -> list[str]:
    out, n = [], 0
    for p in paragraphs:
        sents = SENTENCE.split(p)
        keep = []
        for s in sents:
            w = len(s.split())
            if n + w > cap:
                break
            keep.append(s)
            n += w
        if keep:
            out.append(" ".join(keep))
        if len(keep) < len(sents):
            break
    return out


def fallback(db, question: str, catalogue: dict) -> dict:
    """The fixed line for an answer with no checked citation, with the best place to read next."""
    hits = index.search(db, question, 1)
    best = None
    if hits:
        info = index.source_info(hits[0]["source"], catalogue)
        best = {"n": 1, "source": hits[0]["source"], "cite": info["cite"], "short": info["short"],
                "pages": index.pages(hits[0]), "href": info["href"]}
    lines = ["The literature on this machine does not answer this."]
    if best:
        lines.append(f"The closest place to read: {best['cite']}{', ' + best['pages'] if best['pages'] else ''} [1].")
    return {"paragraphs": lines, "citations": [best] if best else [], "grounded": False}


# ---------------- the loop ----------------


# A model's own "the sources do not say" sentence. The fallback keeps it before the fixed line.
REFUSAL = re.compile(r"does not answer|do(?:es)?n[o’']t (?:say|mention|cover|answer|record|list|name)|do(?:es)? not (?:say|mention|cover|record|list|name|contain|provide)|"
                     r"no (?:source|text|record|mention)|not (?:in the|mentioned)|nothing (?:in|here|about)|can(?:no|[’'])t (?:find|answer|list|say)|"
                     r"could not find|couldn[’']t find", re.I)


class Capped(RuntimeError):
    pass


async def run(question: str, ctx: dict, emit, model_id: str = DEFAULT_MODEL, chat=None, wall_s: float = WALL_S) -> dict:
    """Run one question. `emit(event)` gets each step and the end. Returns the log record.

    `chat` replaces the OpenRouter call (tests). Every model call runs in a thread, so the server stays free.
    """
    from trane.ask import context as ctxmod

    chat = chat or model.chat
    t0 = time.monotonic()
    block = ctxmod.build(ctx)
    db = index.connect()
    catalogue = content.load_sources()
    seen = Seen()
    p = (ctx or {}).get("player") or {}
    if isinstance(p.get("t"), (int, float)):
        seen.here = float(p["t"])
    elif isinstance((ctx or {}).get("t"), (int, float)):
        seen.here = float(ctx["t"])
    rec = {"id": uuid.uuid4().hex[:12], "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": model_id, "question": question,
           "context": block["text"], "steps": [], "cost": 0.0, "tokens": 0}
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"On screen:\n{block['text']}\n\nQuestion: {question}"}]

    async def loop():
        for step in range(1, MAX_STEPS + 1):
            # The last step, a spent budget or a late clock asks for the answer: no more tools.
            last = step == MAX_STEPS or rec["tokens"] > TOKEN_BUDGET * 0.7 or time.monotonic() - t0 > wall_s * 0.6
            if last:
                messages.append({"role": "user", "content": "Answer now from what the tools returned. No more tool calls."})
            tc = time.monotonic()
            r = await asyncio.to_thread(chat, model_id, messages, TOOLS, "none" if last else "auto")
            rec.setdefault("calls", []).append(round(time.monotonic() - tc, 1))
            rec["cost"] += r["cost"]
            rec["tokens"] += (r["usage"].get("prompt_tokens") or 0) + (r["usage"].get("completion_tokens") or 0)
            if rec["cost"] > USD_CAP:
                raise Capped(f"stopped: the question passed its cost cap of {USD_CAP:.2f} USD")
            if rec["tokens"] > TOKEN_BUDGET:
                raise Capped(f"stopped: the question passed its token budget of {TOKEN_BUDGET:,}")
            msg = r["message"]
            if r["finish"] == "length":
                raise Capped("stopped: the model was cut off by its token limit; the answer is not complete")
            calls = msg.get("tool_calls") or []
            if calls and not last:
                messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls", "reasoning_details")})
                for call in calls:
                    name = call["function"]["name"]
                    try:
                        args = json.loads(call["function"].get("arguments") or "{}")
                        args = args if isinstance(args, dict) else {}
                    except ValueError:
                        args = None
                    result = "error: arguments are not valid JSON" if args is None else \
                        await asyncio.to_thread(run_tool, db, seen, catalogue, name, args)
                    step_ev = {"type": "step", "tool": name, "arg": short_arg(name, args or {}), "ok": not result.startswith("error")}
                    rec["steps"].append(step_ev | {"chars": len(result)})
                    emit(step_ev)
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": result[:12000]})
                continue
            answer = (msg.get("content") or "").strip()
            if not answer and last:
                break
            return answer
        raise Capped("stopped: no answer within the step limit")

    try:
        raw = await asyncio.wait_for(loop(), timeout=wall_s)
        rec["raw"] = raw
        checked = check(raw, db, seen, catalogue) if raw else {"paragraphs": [], "citations": [], "kept": 0, "dropped": 0, "sentences_dropped": 0}
        rec |= {k: checked[k] for k in ("kept", "dropped", "sentences_dropped")}
        if checked["kept"] == 0:
            ans = fallback(db, question, catalogue)
            if raw and checked["paragraphs"] and REFUSAL.search(checked["paragraphs"][0]) and "<tool_call" not in raw:
                # The model itself said the literature does not answer it: keep its sentence, then the fixed line.
                ans["paragraphs"] = checked["paragraphs"][:1] + ans["paragraphs"][1:]
        else:
            ans = {"paragraphs": checked["paragraphs"], "citations": checked["citations"], "grounded": True}
        rec["answer"] = ans
        emit({"type": "answer", **ans, "cost": round(rec["cost"], 5), "model": model_id, "subject": block["subject"],
              "seconds": round(time.monotonic() - t0, 1)})
    except (Capped, model.ModelError) as e:
        rec["error"] = str(e)
        emit({"type": "error", "message": str(e), "cost": round(rec["cost"], 5)})
    except asyncio.TimeoutError:
        rec["error"] = f"stopped: no answer within {wall_s:.0f} s"
        emit({"type": "error", "message": rec["error"], "cost": round(rec["cost"], 5)})
    finally:
        db.close()
        rec["seconds"] = round(time.monotonic() - t0, 1)
        log(rec)
    return rec


def log(rec: dict) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
