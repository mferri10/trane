"""The writer of the new version: the essay, the featured track and the notes of one record, from its pack.

One model call per text. The writer sees the pack (`trane.v2.pack`) and nothing else. Code then checks the text
(`trane.v2.textcheck`): a failed text gets one more call that names the misses; a second failure is kept and
reported as failed. The rules of the texts are in `docs/writing-guide.md`.

    essay      what makes the record stand out, LIMITS["essay"] words at most
    featured   the track with the most independent sources, LIMITS["featured"] words at most
    notes      per track, where a source speaks about a passage or the form turns: MAX_NOTES at most, MAX_FORM of
               them from the form alone, LIMITS["note"] words each
    panel      the text of a tag, from the pack of the tag (`trane.v2.pack.build_tag`), LIMITS["panel"] words at most
    path       the title, the intro and one line per step of a path, from the pack of the path (`trane.v2.paths.pack`);
               `pick_paths` first asks which candidate paths to keep (trane-a99)

The model is a setting. The default is WRITER. A bulk run sends the same calls through OpenRouter's batch
endpoint at half the price (`batch_submit`, `batch_get`): the answer comes within 24 hours.

    uv run python -m trane.v2.write <pack.json> --out <texts.json> [--model M] [--effort E] [--ledger FILE] [--only essay]
"""

import argparse
import datetime
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

from trane import sources
from trane.ask import model
from trane.v2 import ledger as ledger_mod
from trane.v2 import textcheck

VERSION = "write-5"
WRITER = "openai/gpt-6.3-astra"
LIMITS = {"essay": 500, "featured": 200, "note": 60, "panel": 120}
MAX_NOTES = 5            # notes of one track (round 1 of the bench, with no section map, used 3)
MAX_LIFTS = {"essay": 2, "featured": 1, "notes": 1, "panel": 1}
PANEL_CLAIMS = 60        # tag claims shown to the panel call, heaviest first
ESSAY_CLAIMS = 140       # record claims shown to the essay call, heaviest first
QUOTES_PER_CLAIM = 2
TIMEOUT = 900
BATCH_URL = "https://openrouter.ai/api/v1/batches"

RULES = """You write for trane, a listening guide to jazz records. The reader is one curious listener: not a \
musicologist, not a player.

You get the source pack of one record: the facts of its discography, and claims taken from the stored literature. \
Each claim has a weight: the number of independent sources that state it. Under a claim stand the words of its \
sources.

You write from the pack only. No name, date, number, title or judgement enters the text from your memory. Code \
checks every name, every date and every number of your text against the pack, and rejects the text on one miss.

What matters is what independent sources repeat. A claim of weight 1 is a detail: use it only when it explains a \
heavier claim, or when the text is about that exact passage of the music. The weight counts repetition, and every \
source repeats the discography: a date, a studio, a line-up, a label. Such a fact is not what makes a record stand \
out, however heavy it is. State it once, in passing, where the text needs it.

How to write:
- Dry, plain prose. Short declarative sentences. One idea per sentence. Past tense for what happened, present tense \
for what the music does.
- You may narrate, paraphrase, and connect two facts of the pack. State a judgement as the judgement of the people \
who made it ("reviewers of the time heard…"), never as your own.
- No praise. No rhetoric. No rhetorical question, no exclamation, no "not just X but Y", no image or figure of \
speech, no filler ("indeed", "of course", "arguably", "ultimately"). These words are rejected by code outside a \
verbatim quote: masterpiece, seminal, landmark, classic, iconic, legendary, groundbreaking, timeless, visionary, \
genius, journey, tapestry, landscape, testament, boundaries, showcase, resonate, vibrant.
- No teleology: a record does not "lead to" or "pave the way" for another, and nothing happens "finally", unless a \
quote of the pack says so.
- No citation in the text: no "(Porter 1998)", no page, no "according to the sources". Code prints the sources at \
the foot.
- A verbatim quote: only from a quote marked LIFT, copied exactly (a whole sentence, or one unbroken part of it), \
inside “ ” marks, with the speaker named in the sentence in plain words. Lift only where the sentence says it \
better than a paraphrase can. Never put words of your own inside “ ” marks. A track title stands in “ ” marks too.
- No opening flourish and no closing summary. Start with the heaviest claim about what the record is or does, not \
with a date or a place. Stop when the facts stop. A short text from a thin pack is right; padding is wrong.
- Plain paragraphs. No list, no heading, no bold.
- Where the sources disagree, say that they disagree."""

KINDS = {
    "essay": """Write the essay of the record: {limit} words at most.

It says what makes this record stand out: in its sound, in culture, in society or in history. Give the most room to \
what the most independent sources repeat. Leave out routine facts: a player's earlier sessions, catalogue numbers, \
who produced it, unless the sources make them matter. A first matters (the first record of a player with this \
band, the first use of a form or of an instrument); a third does not. State every first that the pack holds about \
the record.

The essay is about the record, not about its tracks. Do not walk through the tracks. What happens at one moment of \
a track belongs to the notes of that track, not here.{featured} At most {lifts} verbatim quotes.

Reply with one JSON object: {{"text": "…", "used": ["c1", "c7"]}}. `used` lists the ids of the claims the text draws on.""",
    "featured": """Write the text of the featured track, “{title}”: {limit} words at most.

It says what the sources say about this one track: how it is built, what happens in it, why writers single it out. \
The essay of the record already exists and holds the claims listed under "The record" below: do not repeat them. \
At most {lifts} verbatim quote.

Reply with one JSON object: {{"text": "…", "used": ["c3"]}}. `used` lists the ids of the claims the text draws on.""",
    "notes": """Write the notes of the track “{title}”: {max_notes} notes at most, {limit} words each at most.

A note belongs to one passage of the track. Write a note only where a claim speaks about a moment of this track, or \
about something the listener can hear in it and place. No note that only says who plays. No note that repeats the \
essay. No note for a claim about the track's history, its title or its composer unless it changes what one hears. \
Most tracks deserve fewer than {max_notes} notes. An empty list is a good answer. At most {lifts} verbatim quote \
in all.

`where` says where in the track the note belongs, in the words of the source ("the opening", "the bass solo", \
"at 3:20"). Use "whole track" when the claim is about the whole performance.

Reply with one JSON object: {{"notes": [{{"where": "…", "text": "…", "used": ["c9"]}}]}}.""",
}


KINDS["heard"] = """Write the notes of the track “{title}”: {max_notes} notes at most, {limit} words each at most.

A note belongs to one moment of the track. It tells the listener what happens there and what to listen for. Under \
the claims stands the section map of the track. A hearing model made it from the audio: its times are measured. It \
names instruments, never players.

A note has one of two reasons:
- "source": a claim speaks about that passage. Place the note: find the section of the map that the claim describes, \
and give the start of that section as the time. Add from the map what the listener hears there. When no section \
fits, give the time that the claim prints, or no time for a claim about the whole performance.
- "form": no claim speaks about it, but the form of the track turns there. Only a section marked "the form turns \
here" can carry such a note: the opening, the theme where it enters or returns, the first solo. Describe it from the \
map. A track has {max_form} such notes at most.

The best note has both: the map says when and what, a claim says why it matters.{outlier}

Write no note where there is nothing to tell. An instrument that drops out for a moment, a section that goes on as \
the one before: no note. A later solo gets a note only when a claim speaks about that solo. No note that says again \
what an earlier note of this track says. No note that only says who plays. A fact about the \
tune, its title or its composer makes no note of its own; it may close a note that has a moment. Most tracks \
deserve fewer than {max_notes} notes, and a short track one or two. An empty list is a good answer.

In the text, write a time as the map writes it (0:26), and only a time of the map or of a claim. Name a player for \
an instrument only when the facts list exactly one player of that instrument on this track; otherwise name the \
instrument. Never mention the map, the hearing model, a curve or a stem: say what is heard. At most {lifts} \
verbatim quote in all.

Reply with one JSON object: {{"notes": [{{"t": "2:15", "reason": "source", "where": "the theme returns", "text": "…", \
"used": ["c9"]}}]}}. `t` is a time of the map, a time that a claim prints, or null. `used` lists the claims the note \
draws on; a "form" note may use none."""
MAX_LIFTS["heard"] = MAX_LIFTS["notes"]

