"""Hearing models: models that take audio in, through OpenRouter.

Run from bench/:
  OPENROUTER_API_KEY=… uv run python candidates/audio_llm.py listen <reader> [options]
  uv run python candidates/audio_llm.py spend

  listen   send clips of the clip set (clips.py) and keep every answer
    --sends N      send each clip N times (default 1). Sends already on disk are kept
    --clips RE     only clips whose id matches the regular expression
    --edit NAME    only clips with this edit (base, cut, speed, swap, mute); repeat the flag for more
    --titled       the memory probe: the prompt also names the recording
    --full         whole tracks (clips.py full), with the section-map prompt
    --jobs N       calls in flight at once (default 4)
  spend    the ledger, per reader: calls, tokens, USD, and tokens and USD per minute of audio.
           Whole tracks have their own row ("<reader> whole"): a long call has less overhead per minute

A reader is a model with a reasoning setting (READERS). The prompt names no recording: a model
that knows the title can answer from memory. Only the memory probe names it.

Answers: data/bench/llm/answers/<reader>/<clip>.<send>.json (titled sends: <clip>.t<send>.json).
The ledger (data/bench/llm/spend.jsonl) records the tokens and the cost of every call: audio,
text, hidden reasoning and output. A run stops before the ledger passes CAP_USD. No call caps
the output tokens (standing rule 34). Clips go out as 64 kb/s mono mp3.
"""

import argparse
import base64
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import DATA, tracks, write_json  # noqa: E402

LLM = DATA / "llm"
LEDGER = LLM / "spend.jsonl"
ANSWERS = LLM / "answers"
CAP_USD = 40.0
RESERVE_USD = 0.5  # calls in flight when the cap check runs

# A reader: the model, and the reasoning setting sent with it (None: the model's default).
READERS = {
    "astra": {"model": "openai/gpt-6.3-astra"},
    "astra-high": {"model": "openai/gpt-6.3-astra", "reasoning": {"effort": "high"}},
    "hydrogen": {"model": "google/gemini-4-hydrogen"},
    "hydrogen-low": {"model": "google/gemini-4-hydrogen", "reasoning": {"effort": "low"}},
    "neon": {"model": "google/gemini-4-neon"},
    "neon-low": {"model": "google/gemini-4-neon", "reasoning": {"effort": "low"}},
    "carbon": {"model": "google/gemini-4-carbon"},
    "carbon-low": {"model": "google/gemini-4-carbon", "reasoning": {"effort": "low"}},
    "argon": {"model": "google/gemini-4-argon"},
}

INSTRUMENTS = ["sax", "trumpet", "trombone", "clarinet", "flute", "piano", "guitar", "vibes", "organ",
               "bass", "drums", "voice", "percussion", "other"]
LEADS = ["head", "sax", "trumpet", "trombone", "piano", "guitar", "vibes", "bass", "drums", "trade", "collective"]
BASS = ["walking", "pedal", "ostinato", "absent", "other"]

CLIP_PROMPT = """You hear a {dur:.0f}-second excerpt of a jazz recording.{title}
Report only what you hear in this audio. Answer only with one JSON object, no prose:
{{
 "instruments": [every instrument that sounds anywhere in the excerpt],
 "windows": [one entry for each of these spans, in this order: {spans}.
   {{"from": seconds, "to": seconds, "playing": [the instruments that sound in this span], "lead": who leads in this span, "bass": what the bass does in this span}}],
 "lead_changes": [{{"t": seconds from the excerpt start, "lead": who leads from there}}],
 "pulse": "steady" | "free",
 "tempo_bpm": the quarter-note tempo, or null when there is no steady pulse,
 "beats_per_bar": the number of beats in a bar, or null when there is no bar,
 "chords_per_bar": the mean number of chord changes in a bar, or null when there are no chords to follow
}}
Name instruments with these words only: {instruments}.
"lead" is one of {leads}. "head": the band plays the composed theme. An instrument: that player
improvises a solo. "trade": soloists exchange short phrases with the drummer. "collective": several
players improvise together and nobody leads. The first lead_changes entry has t = 0.
"bass" is one of {bass}. "walking": a new note on most beats. "pedal": one note held or repeated.
"ostinato": a short figure repeated. "absent": no bass sounds.
"chords_per_bar": 0 when one chord or one mode holds through the excerpt, 0.5 for a change every
two bars, 1 for a change in every bar, 2 for two changes in a bar.
Give times with one decimal."""

