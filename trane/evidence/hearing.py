"""The section map of a track, from a hearing model (trane-a87).

A hearing model is a model that takes audio in. The listening bench (`trane-a86`) measured the readers on who leads,
where the leader changes, and which horns and which piano play. Two passed: Gemini 4 Carbon and GPT-6.3 Astra, at low
reasoning, with no title in the prompt. The setting TRANE_MODELS picks one (`trane.v2.provider`). This module asks it for the section map of one whole track: where the music
changes, who leads, and one or two plain sentences on what is heard. The notes of the new version take their
time and their turn of the form from this map (`trane.v2.write.write_record(pack, hearing=...)`), and the
`features` stage takes the share that each instrument leads from it.

The prompt names no record, no tune and no player: a model that knows the title can answer from memory. It
gets the list of instruments only. It says nothing about what the bass and the drums play, and nothing about
a steady or a free beat: no reader is proven on those, and code measures them.

Every call costs money (Carbon 0.007 to 0.009 USD per minute of audio, Astra about twice that). `hear()` writes one ledger line per call and
makes no call once the ledger holds the budget. The audio goes out as 64 kb/s mono mp3.
OpenAI takes at most 20 minutes in one recording: a longer track goes out in equal parts, one call each, and
`join` makes one map of them.
"""

import base64
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

from trane.evidence import core
from trane.v2 import ledger as ledger_mod
from trane.v2 import provider



def ledger_path() -> Path:
    """The ledger of the hearing stage: one line per call, beside the evidence."""
    return core.EVIDENCE / "hearing-ledger.jsonl"

EFFORT = "low"
VERSION = "2"
KINDS = ("intro", "theme", "solo", "collective", "trade", "interlude", "ending")
CHANGES = ("lead", "theme", "entry", "exit", "density", "loudness")

PROMPTS = {"2": """You hear a complete jazz recording ({dur:.0f} seconds). The instruments on it: {instruments}.
Report only what you hear in this audio. Do not name the recording, the tune, the composer or a player, even if you \
recognise them. Answer only with one JSON object, no prose:
{{
 "sections": [{{"start": seconds, "kind": the kind of section, "lead": who leads,
   "change": [what is new at the start of this section], "what": what a listener hears in it}}]
}}
A section is a span where the music keeps one character. Start a new section only where a listener hears a clear \
change: a new leader, the theme enters or returns, a horn or the piano enters or drops out and stays so, the \
density or the loudness shifts for good. A short dropout or a short fill is not a section.
In the first two minutes, give its own section to each entry of a horn or of the piano and to the first statement \
of the theme, however short. After the first two minutes a recording has at most one section per minute on \
average, and fewer when a long stretch keeps one character.
"kind" is one of: {kinds}. "theme": the band plays a composed melody. "solo": one player improvises and the \
others accompany. "collective": several players improvise together and nobody leads. "trade": players exchange \
short phrases in turn.
"lead": the instrument that leads, by its name from the list above, or "band" when nobody leads.
"change" is a list with any of: {changes}. "lead": a new leader. "theme": a composed melody enters or returns. \
"entry": a horn or the piano enters. "exit": a horn or the piano drops out. Use an empty list for the first section.
"what": one or two plain sentences about the instrument that leads and about the horns, the piano and the other \
melody instruments: which of them sound, how they play (high or low, fast or slow, long notes or short, loud or \
soft), and what changes. Do not say what the bass and the drums play, unless one of them leads. Do not say whether \
the beat is steady or free. Name instruments, never people. No judgement, no image, no history.
Start the first section at 0. Give times with one decimal."""}