# The third reason of a note (trane-a96): a measured value of this passage is among the most extreme of the library.
OUTLIER_TASK = """

A third reason, "outlier": code measured the audio of every track of the library, and a passage of this track is among \
the most extreme of the library on one measure (listed under the map, with an id such as o1). Give the start of its \
window as the time, list its id in `used`, and say in plain words what the listener hears there. Write no number from \
the measure, no place in a ranking, and never the word "library". A track has {max_outlier} such note at most."""

# A rank of the library (the `ranks` table of the store) is an outlier when it sits in this share at either end.
OUTLIER_SHARE = 0.05
MAX_OUTLIER = 1
# What a listener hears at each end of a measure. A measure or an end with no words makes no outlier.
OUTLIER_WORDS = {
    ("tempo", "high"): "one of the fastest tempos", ("tempo", "low"): "one of the slowest tempos",
    ("grid_share", "low"): "almost no steady beat",
    ("swing_ratio", "high"): "one of the hardest swings: long and short eighth notes far apart",
    ("swing_ratio", "low"): "eighth notes close to even",
    ("density.piano", "high"): "one of the busiest pianos", ("density.piano", "low"): "one of the sparsest pianos",
    ("rate.piano", "high"): "one of the busiest pianos", ("rate.piano", "low"): "one of the sparsest pianos",
    ("density.drums", "high"): "some of the busiest drums", ("density.drums", "low"): "some of the sparsest drums",
    ("rate.drums", "high"): "some of the busiest drums", ("rate.drums", "low"): "some of the sparsest drums",
    ("bass_walk", "high"): "a walking bass that hardly stops", ("bass_pedal", "high"): "long pedal points in the bass",
    ("bass_hold", "high"): "a bass that stays on one note", ("bass_move", "high"): "a bass that moves on nearly every beat",
    ("bass_move", "low"): "a bass that seldom moves", ("bass_out", "high"): "a bass that lays out for long stretches",
}


def outliers(ranks: list) -> dict:
    """{track slug: [{id, name, end, words, start, stop, place, of}]} from rows of the `ranks` table of one record:
    the values in the outer OUTLIER_SHARE of the library at either end, with a window, and words for that end.
    Two measures with the same words (a density and a rate) count once: the more extreme one."""
    out: dict = {}
    for r in sorted(ranks, key=lambda r: min(r["share"], 1 - r["share"])):
        if r["t_start"] is None or r["t_end"] is None:
            continue
        end = "high" if r["share"] >= 1 - OUTLIER_SHARE else "low" if r["share"] <= OUTLIER_SHARE else None
        words = OUTLIER_WORDS.get((r["name"], end)) if end else None
        slug = r["track"].split("/", 1)[1]
        if not words or any(o["words"] == words for o in out.get(slug, [])):
            continue
        out.setdefault(slug, []).append({"name": r["name"], "end": end, "words": words, "start": r["t_start"],
                                          "stop": r["t_end"], "place": r["place"], "of": r["of"]})
    for slug, items in out.items():
        for n, o in enumerate(items, 1):
            o["id"] = f"o{n}"
    return out


def outlier_block(items: list) -> str:
    lines = ["The measured outliers of this track (id; window; what is heard there):"]
    lines += [f"[{o['id']}] {clock(o['start'])} to {clock(o['stop'])}: {o['words']}." for o in items]
    return "\n".join(lines)

# The panel of a tag (trane-a93): the text a listener reads when they click `hard bop`, `vamp` or `thelonious monk`.
PANEL_RULES = RULES.replace(
    "You get the source pack of one record: the facts of its discography, and claims taken from the stored literature.",
    "You get the source pack of one tag (a person, a label, an era or a style, a term, a tune): the facts that the store "
    "holds about it, and claims taken from the stored literature.")
assert PANEL_RULES != RULES
PANEL_RULES = PANEL_RULES.replace(
    "Start with the heaviest claim about what the record is or does, not with a date or a place.",
    "Start with what the tag is, not with a date or a place.")

KINDS["panel"] = """Write the panel of the {type} “{name}”: {limit} words at most.

A listener clicks the tag while a record plays, and reads this. It says what the tag is: {about} Give the most room to \
what the most independent sources repeat.
{story}
The list of the records and tracks that carry the tag stands under the panel: do not list them. Name a record only \
where a claim about it explains the tag. A biography holds only what the claims state. At most {lifts} verbatim quote.

Reply with one JSON object: {{"text": "…", "used": ["c3"]}}. `used` lists the ids of the claims the text draws on."""

PANEL_ABOUT = {
    "person": "who the musician is, the instrument, with whom and where they worked, what writers single out in the playing or the writing.",
    "label": "who ran it, when and where, what it recorded, what set it apart.",
    "place": "what the place is, and what happened there.",
    "era": "what the name covers, who used it and when, what the music sounds like, where writers disagree about it.",
    "style": "what the name covers, who used it and when, what the music sounds like, where writers disagree about it.",
    "term": "what it means, and how a listener hears it in a performance.",
    "theory": "what it means, and how a listener hears it in a performance.",
    "tune": "who wrote it and when, how it is built, who recorded it first, how players treat it.",
    "event": "what happened, when and where, who took part.",
}


# The claims of the literature (trane-a107): Marco missed the stories, and a flat list of facts by weight buried them.
PANEL_STORY = """
The first list holds what the books claim about people and ideas: who did what first, who broke with what, who came out \
of whom, who brought what in, who set himself against what. Build the panel on the two or three of these claims that best \
tell why the {type} matters, and join them into one story: what was there before, what changed, what came of it. Give \
each at least one full sentence that says the musical matter. A claim with a “disputed” line, or one that a single source \
makes as its own judgement, stands with the name of who holds it. The second list gives the plain facts that the story \
needs: take few of them, and no list of sessions or sidemen.
"""
RELATIONS = {"first": "was first", "break": "broke with", "from": "came out of", "against": "set against", "brought": "brought in"}