FULL_PROMPT = """You hear a complete jazz recording ({dur:.0f} seconds).{title}
Report only what you hear in this audio. Answer only with one JSON object, no prose:
{{
 "sections": [{{"start": seconds, "lead": who leads from there}}],
 "chorus_bars": the number of bars in one chorus, or null when there is no chorus,
 "form": the form of one chorus as letters, for example "AABA", "ABAC", "AAB"; "blues" for a blues; "free" when there is no chorus,
 "tempo_bpm": the quarter-note tempo, or null when there is no steady pulse,
 "beats_per_bar": the number of beats in a bar, or null when there is no bar
}}
A section is a span with one leader. "lead" is one of {leads}. "head": the band plays the composed
theme. An instrument: that player improvises a solo. "trade": soloists exchange short phrases with
the drummer. "collective": several players improvise together and nobody leads.
Start the first section at 0. Give times with one decimal."""

_lock = threading.Lock()


def ledger() -> list[dict]:
    if not LEDGER.exists():
        return []
    return [json.loads(line) for line in LEDGER.read_text().splitlines() if line.strip()]


def spent() -> float:
    return sum(row.get("cost") or 0 for row in ledger())


def spans_text(dur: float) -> str:
    edges = list(range(0, int(dur), 10)) + [round(dur)]
    if len(edges) > 2 and edges[-1] - edges[-2] < 5:  # a short tail joins the span before it
        edges.pop(-2)
    return ", ".join(f"{a}-{b}" for a, b in zip(edges, edges[1:]))


def prompt_for(clip: dict, titled: bool, full: bool) -> str:
    title = f'\nThe recording is: {clip["title"]}.' if titled else ""
    if full:
        return FULL_PROMPT.format(dur=clip["dur"], title=title, leads=", ".join(LEADS))
    return CLIP_PROMPT.format(dur=clip["dur"], title=title, spans=spans_text(clip["dur"]),
                              instruments=", ".join(INSTRUMENTS), leads=", ".join(LEADS), bass=", ".join(BASS))


def parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def ask(reader: str, prompt: str, mp3: Path, tag: str, audio_s: float) -> dict:
    cfg = READERS[reader]
    body = {"model": cfg["model"], "usage": {"include": True}, "temperature": 0,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "input_audio", "input_audio": {"data": base64.b64encode(mp3.read_bytes()).decode(), "format": "mp3"}}]}]}
    if cfg.get("reasoning"):
        body["reasoning"] = cfg["reasoning"]
    out = {}
    for attempt in range(3):
        with _lock:
            if spent() >= CAP_USD - RESERVE_USD:
                raise SystemExit(f"spend cap reached: {spent():.2f} of {CAP_USD} USD")
        t0 = time.time()
        try:
            j = httpx.post("https://openrouter.ai/api/v1/chat/completions", json=body, timeout=900,
                           headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"}).json()
        except (httpx.HTTPError, json.JSONDecodeError) as e:
            j = {"error": {"message": f"{type(e).__name__}: {e}"}}
        secs = round(time.time() - t0, 1)
        u = j.get("usage") or {}
        pd, cd = u.get("prompt_tokens_details") or {}, u.get("completion_tokens_details") or {}
        ok = "choices" in j and bool(parse(j["choices"][0]["message"].get("content")))
        row = {"reader": reader, "model": cfg["model"], "tag": tag, "ok": ok, "cost": u.get("cost"), "secs": secs,
               "audio_s": audio_s, "prompt_tokens": u.get("prompt_tokens"), "audio_tokens": pd.get("audio_tokens"),
               "completion_tokens": u.get("completion_tokens"), "reasoning_tokens": cd.get("reasoning_tokens")}
        with _lock:
            LLM.mkdir(parents=True, exist_ok=True)
            with LEDGER.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
        if "choices" in j:
            text = j["choices"][0]["message"].get("content") or ""
            out = {"answer": parse(text), "raw": text, "secs": secs, "usage": u, "provider": j.get("provider")}
            if out["answer"]:
                return out
        else:
            out = {"error": json.dumps(j.get("error", j))[:400], "secs": secs}
        time.sleep(5 * (attempt + 1))
    return out


# ------------------------------------------------------------------ the blind sheet reader
# candidates/sheets.py and candidates/reader.py (a Claude session that reads picture sheets, first
# review) use these: the clip windows of the dataset tracks, their titles, and the clip score.

TITLES = {t["id"]: t["title"] for t in tracks() if t.get("title")}


def windows(tr: dict) -> list[tuple[float, float]]:
    """Three 60 s windows, each starting 20 s before a change of leader, spread over the track."""
    bounds = []
    prev = None
    for s in tr["sections"]:
        if s["kind"] != prev and s["start"] > 25 and s["start"] < tr["duration"] - 45:
            if not any(a <= s["start"] <= b for a, b in tr.get("disputed", [])):
                bounds.append(s["start"])
        prev = s["kind"]
    if len(bounds) > 3:
        bounds = [bounds[i] for i in np.linspace(0, len(bounds) - 1, 3).round().astype(int)]
    return [(round(b - 20, 1), 60.0) for b in bounds]


def kind_at(secs, t):
    k = None
    for s in secs:
        if s["start"] <= t:
            k = s.get("kind") or s.get("lead")
    return k


def score_clip(tr: dict, start: float, dur: float, ans: dict) -> dict:
    out = {}
    lc = sorted([c for c in ans.get("lead_changes", []) if isinstance(c, dict) and "t" in c],
                key=lambda c: float(c["t"]))
    pred = [{"start": start + float(c["t"]), "kind": str(c.get("lead", "")).lower()} for c in lc]
    grid = np.arange(start + 0.5, start + dur, 1.0)
    grid = [g for g in grid if not any(a <= g <= b for a, b in tr.get("disputed", []))]
    if pred and grid:
        out["who_acc"] = float(np.mean([kind_at(tr["sections"], g) == kind_at(pred, g) for g in grid]))
    tb = [s["start"] for s in tr["sections"] if start + 1 < s["start"] < start + dur - 1]
    pb = [p["start"] for p in pred if start + 1 < p["start"] < start + dur - 1]
    if tb:
        err = [min([abs(p - b) for p in pb] or [99]) for b in tb]
        out["change_err_s"] = float(np.median(err))
        out["change_hit3s"] = float(np.mean([e <= 3 for e in err]))
    out["false_changes"] = sum(1 for p in pb if all(abs(p - b) > 3 for b in tb))
    beats = np.array([b for b in tr.get("beats", []) if start <= b <= start + dur])
    if len(beats) > 8 and ans.get("tempo_bpm"):
        true_bpm = 60 / float(np.median(np.diff(beats)))
        est = float(ans["tempo_bpm"])
        out["tempo_true"] = round(true_bpm, 1)
        out["tempo_est"] = est
        out["tempo_ok"] = abs(est - true_bpm) / true_bpm <= 0.08
        out["tempo_ok_octave"] = any(abs(est * k - true_bpm) / true_bpm <= 0.08 for k in (0.5, 1, 2))
        cs = np.array([c for c in tr.get("chorus_starts", []) if start <= c <= start + dur])
        pc = [start + float(c) for c in ans.get("chorus_starts", []) if isinstance(c, (int, float))]
        if len(cs):
            ibi = float(np.median(np.diff(beats)))
            out["bar1_hit"] = float(np.mean([min([abs(p - c) for p in pc] or [99]) <= ibi / 2 for c in cs]))
    return out


# ------------------------------------------------------------------ run

def listen(args) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import clips

    todo = clips.full_manifest() if args.full else clips.manifest()
    if args.clips:
        todo = [c for c in todo if re.search(args.clips, c["id"])]
    if args.edit:
        todo = [c for c in todo if c["edit"] in args.edit]
    if args.titled:
        todo = [c for c in todo if c.get("title")]
    jobs = []
    for c in todo:
        for k in range(args.sends):
            dest = ANSWERS / args.reader / f"{c['id']}.{'t' if args.titled else ''}{k}.json"
            if not dest.exists():
                jobs.append((c, k, dest))

    def one(job):
        c, k, dest = job
        r = ask(args.reader, prompt_for(c, args.titled, args.full), clips.CLIPS / f"{c['id']}.mp3",
                f"{'titled ' if args.titled else ''}{c['id']} {k}", c["dur"])
        if r.get("answer"):
            write_json(dest, {"reader": args.reader, "clip": c["id"], "send": k, "titled": args.titled, **r})
        print(f"{args.reader} {dest.stem}: {'ok' if r.get('answer') else r.get('error') or 'no JSON'} "
              f"{r.get('secs')}s {(r.get('usage') or {}).get('cost')}", flush=True)

    print(f"{args.reader}: {len(jobs)} calls to make, {spent():.2f} USD spent so far")
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(one, jobs))
    print(f"spent so far: {spent():.2f} USD")


