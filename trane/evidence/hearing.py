"""The section map of a track, from a hearing model (trane-a87).

A hearing model is a model that takes audio in. The listening bench (`trane-a86`) proved one reader on who
leads, where the leader changes, and which horns and which piano play: Gemini 4 Carbon at low reasoning, with
no title in the prompt. This module asks that reader for the section map of one whole track: where the music
changes, who leads, and one or two plain sentences on what is heard. The notes of the new version take their
time and their turn of the form from this map (`trane.v2.write.write_record(pack, hearing=...)`), and the
`features` stage takes the share that each instrument leads from it.

The prompt names no record, no tune and no player: a model that knows the title can answer from memory. It
gets the list of instruments only. It says nothing about what the bass and the drums play, and nothing about
a steady or a free beat: no reader is proven on those, and code measures them.

Every call costs money (0.007 to 0.009 USD per minute of audio). `hear()` writes one ledger line per call and
makes no call once the ledger holds the budget. The audio goes out as 64 kb/s mono mp3.
"""

import base64
import os
import re
import subprocess
import tempfile
from pathlib import Path

from trane.evidence import core
from trane.v2 import ledger as ledger_mod



def ledger_path() -> Path:
    """The ledger of the hearing stage: one line per call, beside the evidence."""
    return core.EVIDENCE / "hearing-ledger.jsonl"

HEARER = "google/gemini-4-carbon"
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


def mp3_bytes(audio: Path) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=".mp3") as f:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio), "-vn", "-ac", "1", "-b:a", "64k",
                        "-map_metadata", "-1", f.name], check=True)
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


def hear(audio: Path, duration: float, instrument_list: str, *, ledger: Path, cap: float, key: str = "",
         version: str = VERSION, mp3: bytes | None = None, chat=None) -> dict:
    """One call: the section map of one track. `cap` is the budget in USD that the ledger may hold.
    Raises BudgetSpent before a call that would start above it."""
    if spent(ledger) >= cap:
        raise BudgetSpent(f"the hearing budget of {cap} USD is spent (ledger {ledger}): no call")
    prompt = PROMPTS[version].format(dur=duration, instruments=instrument_list, kinds=", ".join(KINDS), changes=", ".join(CHANGES))
    data = mp3 if mp3 is not None else mp3_bytes(audio)
    messages = [{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "input_audio", "input_audio": {"data": base64.b64encode(data).decode(), "format": "mp3"}}]}]
    answer = ledger_mod.call(HEARER, messages, ledger=ledger, what="hear", record=key, effort=EFFORT, timeout=900, chat=chat,
                             audio_s=round(duration), prompt=version)
    return {"hearer": HEARER, "effort": EFFORT, "prompt": version, "duration": round(duration, 3),
            "instruments": instrument_list, "sections": clean(answer, duration)}