# What a later part of a long track hears in place of the words for a whole recording.
PART_WORDS = {"2": (("You hear a complete jazz recording ({dur:.0f} seconds).", "You hear part {n} of {of} of one long jazz recording; this part lasts {dur:.0f} seconds."),
                    ("In the first two minutes, give its own section to each entry of a horn or of the piano and to the first statement \
of the theme, however short. After the first two minutes a recording has", "A recording has"))}
OPENAI_PART = 19 * 60     # seconds of one part: OpenAI refuses a recording over 20 minutes, or over 64 MiB once decoded
OPENAI_RATE = 24000       # samples a second: 19 minutes in 16-bit mono are 55 MB


class BudgetSpent(core.Stop):
    pass


def spent(ledger: Path) -> float:
    return sum(r.get("usd", 0.0) for r in ledger_mod.rows(ledger))


def budget() -> float:
    """The budget of the hearing calls in USD: `TRANE_HEARING_BUDGET_USD`. No budget, no call."""
    try:
        return float(os.environ.get("TRANE_HEARING_BUDGET_USD", "0"))
    except ValueError:
        return 0.0


def instruments(roles: list[str]) -> str:
    """The instrument list of the prompt, from the roles of the players of a record. No name of a person.
    Two players of one instrument read "2 × tenor saxophone"."""
    out = []
    for role in roles:
        for part in re.split(r"[;,]", re.sub(r"\(.*?\)", "", role)):
            part = re.sub(r"\bon .*$", "", part).strip().lower()
            if part and part != "leader" and len(part) < 40:
                out.append(part)
    counted = {}
    for i in out:
        counted[i] = counted.get(i, 0) + 1
    return ", ".join(f"{n} × {i}" if n > 1 else i for i, n in counted.items())


NOT_INSTRUMENTS = ("producer", "recording", "engineer", "leader", "liner notes", "mastering", "artwork", "photography",
                   "performer", "arranger", "performing orchestra", "design", "art direction", "graphic design", "transfer",
                   "other instruments", "conductor", "composer", "mix", "remaster")
GENERIC = {"bass": ("double bass", "electric bass"), "saxophone": ("saxophone",), "woodwind": ("saxophone", "clarinet", "flute", "oboe"),
           "brass": ("trumpet", "trombone", "cornet", "flugelhorn", "tuba", "horn"), "drums": ("drums",)}


def track_instruments(conn, track_id: str) -> str:
    """The instrument list of one track from the credits of the store: the credits of the track, and the
    credits of its record that name no track. One person counts once per instrument, and a general name
    ("bass", "woodwind") goes when the same person has the exact one ("double bass", "alto saxophone")."""
    record = track_id.split("/", 1)[0]
    on_track, on_record = {}, {}
    for c in conn.execute("SELECT tag, role, track FROM credits WHERE record = ? AND (track IS NULL OR track = ?)", (record, track_id)):
        for part in re.split(r"[;,]", re.sub(r"\(.*?\)", "", c["role"] or "")):
            part = re.sub(r"\bon .*$", "", part).strip()
            if len(re.findall(r"\b[A-Z][a-z]+", part)) >= 2:
                continue  # a person's name inside a long legacy line
            part = part.lower()
            if part and len(part) < 40 and "—" not in part and not part.startswith(NOT_INSTRUMENTS):
                (on_record if c["track"] is None else on_track).setdefault(c["tag"], set()).add(
                    "vocals" if part in ("vocal", "lead vocals") else part)
    # A player credited on the track keeps the instruments of that credit. A player credited on the record only
    # joins, unless such players outnumber the ones of the track: the record-level credits of a collection name
    # the players of every session.
    only_record = {k: v for k, v in on_record.items() if k not in on_track}
    people = dict(on_track) if len(on_track) >= 3 and len(only_record) > len(on_track) else {**only_record, **on_track}
    names = []
    for parts in people.values():
        for i in sorted(parts):
            exact = GENERIC.get(i, ())
            if any(j != i and any(e in j for e in exact) for j in parts):
                continue
            names.append(i)
    counted = {}
    for i in names:
        counted[i] = counted.get(i, 0) + 1
    return ", ".join(f"{n} × {i}" if n > 1 else i for i, n in counted.items()) or "not known"