def spend(_args=None) -> None:
    by = {}
    for row in ledger():
        name = (row.get("reader") or row.get("model")) + (" whole" if ".full " in row.get("tag", "") else "")
        b = by.setdefault(name, {"calls": 0, "failed": 0, "cost": 0.0, "audio_s": 0.0,
                                                                  "prompt": 0, "audio": 0, "completion": 0, "reasoning": 0, "secs": 0.0})
        b["calls"] += 1
        b["failed"] += 0 if row.get("ok", True) else 1
        b["cost"] += row.get("cost") or 0
        b["audio_s"] += row.get("audio_s") or 0
        b["secs"] += row.get("secs") or 0
        for k, f in (("prompt", "prompt_tokens"), ("audio", "audio_tokens"), ("completion", "completion_tokens"), ("reasoning", "reasoning_tokens")):
            b[k] += row.get(f) or 0
    print(f"{'reader':18s}{'calls':>6s}{'fail':>5s}{'USD':>8s}{'audio min':>10s}{'in tok/min':>11s}{'out tok/min':>12s}{'reasoning':>10s}{'USD/min':>9s}{'s/call':>7s}")
    for name, b in sorted(by.items()):
        mins = b["audio_s"] / 60 or float("nan")
        print(f"{name:18s}{b['calls']:6d}{b['failed']:5d}{b['cost']:8.2f}{mins:10.1f}{b['prompt'] / mins:11.0f}"
              f"{b['completion'] / mins:12.0f}{b['reasoning'] / (b['completion'] or 1):10.0%}{b['cost'] / mins:9.4f}{b['secs'] / b['calls']:7.1f}")
    print(f"total: {spent():.2f} of {CAP_USD} USD")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode", required=True)
    li = sub.add_parser("listen")
    li.add_argument("reader", choices=sorted(READERS))
    li.add_argument("--sends", type=int, default=1)
    li.add_argument("--clips")
    li.add_argument("--edit", action="append")
    li.add_argument("--titled", action="store_true")
    li.add_argument("--full", action="store_true")
    li.add_argument("--jobs", type=int, default=4)
    li.set_defaults(fn=listen)
    sub.add_parser("spend").set_defaults(fn=spend)
    a = ap.parse_args()
    a.fn(a)
