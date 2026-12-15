"""The hearing test of the writing bench: a hearing model maps each track into sections, for the notes.

Run from the repo root:

    uv run python bench/writing/hear.py [--record ID] [--track SLUG] [--again]

One call per whole track to the hearing reader of the listening bench (`trane-a86`): Gemini 4 Carbon at low
reasoning. The prompt names no record, no tune and no player: a model that knows the title can answer from
memory. It gets only the list of instruments. The answer is a section map: where the music changes, who
leads, and one plain sentence about what is heard. `hearing/<version>/<record>.json` keeps the maps (committed);
the version is the version of the prompt.

The audio goes out as 64 kb/s mono mp3, as in the listening bench. The copies stay in `data/bench/writing/audio/`
(git ignores them). Nothing is written to the music library. Every call writes a line in `ledger.jsonl`.

This is a test for the notes of the writing bench. The stage that hears every track of a record is `trane-a87`.
"""

import argparse
import base64
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import run  # noqa: E402

from trane import content  # noqa: E402
from trane.ask import model  # noqa: E402
from trane.v2 import ledger as ledger_mod  # noqa: E402
from trane.v2 import pack as pack_mod  # noqa: E402
from trane.v2 import store  # noqa: E402

HEARER = "google/gemini-4-carbon"
EFFORT = "low"
HEARING = HERE / "hearing"
AUDIO = ROOT / "data" / "bench" / "writing" / "audio"
KINDS = ("intro", "theme", "solo", "collective", "trade", "interlude", "ending")
CHANGES = ("lead", "theme", "entry", "exit", "density", "loudness")
VERSION = "2"
# Version 1 also asked for the pulse and for what every instrument does. The listening bench proved no reader on the
# pulse of a free track or on what the bass plays, and version 1 called the pulse of Meditations steady and its
# bass walking. Version 2 keeps the model to the leader, the theme, and the horns and the piano.

PROMPT = """You hear a complete jazz recording ({dur:.0f} seconds). The instruments on it: {instruments}.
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
Start the first section at 0. Give times with one decimal."""


def instruments(f: dict) -> str:
    """The instruments of the record, from the roles of its players. No name of a person."""
    out = []
    for p in f["players"]:
        for role in p["roles"]:
            for part in re.split(r"[;,]", re.sub(r"\(.*?\)", "", role)):
                part = re.sub(r"\bon .*$", "", part).strip().lower()
                if part and part != "leader" and len(part) < 40:
                    out.append(part)
    counted = {}
    for i in out:
        counted[i] = counted.get(i, 0) + 1
    return ", ".join(f"{n} × {i}" if n > 1 else i for i, n in counted.items())


def mp3_of(record: dict, track: dict) -> Path:
    src = content.MUSIC_ROOT / record["folder"] / track["file"]
    out = AUDIO / record["id"] / f"{track['slug']}.mp3"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-b:a", "64k", str(out)], check=True)
    return out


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


def hear(record: dict, track: dict, f: dict) -> dict:
    mp3 = mp3_of(record, track)
    prompt = PROMPT.format(dur=track["duration"], instruments=instruments(f), kinds=", ".join(KINDS), changes=", ".join(CHANGES))
    messages = [{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "input_audio", "input_audio": {"data": base64.b64encode(mp3.read_bytes()).decode(), "format": "mp3"}}]}]
    answer = ledger_mod.call(HEARER, messages, ledger=run.LEDGER, what="hear", record=record["id"], effort=EFFORT, timeout=900,
                             chat=run.capped_chat, track=track["slug"], audio_s=round(track["duration"]), prompt=VERSION)
    return {"hearer": HEARER, "effort": EFFORT, "prompt": VERSION, "duration": track["duration"], "sections": clean(answer, track["duration"])}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--record")
    ap.add_argument("--track")
    ap.add_argument("--again", action="store_true")
    args = ap.parse_args(argv)
    conn = store.reader()
    for r in run.records():
        if args.record and r["id"] != args.record:
            continue
        record = dict(conn.execute("SELECT id, folder FROM records WHERE id = ?", (r["id"],)).fetchone())
        f = pack_mod.facts(conn, r["id"])
        out = HEARING / VERSION / f"{r['id']}.json"
        maps = json.loads(out.read_text()) if out.exists() else {}
        for t in conn.execute("SELECT slug, file, duration FROM tracks WHERE record = ? ORDER BY disc, position", (r["id"],)):
            t = dict(t)
            if (args.track and t["slug"] != args.track) or (t["slug"] in maps and not args.again):
                continue
            try:
                maps[t["slug"]] = hear(record, t, f)
            except (model.ModelError, ledger_mod.ReplyError) as e:
                print(f"{r['id']}/{t['slug']}: FAILED {e}", flush=True)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(maps, ensure_ascii=False, indent=1) + "\n")
            n = maps[t["slug"]]["sections"]
            print(f"{r['id']}/{t['slug']}: {len(n)} sections over {t['duration'] / 60:.1f} min; spent {run.spent():.2f} USD", flush=True)


if __name__ == "__main__":
    main()