def audio_seconds(audio: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(audio)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


def mp3_bytes(audio: Path, start: float = 0.0, length: float | None = None, rate: int | None = None) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=".mp3") as f:
        subprocess.run(["ffmpeg", "-v", "error", "-y", *(["-ss", f"{start:.3f}"] if start else []), "-i", str(audio),
                        *(["-t", f"{length:.3f}"] if length else []), "-vn", "-ac", "1", *(["-ar", str(rate)] if rate else []),
                        "-b:a", "64k", "-map_metadata", "-1", f.name], check=True)
        return Path(f.name).read_bytes()


def clean(answer: dict, dur: float) -> list:
    """The sections of an answer, in order, with only the fields and the values the prompt allows."""
    out = []
    for s in answer.get("sections") or []:
        try:
            start = round(float(s["start"]), 1)
        except (KeyError, TypeError, ValueError):
            continue
        if not 0 <= start < dur:
            continue
        out.append({"start": start, "kind": s.get("kind") if s.get("kind") in KINDS else "", "lead": str(s.get("lead") or "")[:40],
                    "change": [c for c in s.get("change") or [] if c in CHANGES], "what": str(s.get("what") or "").strip()})
    out.sort(key=lambda s: s["start"])
    if out:
        out[0]["change"] = []
    return out


def join(parts: list) -> list:
    """One map of the maps of the parts, [(start of the part, sections)]. A part that begins with the kind and the leader
    of the section before it goes on with that section: the cut is ours, not the music's."""
    out = []
    for at, sections in parts:
        for i, s in enumerate(sections):
            if i == 0 and out:
                if (s["kind"], s["lead"]) == (out[-1]["kind"], out[-1]["lead"]):
                    continue
                s = s | {"change": ["lead"] if s["lead"] != out[-1]["lead"] else []}
            out.append(s | {"start": round(s["start"] + at, 1)})
    return out


def hear(audio: Path, duration: float, instrument_list: str, *, ledger: Path, cap: float, key: str = "",
         version: str = VERSION, mp3: bytes | None = None, chat=None) -> dict:
    """The section map of one track: one call, or one per part when the track is too long for the hearer. `cap` is the
    budget in USD that the ledger may hold. Raises BudgetSpent before a call that would start above it."""
    hearer = provider.model_of("hearer")
    openai = hearer.startswith(provider.PREFIX)
    n = math.ceil(duration / OPENAI_PART) if openai else 1
    each = duration / n
    parts = []
    for i in range(n):
        if spent(ledger) >= cap:
            raise BudgetSpent(f"the hearing budget of {cap} USD is spent (ledger {ledger}): no call")
        text = PROMPTS[version]
        for whole, part in PART_WORDS[version] if n > 1 else ():
            if i or "{of}" in part:   # the first part keeps the rule for the opening of a recording
                assert whole in text
                text = text.replace(whole, part)
        prompt = text.format(dur=each, instruments=instrument_list, kinds=", ".join(KINDS), changes=", ".join(CHANGES), n=i + 1, of=n)
        rate = OPENAI_RATE if openai else None
        data = mp3 if mp3 is not None and n == 1 else mp3_bytes(audio, i * each, each if n > 1 else None, rate)
        messages = [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "input_audio", "input_audio": {"data": base64.b64encode(data).decode(), "format": "mp3"}}]}]
        answer = ledger_mod.call(hearer, messages, ledger=ledger, what="hear", record=key, effort=EFFORT, timeout=900, chat=chat,
                                 audio_s=round(each), prompt=version, **({"part": i + 1} if n > 1 else {}))
        parts.append((i * each, clean(answer, each)))
    return {"hearer": hearer, "effort": EFFORT, "prompt": version, "duration": round(duration, 3),
            "instruments": instrument_list, "sections": join(parts)} | ({"parts": n} if n > 1 else {})