def panel_view(pack: dict) -> str:
    f = pack["facts"]
    lines = [f"Tag: {f['name']} ({f['type']})"]
    if f.get("aliases"):
        lines.append("Also written: " + ", ".join(f["aliases"]))
    if f.get("span"):
        lines.append(f"Years: {f['span'][0]}–{f['span'][1] or ''}")
    if f.get("roles"):
        lines.append("Credited as: " + ", ".join(f["roles"]))
    if f.get("led"):
        lines.append("Leader of: " + "; ".join(f["led"]))
    if f.get("wrote"):
        lines.append("Wrote: " + "; ".join(f"“{w['title']}” ({w['role']})" for w in f["wrote"]))
    if f.get("writers"):
        lines.append("Written by: " + "; ".join(f"{w['name']} ({w['role']})" for w in f["writers"]))
    lines.append("Records in this library that carry the tag: " + "; ".join(
        f"{r['title']} ({r['artist']}, {r['year'] or 'n.d.'})" + (f": {', '.join('“' + t + '”' for t in r['tracks'])}" if r["tracks"] else "")
        for r in f["records"]))
    told = [c for c in pack["claims"] if c.get("relations")][:PANEL_CLAIMS // 2]
    plain = [c for c in pack["claims"] if not c.get("relations")][:PANEL_CLAIMS - len(told)]
    body = "Claims about the tag, heaviest first:\n\n" + ("\n".join(_claim_lines(c, pack) for c in plain) or "(none)")
    if told:
        first = "\n".join(f"({', '.join(RELATIONS[r] for r in c['relations'])}) {_claim_lines(c, pack)}" +
                          "".join(f"\n    disputed: {d}" for d in c["disputed"]) for c in told)
        body = f"What the books claim about people and ideas, heaviest first:\n\n{first}\n\n{body}"
    return "\n".join(lines) + "\n\n" + body


def panel_messages(pack: dict, limits: dict | None = None) -> list:
    f = pack["facts"]
    task = KINDS["panel"].format(type=f["type"], name=f["name"], limit=(limits or LIMITS)["panel"], lifts=MAX_LIFTS["panel"],
                                 about=PANEL_ABOUT.get(f["type"], ""),
                                 story=PANEL_STORY.format(type=f["type"]) if any(c.get("relations") for c in pack["claims"]) else "")
    if pack.get("point"):
        task += f"\n\nThe editor asks for this: {pack['point']}. The first claims of the pack hold it. Give it the most room."
    return [{"role": "system", "content": PANEL_RULES}, {"role": "user", "content": panel_view(pack) + "\n\n" + task}]


def panel_corpus(pack: dict) -> textcheck.Corpus:
    """What a panel may name: the pack, and the facts of the tag (its roles, its works, the records that carry it)."""
    f = pack["facts"]
    extra = [f["name"]] + f.get("aliases", []) + f.get("roles", []) + f.get("led", [])
    extra += [w["title"] for w in f.get("wrote", [])] + [w["name"] for w in f.get("writers", [])]
    extra += [x for r in f["records"] for x in [r["title"], r["artist"], str(r["year"] or "")] + r["tracks"]]
    if f.get("span"):
        extra += [str(y) for y in f["span"] if y]
    return textcheck.pack_corpus(pack, extra=extra)
MAX_FORM = 2   # notes of one track that no source backs


# ---------------- what the writer sees ----------------


def clock(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def turns(sections: list) -> list:
    """Per section: can it carry a note with no source? The opening, the theme where it enters or returns, the first solo.

    A later change of leader turns nothing by itself, nor does an entry, an exit, or a change of loudness.
    Round 2 of the bench also took every change of leader and of pulse: 97 of 115 sections were turns.
    """
    out, soloed = [], False
    for i, s in enumerate(sections):
        first_solo = s.get("kind") == "solo" and not soloed
        soloed = soloed or s.get("kind") == "solo"
        out.append(i == 0 or first_solo or (s.get("kind") == "theme" and "theme" in (s.get("change") or [])))
    return out


def map_block(sections: list) -> str:
    lines = ["The section map of this track (start; kind; who leads; what changes at its start):"]
    for s, turn in zip(sections, turns(sections)):
        new = ", ".join(s.get("change") or []) or "nothing"
        mark = " THE FORM TURNS HERE." if turn else ""
        pulse = f" pulse {s['pulse']};" if s.get("pulse") else ""
        lines.append(f"[{clock(s['start'])}] {s.get('kind') or 'section'}; {s.get('lead') or 'nobody'} leads;{pulse} "
                     f"new: {new}.{mark} {s.get('what', '')}")
    return "\n".join(lines)


def map_texts(sections: list) -> list:
    """What a note may take from the map: its times and its words."""
    return [clock(s["start"]) for s in sections] + [s.get("what", "") for s in sections] + [s.get("lead", "") for s in sections]



def shown(c: dict) -> list:
    """The quotes of a claim that the writer sees: QUOTES_PER_CLAIM at most, from different families, a liftable one first."""
    seen, out = set(), []
    for s in sorted(c["support"], key=lambda s: not s["lift"]):
        if s["family"] in seen or len(out) >= QUOTES_PER_CLAIM:
            continue
        seen.add(s["family"])
        out.append(s)
    return out


def _claim_lines(c: dict, pack: dict) -> str:
    scope = "record" if c["about"] == "record" else c["track"] + (f", {c['moment']}" if c.get("moment") else "")
    lines = [f"{c['id']} [weight {c['weight']}; {scope}; {c['topic']}; {c['kind']}] {c['text']}"]
    for s in shown(c):
        src = pack["sources"][s["source"]]
        who = src["author"] or short_name(s["source"], src)
        if s.get("speaker") and s["speaker"] not in who:
            who = f"{s['speaker']}, in {who}"
        tag = "LIFT " if s["lift"] else ""
        lines.append(f"    {tag}{who}, {src['year'] or 'n.d.'} ({src['kind']}, {src['stance']}): “{s['quote']}”")
    return "\n".join(lines)


def short_name(sid: str, src: dict) -> str:
    """Author and year, the author in full: a surname alone turns "Blue Note Records" into "Records".
    A stored text with no bibliographic record has only its id: "porter-2023-lovesupreme7" -> "Porter 2023"."""
    if src.get("author"):
        return f"{re.sub(r'\s*\(.*?\)', '', src['author']).strip()} {src.get('year') or 'n.d.'}"
    if src.get("short") and src["short"] != sid:
        return src["short"]
    m = re.match(r"([a-z]+)-(\d{4}|nd)-", sid)
    return f"{m.group(1).capitalize()} {m.group(2) if m.group(2) != 'nd' else 'n.d.'}" if m else sid


def _facts_block(pack: dict) -> str:
    f = pack["facts"]
    lines = [f"Record: {f['title']}, by {f['artist']}", f"Recorded: {f['recorded']}", f"Label: {f['label']}", "Tracks:"]
    lines += [f"  {t['position'] if 'position' in t else i}. “{t['title']}” [{t['slug']}], {t['minutes']} min" for i, t in enumerate(f["tracks"], 1)]
    lines.append("Players:")
    for p in f["players"]:
        on = f" (on: {', '.join(p['tracks'])})" if p["tracks"] else ""
        lines.append(f"  {p['name']}: {'; '.join(p['roles'])}{on}")
    return "\n".join(lines)


def view(pack: dict, kind: str, track: str | None = None) -> str:
    """The part of the pack that one call sees, as text."""
    claims = pack["claims"]
    if kind == "essay":
        record = [c for c in claims if c["about"] == "record"][:ESSAY_CLAIMS]
        tracks = [c for c in claims if c["about"] != "record" and c["weight"] >= 2]
        body = "Claims about the record, heaviest first:\n\n" + "\n".join(
            _claim_lines(c, pack) + "".join(f"\n    disputed: {d}" for d in c.get("disputed") or []) for c in record)
        if tracks:
            body += "\n\nClaims about single tracks that two or more independent sources state:\n\n" + "\n".join(_claim_lines(c, pack) for c in tracks)
    else:
        mine = [c for c in claims if c["track"] == track]
        body = "Claims about this track:\n\n" + ("\n".join(_claim_lines(c, pack) for c in mine) or "(none)")
        if kind == "featured":
            top = [c for c in claims if c["about"] == "record" and c["weight"] >= 2][:12]
            body += "\n\nThe record (already in the essay; do not repeat):\n\n" + "\n".join(f"{c['id']} {c['text']}" for c in top)
    return _facts_block(pack) + "\n\n" + body


ALREADY = """This is the featured track. Its text already exists and stands below. A note of this track must tell of a \
moment that this text does not describe. Do not say again what it says. If the text covers every claim, reply with \
an empty list.

The text of the track:
{text}"""


def messages(pack: dict, kind: str, track: str | None = None, limits: dict | None = None, max_notes: int = MAX_NOTES,
             already: str = "", sections: list | None = None, max_form: int = MAX_FORM, outliers: list | None = None) -> list:
    """The two messages of one call. `already` is the featured text of the track, for its notes call.
    `sections` is the section map of the track from a hearing model: the notes call then has two reasons for a note.
    `outliers` (with a map only) are the measured outliers of the track (`outliers()`): a third reason."""
    outliers = outliers if kind == "notes" and sections else None
    limits = limits or LIMITS
    title = next((t["title"] for t in pack["facts"]["tracks"] if t["slug"] == track), "")
    feat = next((t["title"] for t in pack["facts"]["tracks"] if t["slug"] == pack.get("featured")), "")
    featured = (f" The track “{feat}” has a text of its own under the essay: the essay may say in one sentence why writers "
                "single it out, and does not describe what happens in it.") if feat else ""
    task = KINDS["heard" if kind == "notes" and sections else kind].format(
        limit=limits["note" if kind == "notes" else kind], lifts=MAX_LIFTS[kind], title=title, max_notes=max_notes, featured=featured,
        max_form=max_form, outlier=OUTLIER_TASK.format(max_outlier=MAX_OUTLIER) if outliers else "")
    if kind == "notes" and already:
        task = ALREADY.format(text=already) + "\n\n" + task
    seen = view(pack, kind, track) + ("\n\n" + map_block(sections) if kind == "notes" and sections else "")
    seen += "\n\n" + outlier_block(outliers) if outliers else ""
    return [{"role": "system", "content": RULES}, {"role": "user", "content": seen + "\n\n" + task}]


# ---------------- one text ----------------


def foot(pack: dict, used: list, lifts: list) -> list:
    """The sources a text draws on, as author and year: the sources of the quotes that the writer saw under the
    claims it used, and of the words it lifted. One line per author and year."""
    by_id = {c["id"]: c for c in pack["claims"]}
    ids = [s["source"] for cid in used if cid in by_id for s in shown(by_id[cid])] + [l["source"] for l in lifts]
    out = {}
    for sid in ids:
        src = pack["sources"].get(sid)
        if src:
            out.setdefault(short_name(sid, src), {"id": sid, "short": short_name(sid, src), "cite": src["cite"], "url": src["url"]})
    return [out[k] for k in sorted(out)]


def _placed(r: dict, used: list, sections: list, pack: dict, track: str, outliers: list | None = None) -> tuple:
    """(fields, problems) of one note against the section map: its time and its reason."""
    by_clock = {clock(s["start"]): i for i, s in enumerate(sections)}
    t = str(r.get("t") or "").strip() or None
    reasons = ("source", "form", "outlier") if outliers else ("source", "form")
    reason = r.get("reason") if r.get("reason") in reasons else ""
    by_out = {o["id"]: o for o in outliers or []}
    marked = [by_out[u] for u in (r.get("used") or []) if u in by_out]
    mine = {c["id"] for c in pack["claims"] if c["track"] == track}
    printed = textcheck.Corpus([x for c in pack["claims"] if c["track"] == track
                                for x in [c["text"], c.get("moment") or ""] + [q["quote"] for q in c["support"]]]).numbers
    problems = []
    starts = {clock(o["start"]): o for o in marked}
    if t is not None and t not in by_clock and t not in printed and t not in starts:
        problems.append({"kind": "time", "what": f"{t} is no section start of the map and no time that a claim prints", "where": ""})
    if not reason:
        problems.append({"kind": "reason", "what": "the reason must be " + " or ".join(f'"{x}"' for x in reasons), "where": ""})
    if reason == "outlier":
        if not marked:
            problems.append({"kind": "reason", "what": 'an "outlier" note must list the id of an outlier in `used`', "where": ""})
        elif t is None or not any(_within(t, o) for o in marked):
            problems.append({"kind": "reason", "what": 'an "outlier" note needs a time inside the window of its outlier', "where": ""})
    if reason == "source" and not set(used) & mine:
        problems.append({"kind": "reason", "what": 'a "source" note must use a claim about this track', "where": ""})
    if reason == "form" and (t not in by_clock or not turns(sections)[by_clock[t]]):
        problems.append({"kind": "reason", "what": 'a "form" note needs the time of a section where the form turns', "where": ""})
    section = by_clock.get(t)
    at = sections[section]["start"] if section is not None else starts[t]["start"] if t in starts else None
    fields = {"t": at, "clock": t, "reason": reason, "section": section}
    if reason == "outlier" and marked:
        fields["outlier"] = {k: marked[0][k] for k in ("name", "end", "place", "of")}
    return fields, problems


def _seconds(c: str) -> float | None:
    m = re.fullmatch(r"(\d+):(\d\d)", c or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def _within(t: str, o: dict) -> bool:
    s = _seconds(t)
    return s is not None and o["start"] - 1 <= s <= o["stop"]


def _checked(pack: dict, corpus, kind: str, reply: dict, limits: dict, max_notes: int, sections: list | None = None,
             track: str | None = None, max_form: int = MAX_FORM, outliers: list | None = None) -> tuple:
    """(items, problems): the texts of one reply with their checks. A notes reply holds several texts."""
    ids = {c["id"] for c in pack["claims"]} | {o["id"] for o in outliers or []}
    raw = reply.get("notes") if kind == "notes" else [reply]
    items, problems = [], []
    for n, r in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(r, dict):
            continue
        text = str(r.get("text") or "").strip()
        used = [u for u in r.get("used") or [] if u in ids]
        res = textcheck.check(text, pack, limits["note" if kind == "notes" else kind], corpus)
        lifts_allowed = MAX_LIFTS[kind]
        if kind != "notes" and len(res["lifts"]) > lifts_allowed:
            res["problems"].append({"kind": "quote", "what": f"{len(res['lifts'])} verbatim quotes; the most is {lifts_allowed}", "where": ""})
            res["ok"] = False
        item = {"text": text, "words": res["words"], "used": used, "lifts": res["lifts"], "foot": foot(pack, used, res["lifts"]),
                "ok": res["ok"], "problems": res["problems"]}
        if kind == "notes":
            item["where"] = str(r.get("where") or "").strip()
            if sections:
                fields, bad = _placed(r, used, sections, pack, track, outliers)
                item |= fields
                item["problems"] = res["problems"] = res["problems"] + bad
                item["ok"] = not res["problems"]
            for p in res["problems"]:
                problems.append(p | {"what": f"note {n + 1}: {p['what']}"})
        else:
            problems += res["problems"]
        items.append(item)
    if kind == "notes" and len(items) > max_notes:
        problems.append({"kind": "limit", "what": f"{len(items)} notes; the most is {max_notes}", "where": ""})
    formed = [i for i in items if i.get("reason") == "form"]
    if len(formed) > max_form:
        problems.append({"kind": "limit", "what": f'{len(formed)} "form" notes; the most is {max_form}', "where": ""})
        for i in formed[max_form:]:  # the later ones go if the second call keeps them
            i["ok"] = False
            i["problems"] = i["problems"] + [problems[-1]]
    measured = [i for i in items if i.get("reason") == "outlier"]
    if len(measured) > MAX_OUTLIER:
        problems.append({"kind": "limit", "what": f'{len(measured)} "outlier" notes; the most is {MAX_OUTLIER}', "where": ""})
        for i in measured[MAX_OUTLIER:]:
            i["ok"] = False
            i["problems"] = i["problems"] + [problems[-1]]
    if kind != "notes" and not items:
        problems.append({"kind": "limit", "what": "no text in the reply", "where": ""})
    return items, problems


def write_one(pack: dict, kind: str, track: str | None = None, *, writer: str = WRITER, effort: str = "low", ledger: Path | None = None,
              limits: dict | None = None, max_notes: int = MAX_NOTES, chat=None, corpus=None, mark: dict | None = None,
              already: str = "", sections: list | None = None, max_form: int = MAX_FORM, outliers: list | None = None) -> dict:
    """One text (or the notes of one track): the call, the check, and one more call when the check fails.

    `mark` adds fields to the ledger lines of these calls (a bench round, a job id). `sections` is the section map
    of the track from a hearing model: a note may then take its time and what is heard from the map.
    """
    limits = limits or LIMITS
    sections = sections if kind == "notes" else None
    outliers = outliers if sections else None
    if sections:
        corpus = textcheck.pack_corpus(pack, extra=map_texts(sections) + [clock(o[k]) for o in outliers or [] for k in ("start", "stop")])
    corpus = corpus or textcheck.pack_corpus(pack)
    if kind == "panel":
        corpus = panel_corpus(pack)
        msgs = panel_messages(pack, limits)
    else:
        msgs = messages(pack, kind, track, limits, max_notes, already, sections, max_form, outliers)
    attempts, items, problems = [], [], []
    for attempt in (1, 2):
        reply = ledger_mod.call(writer, msgs, ledger=ledger, what=kind, record=pack["record"], effort=effort, timeout=TIMEOUT,
                                chat=chat, track=track or "", attempt=attempt, **(mark or {}))
        items, problems = _checked(pack, corpus, kind, reply, limits, max_notes, sections, track, max_form, outliers)
        attempts.append({"attempt": attempt, "problems": problems, "reply": reply})
        if not problems:
            break
        msgs = msgs + [
            {"role": "assistant", "content": json.dumps(reply, ensure_ascii=False)},
            {"role": "user", "content": "Code rejected this text. Each line names one miss:\n" + textcheck.tell(problems) +
             "\n\nWrite it again in the same JSON shape. A name or a number that the pack does not hold must go: remove the "
             "sentence or say it with what the pack holds. Words in “ ” marks must be an exact copy from a quote of the pack. "
             "Keep what was right."},
        ]
    out = {"kind": kind, "track": track, "ok": not problems, "attempts": len(attempts), "first_problems": attempts[0]["problems"]}
    if kind == "notes":
        # A note that still fails is not shown as a note. It stays on the record as failed.
        out["notes"] = [i for i in items if i["ok"]][:max_notes]
        out["failed"] = [i for i in items if not i["ok"]]
        out["ok"] = not out["failed"]
    else:
        out |= items[0] if items else {"text": "", "words": 0, "used": [], "lifts": [], "foot": [], "problems": problems}
        out["ok"] = not problems
    return out


def write_panel(pack: dict, *, writer: str = WRITER, effort: str = "low", ledger: Path | None = None, chat=None,
                mark: dict | None = None) -> dict:
    """The panel of one tag from its pack (`trane.v2.pack.build_tag`): one call, the check, one more call on a miss."""
    out = write_one(pack, "panel", writer=writer, effort=effort, ledger=ledger, chat=chat, mark=mark)
    out["tag"] = pack["tag"]
    return out


def write_record(pack: dict, *, writer: str = WRITER, effort: str = "low", ledger: Path | None = None, limits: dict | None = None,
                 max_notes: int = MAX_NOTES, only: list | None = None, chat=None, log=print, mark: dict | None = None,
                 hearing: dict | None = None, max_form: int = MAX_FORM, outliers: dict | None = None) -> dict:
    """Every text of one record. A track with no claim and no section map gets no call and no note.

    `hearing` is {track slug: {"sections": [...]}}: the section maps of a hearing model. `outliers` is
    {track slug: [...]} (`outliers()`): the measured outliers, a third reason of a note on a track with a map."""
    hearing, outliers = hearing or {}, outliers or {}
    import concurrent.futures

    corpus = textcheck.pack_corpus(pack)
    jobs = [("essay", None)]
    if pack.get("featured"):
        jobs.append(("featured", pack["featured"]))
    with_claims = {c["track"] for c in pack["claims"] if c["track"]}
    jobs += [("notes", t["slug"]) for t in pack["facts"]["tracks"] if t["slug"] in with_claims or (hearing.get(t["slug"]) or {}).get("sections")]
    if only:
        jobs = [j for j in jobs if j[0] in only]

    waits = []   # a bulk run: the calls whose answer comes with the next batch

    def one(job, already=""):
        try:
            r = write_one(pack, job[0], job[1], writer=writer, effort=effort, ledger=ledger, limits=limits, max_notes=max_notes,
                          chat=chat, corpus=corpus, mark=mark, already=already,
                          sections=(hearing.get(job[1]) or {}).get("sections") if job[0] == "notes" else None, max_form=max_form,
                          outliers=outliers.get(job[1]) if job[0] == "notes" else None)
        except ledger_mod.Pending:
            waits.append(job)
            return None
        except (model.ModelError, ledger_mod.ReplyError) as e:
            r = {"kind": job[0], "track": job[1], "ok": False, "error": str(e)[:300], "attempts": 0}
        log(f"  {job[0]:8} {job[1] or '':44} {'ok' if r['ok'] else 'FAILED'} after {r['attempts']} call(s)"
            + (f", {len(r.get('notes', []))} notes" if job[0] == "notes" else f", {r.get('words', 0)} words"))
        return r

    # The notes of the featured track wait for its text: a note must not say it again.
    feat_notes = ("notes", pack.get("featured"))
    first = [j for j in jobs if j != feat_notes]
    done = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for job, r in zip(first, pool.map(one, first)):
            done[job] = r
    if feat_notes in jobs and ("featured", pack["featured"]) not in waits:
        done[feat_notes] = one(feat_notes, (done.get(("featured", pack.get("featured"))) or {}).get("text", ""))
    if waits:
        raise ledger_mod.Pending(f"{len(waits)} texts of {pack['record']}")
    return {
        "version": VERSION, "record": pack["record"], "writer": writer, "effort": effort, "pack_version": pack["version"],
        "reader": pack["reader"], "limits": limits or LIMITS, "max_notes": max_notes,
        "written_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "essay": done.get(("essay", None)),
        "featured": done.get(("featured", pack.get("featured"))),
        "notes": {j[1]: done[j] for j in jobs if j[0] == "notes"},
    }


# ---------------- the paths (trane-a99) ----------------

PATH_LIMITS = {"title": 8, "intro": 80, "line": 30}
PATH_RULES = RULES.replace(
    "You get the source pack of one record: the facts of its discography, and claims taken from the stored literature. "
    "Each claim has a weight: the number of independent sources that state it. Under a claim stand the words of its \\\nsources.".replace("\\\n", ""),
    "You get one path: a chain of clips, about 30 seconds each, from tracks of different records. Code found the chain "
    "and fixed its order. For each step you get the track, its record, its players, what the clip shows, and what joins "
    "it with the step before; where the stored literature speaks about a step, the words of the critic stand under it.")
assert PATH_RULES != RULES
_WEIGHT = RULES[RULES.index("What matters is what independent sources repeat."):RULES.index("How to write:")]
PATH_RULES = PATH_RULES.replace(
    _WEIGHT,
    "What matters is what the listener can hear stay or change from one clip to the next. You may say in your own words "
    "what ties the clips together; every fact still comes from what you are given. Never mention code, a measurement, a "
    "curve, a score, a ranking or the library: say what is heard.\n\n")
PATH_RULES = PATH_RULES.replace("Start with the heaviest claim about what the record is or does, not with a date or a place.",
                                "Start with what the listener follows from clip to clip, not with a date or a place.")
assert _WEIGHT not in PATH_RULES and "Start with the heaviest claim" not in PATH_RULES

PATH_KINDS = {
    "player": "one player on records of several leaders, in the order of the recording dates. The reason of a step says "
              "what differs or agrees between the two tracks.",
    "term": "one term of the glossary at one moment of each track, in the order of the recording dates. Each moment comes "
            "from a critic's passage about that passage, or from the audio.",
    "measure": "one property of the sound that rises or falls from clip to clip. Two neighbours also have common ground.",
    "tune": "one tune across the years, in the order of the recording dates.",
}

KINDS["path"] = """Write the texts of this path.

{title_task}- "intro": {intro} words at most. It tells the listener what to follow through the clips, and why these tracks \
stand in one line. It does not list the tracks.
- "lines": one line per step, in the order of the steps, {line} words at most each: {n} lines. A line says what to listen \
for in that clip; from the second step on, against the clip before. No line repeats another.

Name a player for an instrument only when the step lists exactly one player of that instrument. At most {lifts} verbatim \
quote in all, and only in the intro.

Reply with one JSON object: {{{title_key}"intro": "…", "lines": ["…", "…"], "used": ["c2"]}}. `used` lists the ids of the \
claims the texts draw on."""
MAX_LIFTS["path"] = 1

KINDS["pick"] = """Below stand {n} candidate paths that code found. Keep the ones that are worth a listener's time: {most} \
at most.

Keep a path when its clips, heard in order, let a listener follow one thing and hear it change or hold. Refuse a path \
whose steps all say the same thing with nothing to hear between them, a path that only lists records, and of two paths \
that tell the same story the weaker one. You judge the chains as they stand: you cannot add, remove or move a step.

Reply with one JSON object: {{"keep": ["<id>", "<id>"], "refuse": {{"<id>": "why, in a few words"}}}}."""


def path_view(pack: dict, full: bool = True) -> str:
    """One path as the writer sees it. `full` adds the players, the clips and the words of the critics."""
    f = pack["facts"]
    lines = [f"Path [{pack['path']}]: {f['title']}", f"Kind: {PATH_KINDS.get(f['kind'], f['kind'])}", "Steps, in order:"]
    by_step = {}
    for c in pack["claims"]:
        by_step.setdefault(c["step"], []).append(c)
    for st in f["steps"]:
        lines.append(f"{st['n']}. “{st['title']}”, from {st['record']} ({st['artist']}, {st['year'] or 'n.d.'})"
                     + (f". Clip {clock(st['clip'][0])} to {clock(st['clip'][1])}." if full else ""))
        if full and st["players"]:
            lines.append("   Players: " + "; ".join(p["name"] + (f" ({', '.join(p['roles'])})" if p["roles"] else "") for p in st["players"]))
        for c in by_step.get(st["n"], []):
            if c["text"]:
                lines.append(f"   {c['id'] if full else '-'} {'What joins it with the step before' if c.get('role') == 'link' else 'What this clip shows'}"
                             f" (made by code): {c['text']}")
            for q in c["support"] if full else []:
                src = pack["sources"][q["source"]]
                lines.append(f"      {c['id']} LIFT {src['author'] or short_name(q['source'], src)}, {src['year'] or 'n.d.'}: “{q['quote']}”")
    return "\n".join(lines)


def path_corpus(pack: dict, extra: list | None = None) -> textcheck.Corpus:
    """What a path text may name: the pack, the records, artists and years of its steps, the times of its clips, and
    a count up to the number of its steps."""
    f = pack["facts"]
    more = list(f.get("words") or []) + [str(n) for n in range(2, len(f["steps"]) + 1)]
    for st in f["steps"]:
        more += [st["record"], st["artist"], str(st["year"] or ""), st["recorded_on"], clock(st["clip"][0]), clock(st["clip"][1])]
    return textcheck.pack_corpus(pack, extra=more + list(extra or []))


def pick_paths(packs: list, *, most: int, writer: str = WRITER, effort: str = "low", ledger: Path | None = None, chat=None,
               mark: dict | None = None) -> list:
    """The ids of the candidate paths that the model keeps: one call. An id that is no candidate is dropped, and so is
    every id past `most`."""
    if not packs:
        return []
    seen = "\n\n".join(path_view(p, full=False) for p in packs)
    msgs = [{"role": "system", "content": PATH_RULES}, {"role": "user", "content": seen + "\n\n" + KINDS["pick"].format(n=len(packs), most=most)}]
    reply = ledger_mod.call(writer, msgs, ledger=ledger, what="pick", record="paths", effort=effort, timeout=TIMEOUT, chat=chat, **(mark or {}))
    ids = {p["path"] for p in packs}
    keep = [i for i in dict.fromkeys(reply.get("keep") or []) if i in ids]
    return keep[:most]


def _path_checked(pack: dict, corpus, reply: dict, title: str | None, limits: dict) -> tuple:
    """(texts, problems) of one reply. Every text passes the text check; the lines are as many as the steps."""
    n = len(pack["facts"]["steps"])
    problems = []

    def one(name: str, text: str, limit: int) -> dict:
        res = textcheck.check(text, pack, limit, corpus)
        for p in res["problems"]:
            problems.append(p | {"what": f"{name}: {p['what']}"})
        return res

    out = {"title": title or str(reply.get("title") or "").strip(), "intro": str(reply.get("intro") or "").strip(),
           "lines": [str(x or "").strip() for x in (reply.get("lines") if isinstance(reply.get("lines"), list) else [])]}
    if title is None:
        res = one("title", out["title"], limits["title"])
        if res["lifts"] or "“" in out["title"] and len(textcheck.quoted(out["title"])) > 1:
            problems.append({"kind": "quote", "what": "title: no verbatim quote in a title", "where": ""})
        if out["title"].endswith("."):
            out["title"] = out["title"].rstrip(".")
    intro = one("intro", out["intro"], limits["intro"])
    if len(intro["lifts"]) > MAX_LIFTS["path"]:
        problems.append({"kind": "quote", "what": f"intro: {len(intro['lifts'])} verbatim quotes; the most is {MAX_LIFTS['path']}", "where": ""})
    lifts = list(intro["lifts"])
    if len(out["lines"]) != n:
        problems.append({"kind": "limit", "what": f"{len(out['lines'])} lines; the path has {n} steps and needs {n} lines", "where": ""})
    for i, line in enumerate(out["lines"], 1):
        res = one(f"line {i}", line, limits["line"])
        if res["lifts"]:
            problems.append({"kind": "quote", "what": f"line {i}: a verbatim quote stands only in the intro", "where": ""})
    ids = {c["id"]: c for c in pack["claims"]}
    used = [u for u in reply.get("used") or [] if u in ids]
    refs = [s["source"] for u in used for s in ids[u]["support"]] + [x["source"] for x in lifts]
    out["sources"] = [f"source:{sid}" for sid in dict.fromkeys(refs)]
    out["used"] = used
    return out, problems


def write_path(pack: dict, *, title: str | None = None, writer: str = WRITER, effort: str = "low", ledger: Path | None = None,
               chat=None, mark: dict | None = None, limits: dict | None = None) -> dict:
    """The texts of one path from its pack (`trane.v2.paths.pack`): the title, the intro and one line per step.
    One call, the check, one more call on a miss. `title` keeps the title of a path that grows: the call then writes
    the intro and the lines only. The writer names no track and adds none: the lines belong to the steps by their order."""
    limits = limits or PATH_LIMITS
    corpus = path_corpus(pack, extra=[title] if title else None)
    n = len(pack["facts"]["steps"])
    title_task = (f'The path has its title already: “{title}”. Do not write a title.\n' if title else
                  f'- "title": {limits["title"]} words at most, in sentence case: a capital only on the first word and on names. '
                  "It names what the path follows. No colon, no full stop.\n")
    task = KINDS["path"].format(title_task=title_task, title_key="" if title else '"title": "…", ', intro=limits["intro"],
                                line=limits["line"], n=n, lifts=MAX_LIFTS["path"])
    msgs = [{"role": "system", "content": PATH_RULES}, {"role": "user", "content": path_view(pack) + "\n\n" + task}]
    attempts, texts, problems = [], {}, []
    for attempt in (1, 2):
        reply = ledger_mod.call(writer, msgs, ledger=ledger, what="path", record=pack["path"], effort=effort, timeout=TIMEOUT,
                                chat=chat, attempt=attempt, **(mark or {}))
        texts, problems = _path_checked(pack, corpus, reply, title, limits)
        attempts.append({"attempt": attempt, "problems": problems, "reply": reply})
        if not problems:
            break
        msgs = msgs + [
            {"role": "assistant", "content": json.dumps(reply, ensure_ascii=False)},
            {"role": "user", "content": "Code rejected these texts. Each line names one miss:\n" + textcheck.tell(problems) +
             "\n\nWrite them again in the same JSON shape. A name or a number that you were not given must go: remove the "
             "sentence or say it with what you were given. Words in “ ” marks must be a track title or an exact copy from "
             "a quote marked LIFT. Keep what was right."},
        ]
    return texts | {"path": pack["path"], "ok": not problems, "attempts": len(attempts), "problems": problems,
                    "first_problems": attempts[0]["problems"], "written_by": f"{writer}@{VERSION}"}


# ---------------- the connections (trane-a108) ----------------

CONNECTION_LIMITS = {"head": 8, "body": 80}
MAX_LIFTS["connection"] = 1
CONNECTION_RULES = RULES.replace(
    "You get the source pack of one record: the facts of its discography, and claims taken from the stored literature. "
    "Each claim has a weight: the number of independent sources that state it. Under a claim stand the words of its \\\nsources.".replace("\\\n", ""),
    "You get the story of one connection between two records, as points. An interpreter chose the connection and stated "
    "the points. Under a point stand its grounds: a critic's words, a claim of a book, a fact that code found. A point "
    "marked MEMORY rests on the interpreter's knowledge of the history of jazz, and no stored source carries it.")
assert CONNECTION_RULES != RULES
CONNECTION_RULES = CONNECTION_RULES.replace(
    "You write from the pack only.", "You write from the points, their grounds and the facts of the two records only.")
CONNECTION_RULES = CONNECTION_RULES.replace(
    _WEIGHT,
    "You are the last mile. You add no point, no reason and no fact: you say what the points say, in order of what matters. "
    "You need not use every point. Never mention code, an engine, a measurement, a score or the library: say what is "
    "heard.\n\n")
CONNECTION_RULES = CONNECTION_RULES.replace("Start with the heaviest claim about what the record is or does, not with a date or a place.",
                                            "Start with what joins the two records or what divides them, not with a date or a place.")
assert _WEIGHT not in CONNECTION_RULES and "Start with the heaviest claim" not in CONNECTION_RULES and "You write from the pack only" not in CONNECTION_RULES

KINDS["connection"] = """Write the text of this connection.

- "head": {head} words at most, in sentence case: a capital only on the first word and on names. It names what joins the \
two records or what divides them. No colon, no full stop, no record title.
- "sentences": the body, sentence by sentence, {body} words at most in all. With each sentence, "points": the ids of the \
points that it states. Every sentence states at least one point.

The text stands on the pages of both records and reads the same from each: name both records by their titles, each \
title between asterisks (*Kind of Blue*), and never write "this record". Tell one short story: what joins the two or \
what divides them, and what a listener hears of it.{manner}

State a MEMORY point as plainly as any other; the page marks the sentence. Keep a MEMORY point in a sentence of its \
own, apart from the grounded points. {tracks}A track title stands in “ ” marks. A title between asterisks is always \
the record: when a point puts a title in quotation marks, it speaks of the track of that name, so keep the quotation \
marks or write "the title track". At most {lifts} verbatim quote.

Reply with one JSON object: {{"head": "…", "sentences": [{{"text": "…", "points": ["p1"]}}, {{"text": "…", "points": ["p2", "p3"]}}]}}."""


# How the body reads. `plain`: the rule of every other text of the new version, one idea per sentence. `told`: a paragraph
# that joins the points by their reasons. The bench of trane-a108 showed both, and Marco picked `told` (pre-brief q3,
# 2026-12-23).
CONNECTION_DEFAULT = "told"
CONNECTION_MANNER = {
    "plain": "",
    "told": " Write the body as one paragraph of three to five sentences, as a person would tell it aloud. Join the points by "
            "their reasons: because, while, yet, so. One sentence may state two or three points. For this text, that replaces "
            "the rule of one idea per sentence. The other rules hold.",
}


def connection_view(pack: dict) -> str:
    """One pair of records as the writer sees it: the facts of the two, the points with their grounds, the track pairs."""
    lines = []
    for f in pack["facts"]["records"]:
        lines += [f"Record: *{f['title']}*, by {f['artist']} ({f['year'] or 'n.d.'})", f"  Recorded: {f['recorded'] or 'unknown'}. Label: {f['label'] or 'unknown'}.",
                  "  Players: " + ("; ".join(f["players"]) or "the store holds none")]
    lines += ["", "The points of the story:"]
    for p in pack["claims"]:
        lines.append(f"{p['id']} [{'MEMORY' if p['memory'] else 'grounded'}] {p['text']}")
        for r in p["grounds"]:
            if r.get("source"):
                words = r.get("words") or []
                said = "; ".join(f"“{w}”" for w in (words if isinstance(words, list) else [words]))
                lift = "LIFT " if r["kind"] != "chapter" else ""
                lines.append(f"     {lift}{r.get('who', '')}, {r.get('year') or 'n.d.'}: {said}")
            else:
                lines.append(f"     found by code: {r.get('says', '')}")
        if p["facts"]:
            lines.append("     from the facts of the two records")
    if pack["tracks"]:
        lines += ["", "The pairs of tracks that the page plays under the text, one clip of each:"]
        lines += [f"- “{t['titles'][0]}” and “{t['titles'][1]}”: {t['says']}" for t in pack["tracks"]]
    return "\n".join(lines)


TITLE_TRACK = re.compile(r"\btitle (?:track|piece|tune|song)\b", re.I)   # "the title track" says the track as well as quotation marks do


def _names_title(text: str, title: str) -> bool:
    """Does the text name the record? The whole title, or its head before a colon or a bracket."""
    heads = [title] + [re.split(cut, title, maxsplit=1)[0].strip() for cut in (r"\s*\(", r":\s", r"!+")]
    low = textcheck.title_key(re.sub(r"[*“”\"]", "", text))
    return any(h and textcheck.title_key(h) in low for h in heads)


def _connection_checked(pack: dict, reply: dict, limits: dict) -> tuple:
    """(text, problems) of one reply. The head and the body pass the text check against everything the writer saw.
    Then each sentence is read against its own points: a sentence may name only what the facts of the two records,
    its points and their grounds hold. A sentence is marked `memory` when one of its points is."""
    points = {p["id"]: p for p in pack["claims"]}
    holds = pack["holds"]
    everything = textcheck.Corpus(holds["facts"] + [x for xs in holds["points"].values() for x in xs])
    problems = []
    head = str(reply.get("head") or "").strip().rstrip(".")
    raw = reply.get("sentences") if isinstance(reply.get("sentences"), list) else []
    sentences = []
    for n, s in enumerate(raw, 1):
        text = str((s or {}).get("text") or "").strip() if isinstance(s, dict) else ""
        ids = [i for i in ((s or {}).get("points") or []) if i in points] if isinstance(s, dict) else []
        if not text:
            continue
        if not ids:
            problems.append({"kind": "point", "what": f"sentence {n} states no point of the list: give the ids of the points it states", "where": text})
        memory = any(points[i]["memory"] for i in ids)
        own = textcheck.Corpus(holds["facts"] + [x for i in ids for x in holds["points"][i]])
        bare = textcheck.QUOTED.sub(textcheck._blank, text)
        for kind, what in textcheck.held(bare, own):
            problems.append({"kind": kind, "what": f"sentence {n}: {what} stands in none of its points ({', '.join(ids) or 'none'})", "where": text})
        if memory:   # which record holds a piece is a credit: memory names a track only where the store holds it
            known = {textcheck.title_key(t["title"]) for t in pack["facts"]["tracks"]} | {textcheck.title_key(f["title"]) for f in pack["facts"]["records"]}
            for span in textcheck.quoted(text):
                if textcheck._title_like(span) and textcheck.title_key(span) not in known:
                    problems.append({"kind": "title", "what": f"sentence {n}: “{span}” is no track of the two records in the store", "where": text})
        for title in pack["facts"].get("twins") or []:   # a record and a track with one title: the point says which
            key, said = textcheck.title_key(title), " ".join(points[i]["text"] for i in ids)
            if any(textcheck.title_key(q) == key for q in textcheck.quoted(said)) and re.search(r"\*" + re.escape(title) + r"\*", text) \
                    and not any(textcheck.title_key(q) == key for q in textcheck.quoted(text)) and not TITLE_TRACK.search(text):
                problems.append({"kind": "title", "what": f"sentence {n}: its point speaks of the track “{title}”, and the sentence names the record "
                                 f"*{title}*: write the track in quotation marks", "where": text})
        sentences.append({"text": text, "points": ids, "memory": memory,
                          "grounds": sorted({r for i in ids for r in points[i]["refs"]})})
    body = " ".join(s["text"] for s in sentences)
    res = textcheck.check(head, pack, limits["head"], everything)
    problems += [p | {"what": f"head: {p['what']}"} for p in res["problems"]]
    if res["lifts"] or "“" in head:
        problems.append({"kind": "quote", "what": "head: no quotation marks in the head", "where": ""})
    res = textcheck.check(body, pack, limits["body"], everything)
    problems += [p for p in res["problems"] if p["kind"] not in ("name", "number")]   # the sentences were read one by one
    if len(res["lifts"]) > MAX_LIFTS["connection"]:
        problems.append({"kind": "quote", "what": f"{len(res['lifts'])} verbatim quotes; the most is {MAX_LIFTS['connection']}", "where": ""})
    for f in pack["facts"]["records"]:
        if not _names_title(body, f["title"]):
            problems.append({"kind": "limit", "what": f"the body does not name the record {f['title']}", "where": ""})
    refs = [s["source"] for i in {i for x in sentences for i in x["points"]} for s in points[i]["support"]] + [x["source"] for x in res["lifts"]]
    return {"head": head, "body": body, "sentences": sentences, "words": res["words"], "lifts": res["lifts"],
            "sources": [f"source:{sid}" for sid in dict.fromkeys(refs)], "memory": sum(1 for s in sentences if s["memory"])}, problems


def write_connection(pack: dict, *, writer: str = WRITER, effort: str = "low", ledger: Path | None = None, chat=None,
                     mark: dict | None = None, limits: dict | None = None, manner: str = CONNECTION_DEFAULT) -> dict:
    """The text of one pair of records from its story (`trane.v2.curate.story`): a head and a body, sentence by
    sentence. One call, the check, one more call on a miss. A text that fails twice is not shown: the curator drops
    the connection from its list."""
    limits = limits or CONNECTION_LIMITS
    tracks = "The page plays the pairs of tracks under the text: you may point at one. " if pack["tracks"] else ""
    task = KINDS["connection"].format(head=limits["head"], body=limits["body"], lifts=MAX_LIFTS["connection"], tracks=tracks,
                                      manner=CONNECTION_MANNER[manner])
    msgs = [{"role": "system", "content": CONNECTION_RULES}, {"role": "user", "content": connection_view(pack) + "\n\n" + task}]
    attempts, text, problems = [], {}, []
    for attempt in (1, 2):
        reply = ledger_mod.call(writer, msgs, ledger=ledger, what="connection", record=pack["record"], effort=effort, timeout=TIMEOUT,
                                chat=chat, attempt=attempt, **(mark or {}))
        text, problems = _connection_checked(pack, reply, limits)
        attempts.append({"attempt": attempt, "problems": problems, "reply": reply})
        if not problems:
            break
        msgs = msgs + [
            {"role": "assistant", "content": json.dumps(reply, ensure_ascii=False)},
            {"role": "user", "content": "Code rejected this text. Each line names one miss:\n" + textcheck.tell(problems) +
             "\n\nWrite it again in the same JSON shape. A name or a number that the points of a sentence do not hold must go: "
             "remove it, or say it with what those points hold. Words in “ ” marks must be a track title or an exact copy "
             "from words marked LIFT. Keep what was right."},
        ]
    return text | {"pair": pack["pair"], "ok": not problems, "attempts": len(attempts), "problems": problems,
                   "first_problems": attempts[0]["problems"], "written_by": f"{writer}@{VERSION}", "manner": manner}


# ---------------- the batch form ----------------


def _api(url: str, body: dict | None = None, method: str | None = None) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(body).encode() if body is not None else None, method=method,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {sources.env('OPENROUTER_API_KEY')}", "X-Title": "trane write"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise model.ModelError(f"OpenRouter {e.code}: {e.read()[:400].decode('utf-8', 'replace')}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise model.ModelError(f"OpenRouter unreachable: {e}") from e


def batch_submit(requests: list, writer: str = WRITER, effort: str = "low") -> dict:
    """Send many calls as one batch at half the price. `requests` is [(custom_id, messages)]. Returns the batch object.

    The model id is the plain one: the batch endpoint picks the batch form. `requests` must be the last key of the body.
    """
    body = {"endpoint": "/v1/chat/completions", "model": writer, "completion_window": "24h", "requests": [
        {"custom_id": cid, "body": {"model": writer, "messages": msgs, "reasoning": {"effort": effort},
                                    "response_format": {"type": "json_object"}, "usage": {"include": True}}}
        for cid, msgs in requests]}
    return _api(BATCH_URL, body)


def batch_get(batch_id: str) -> dict:
    """The batch object. Its `status` ends as completed, failed, expired or cancelled; `results` then holds one row per call."""
    return _api(f"{BATCH_URL}/{batch_id}")


def batch_replies(batch: dict) -> dict:
    """custom_id -> the parsed JSON reply, or an error string, for a finished batch."""
    out = {}
    for row in batch.get("results") or []:
        body = (row.get("response") or {}).get("body") or {}
        try:
            out[row["custom_id"]] = ledger_mod.parse_json(body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError, ledger_mod.ReplyError) as e:
            out[row["custom_id"]] = {"error": str(row.get("error") or e)[:300]}
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pack", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default=WRITER)
    ap.add_argument("--effort", default="low")
    ap.add_argument("--ledger", type=Path)
    ap.add_argument("--only", nargs="*", choices=list(KINDS))
    args = ap.parse_args(argv)
    pack = json.loads(args.pack.read_text())
    texts = write_record(pack, writer=args.model, effort=args.effort, ledger=args.ledger, only=args.only)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(texts, ensure_ascii=False, indent=1) + "\n")
    bad = [k for k in ("essay", "featured") if texts.get(k) and not texts[k]["ok"]] + [t for t, n in texts["notes"].items() if not n["ok"]]
    if bad:
        print("failed the check:", ", ".join(bad))
        sys.exit(1)


if __name__ == "__main__":
    main()
