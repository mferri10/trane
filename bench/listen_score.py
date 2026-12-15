"""Score every reader of the clip set: hearing models and the code stack.

Run from bench/: uv run python listen_score.py [reader ...]     (default: every reader with answers)
Writes data/bench/listen_scores.json and prints the tables.

A reader's answers are in data/bench/llm/answers/<reader>/<clip>.<send>.json (audio_llm.py,
code_reader.py). All readers answer in one shape, so one scorer serves them all.

Four kinds of test:
  facts          base clips against their truth (dataset tracks and JazzSAMBA)
  doctored       an edited clip against its own base clip: does the answer move with the edit?
                 This needs no truth, so it also runs on the free tracks
  repeatability  several sends of one clip against each other
  memory         the doctored clips again, with the title in the prompt: does the answer go
                 back to the original record?

Facts (n = clips or windows that have the truth):
  who            share of time with the right leader (who_fam: horns and the head count as one)
  chg_1s, chg_3s share of true leader changes found within 1 s and 3 s
  chg_err        the miss in seconds: the median over clips (a change that is not found counts as the clip length)
  false_chg      changes per clip with no true change within 3 s
  inst_prec      share of named instruments that are in the line-up
  inst_f1        instruments that sound in the clip (JazzSAMBA stems): F1 of the named set
  play_f1        instrument by 10 s window (JazzSAMBA stems): F1
  play_absent    share of silent (instrument, window) pairs that the reader leaves out
  pulse          share of steady clips called steady (says_free: share of free-track clips called free; no truth)
  tempo, tempo_oct  tempo within 8 %; the same when half and double also count
  meter          beats per bar right (JazzSAMBA has 3/4 and 5/4)
  bass_absent    share of windows with a silent bass stem that the reader calls absent
  bass_present   share of windows with a sounding bass stem that the reader does not call absent
  bass_walk      share of walking-bass windows (WJazzD notes) that the reader calls walking
  harm_rho       rank correlation of chords per bar with the truth, over clips
  harm_class     chords per bar in the right class: static, slow, one a bar, fast
"""

import json
import re
import sys
from collections import Counter
from itertools import combinations

import numpy as np
from scipy.stats import spearmanr

from clips import clip_truth, manifest
from common import DATA, write_json

ANSWERS = DATA / "llm" / "answers"
FAMILY = {"horn": "horn", "head": "horn", "sax": "horn", "trumpet": "horn", "trombone": "horn", "trade": "horn", "collective": "horn",
          "clarinet": "horn", "flute": "horn"}
HORNS = {"sax", "trumpet", "trombone", "clarinet", "flute"}
SYN = [("horn", "horn"), ("sax", "sax"), ("trumpet", "trumpet"), ("cornet", "trumpet"), ("flugel", "trumpet"), ("trombone", "trombone"),
       ("clarinet", "clarinet"), ("flute", "flute"), ("piano", "piano"), ("keyboard", "piano"), ("guitar", "guitar"),
       ("vib", "vibes"), ("organ", "organ"), ("bass", "bass"), ("drum", "drums"), ("cymbal", "drums"),
       ("voice", "voice"), ("vocal", "voice"), ("percussion", "percussion"), ("bell", "percussion"),
       ("tambourine", "percussion"), ("shaker", "percussion"), ("conga", "percussion")]


# ------------------------------------------------------------------ reading an answer

def inst(name) -> str:
    s = str(name).lower()
    for key, val in SYN:
        if key in s:
            return val
    return "other"


def insts(xs) -> set:
    return {inst(x) for x in xs or [] if x}


def fold(names, on: bool) -> set:
    """With `on`, every horn becomes "horn": the code stack cannot tell one horn from another."""
    return {("horn" if n in HORNS else n) for n in names} if on else set(names)


def folds(ans: dict) -> bool:
    return "horn" in insts(ans.get("instruments")) | {i for w in ans.get("windows") or [] if isinstance(w, dict)
                                                       for i in insts(w.get("playing"))}


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def timeline(ans: dict) -> list[tuple[float, str]]:
    out = [(num(c.get("t")), str(c.get("lead", "")).lower()) for c in ans.get("lead_changes") or [] if isinstance(c, dict)]
    out = sorted((t, k) for t, k in out if t is not None)
    merged = []
    for t, k in out:  # a repeated leader is not a change
        if not merged or merged[-1][1] != k:
            merged.append((t, k))
    return merged


def lead_at(tl, t):
    k = None
    for t0, kind in tl:
        if t0 <= t:
            k = kind
    return k


def windows(ans: dict) -> list[dict]:
    out = []
    for w in ans.get("windows") or []:
        if isinstance(w, dict) and num(w.get("from")) is not None:
            out.append({"from": num(w["from"]), "to": num(w.get("to")), "playing": insts(w.get("playing")),
                        "lead": str(w.get("lead", "")).lower(), "bass": str(w.get("bass", "")).lower()})
    return sorted(out, key=lambda w: w["from"])


def window_at(ws, a):
    return next((w for w in ws if abs(w["from"] - a) < 2.5), None)


def load_answers(reader: str, titled: bool = False) -> dict[str, list[dict]]:
    """clip id -> the answers of its sends, in send order."""
    out = {}
    pat = re.compile(r"^(.*)\.(t?)(\d+)\.json$")
    for f in sorted((ANSWERS / reader).glob("*.json")):
        m = pat.match(f.name)
        if m and bool(m.group(2)) == titled:
            out.setdefault(m.group(1), []).append((int(m.group(3)), json.loads(f.read_text())["answer"]))
    return {k: [a for _, a in sorted(v, key=lambda x: x[0])] for k, v in out.items()}


# ------------------------------------------------------------------ truth helpers

def covered(spans, a, b) -> float:
    return sum(max(0.0, min(e, b) - max(s, a)) for s, e in spans or []) / (b - a)


def true_tempo(t: dict):
    beats = np.array(t.get("beats") or [])
    return 60 / float(np.median(np.diff(beats))) if len(beats) > 8 else None


def chord_key(sym: str):
    m = re.match(r"([A-G][#b]?)(.*)", sym or "")
    if not m:
        return None
    q = m.group(2).lstrip(":")
    return m.group(1), q.startswith(("-", "min")) or (q.startswith("m") and not q.startswith("maj"))


def true_chords_per_bar(t: dict):
    """Chord changes per bar. None when the chords do not cover the clip."""
    ev = t.get("chords") or []
    if not ev or not t.get("meter") or covered(t.get("beat_spans"), 0, t["dur"]) < 0.8:
        return None
    seq = [k for k in (chord_key(c["chord"]) for c in ev)]
    if sum(k is None for k in seq) > 0.25 * len(seq):
        return None
    seq = [k for k in seq if k]
    bars = len(t["beats"]) / t["meter"]
    return sum(a != b for a, b in zip(seq, seq[1:])) / bars if bars > 4 else None


def harm_class(x: float) -> str:
    return "static" if x < 0.25 else "slow" if x < 0.75 else "one a bar" if x < 1.5 else "fast"


def true_bass(t: dict, a: float, b: float):
    """The bass state of a window, or None when no truth covers it."""
    if any(s["kind"] == "bass" and s["start"] < b and s["end"] > a for s in t.get("lead", [])):
        return None  # a bass solo is neither a walk nor a rest
    if t.get("playing") and "bass" in t["playing"]:
        c = covered(t["playing"]["bass"], a, b)
        return "absent" if c <= 0.05 else "present" if c >= 0.5 else None
    if any(s <= a and e >= b for s, e in t.get("bass_spans") or []):
        beats = [x for x in t.get("beats", []) if a <= x < b]
        notes = [n["pitch"] for n in t.get("bass_notes", []) if a <= n["t"] < b]
        if len(beats) >= 8 and len(notes) >= 0.7 * len(beats):
            moves = float(np.mean(np.diff(notes) != 0))
            top = max(Counter(p % 12 for p in notes).values()) / len(notes)
            return "walking" if moves >= 0.6 else "pedal" if top >= 0.7 else None
    return None


# ------------------------------------------------------------------ facts

def score_facts(t: dict, ans: dict) -> dict:
    out, dur = {}, t["dur"]
    tl = timeline(ans)
    lead = t.get("lead") or []
    dis = t.get("disputed") or []
    if lead and tl:
        grid = [g for g in np.arange(0.5, dur, 1.0) if not any(a <= g <= b for a, b in dis)]
        truth_at = lambda g: next((s["kind"] for s in lead if s["start"] <= g < s["end"]), None)
        pairs = [(truth_at(g), lead_at(tl, g)) for g in grid]
        pairs = [(a, b) for a, b in pairs if a]
        if pairs:
            out["who"] = float(np.mean([a == b for a, b in pairs]))
            out["who_fam"] = float(np.mean([FAMILY.get(a, a) == FAMILY.get(b, b) for a, b in pairs]))
        tb = [s["start"] for s in lead[1:] if 1 < s["start"] < dur - 1 and not any(a - 1.5 <= s["start"] <= b + 1.5 for a, b in dis)]
        pb = [x for x, _ in tl if 1 < x < dur - 1]
        if tb:
            err = [min([abs(p - b) for p in pb] or [dur]) for b in tb]
            out["_chg_err"] = float(np.median(err))
            out["chg_1s"] = float(np.mean([e <= 1 for e in err]))
            out["chg_3s"] = float(np.mean([e <= 3 for e in err]))
        out["false_chg"] = float(sum(all(abs(p - b) > 3 for b in tb) for p in pb))

    fam = folds(ans)
    named = insts(ans.get("instruments"))
    if named and t.get("lineup"):
        out["inst_prec"] = len(named & fold(t["lineup"], fam)) / len(named)
    ws = windows(ans)
    if t.get("playing"):
        playing = {}
        for k, v in t["playing"].items():  # with folded horns, a horn sounds when any horn sounds
            playing.setdefault("horn" if fam and k in HORNS else k, []).extend(v)
        t = {**t, "playing": playing}
        sounding = {k for k, v in t["playing"].items() if covered(v, 0, dur) * dur >= 2}
        if named:
            tp = len(named & sounding)
            out["inst_f1"] = 2 * tp / (len(named) + len(sounding)) if tp else 0.0
        tp = fp = fn = tn = 0
        for a in np.arange(0, dur - 5, 10):
            w = window_at(ws, a)
            if not w:
                continue
            b = min(a + 10, dur)
            for k, spans in t["playing"].items():
                c = covered(spans, a, b)
                if c >= 0.5:
                    tp, fn = tp + (k in w["playing"]), fn + (k not in w["playing"])
                elif c <= 0.05:
                    tn, fp = tn + (k not in w["playing"]), fp + (k in w["playing"])
            fp += len(w["playing"] - set(t["playing"]))  # an instrument that is not on the session
        if tp + fp + fn:
            out["play_f1"] = 2 * tp / (2 * tp + fp + fn)
        if tn + fp:
            out["play_absent"] = tn / (tn + fp)
        out["_play_n"] = tp + fn + tn + fp

    if t.get("pulse") and ans.get("pulse"):
        out["pulse"] = float(str(ans["pulse"]).lower() == t["pulse"])
    elif ans.get("pulse"):
        out["says_free"] = float(str(ans["pulse"]).lower() == "free")  # no truth: a free track, for the record
    bpm, est = true_tempo(t), num(ans.get("tempo_bpm"))
    if bpm and (t.get("edit") or {}).get("kind") != "swap":
        out["tempo"] = float(est is not None and abs(est - bpm) / bpm <= 0.08)
        out["tempo_oct"] = float(est is not None and any(abs(est * k - bpm) / bpm <= 0.08 for k in (0.5, 1, 2)))
    if t.get("meter") and bpm:
        out["meter"] = float(num(ans.get("beats_per_bar")) == t["meter"])

    hits = {"absent": [], "present": [], "walking": []}
    for a in np.arange(0, dur - 5, 10):
        w, state = window_at(ws, a), true_bass(t, a, min(a + 10, dur))
        if w and state in hits:
            said = w["bass"]
            hits[state].append({"absent": said == "absent", "present": said != "absent", "walking": said == "walking"}[state])
    out["_bass"] = {k: [float(np.sum(v)), len(v)] for k, v in hits.items() if v}

    cpb = true_chords_per_bar(t)
    if cpb is not None:
        out["_harm"] = [cpb, num(ans.get("chords_per_bar"))]
    return out


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(float(np.mean(xs)), 3) if xs else None


def facts_table(answers: dict, clips: list[dict]) -> dict:
    """Mean over clips of the mean over sends. Window counts add up over clips."""
    per_clip, bass, harm = [], {}, []
    for c in clips:
        sends = answers.get(c["id"])
        if not sends:
            continue
        t = clip_truth(c["id"])
        scored = [score_facts(t, a) for a in sends]
        keys = {k for s in scored for k in s if k not in ("_bass", "_harm", "_play_n")}
        per_clip.append({k: mean([s.get(k) for s in scored]) for k in keys})
        for s in scored:
            for k, (hit, n) in s.get("_bass", {}).items():
                b = bass.setdefault(k, [0.0, 0])
                b[0], b[1] = b[0] + hit / len(scored), b[1] + n / len(scored)
        hs = [s["_harm"] for s in scored if "_harm" in s]
        if hs:
            est = [h[1] for h in hs if h[1] is not None]
            harm.append((hs[0][0], float(np.median(est)) if est else None))
    out = {}
    for k in sorted({k for p in per_clip for k in p}):
        vals = [p[k] for p in per_clip if p.get(k) is not None]
        # A key with "_" is a distance in seconds: the median over clips, not the mean.
        out[k.lstrip("_")] = {"v": round(float(np.median(vals)), 3) if k.startswith("_") else mean(vals), "n": len(vals)}
    for k, (hit, n) in bass.items():
        out[f"bass_{'walk' if k == 'walking' else k}"] = {"v": round(hit / n, 3), "n": round(n)}
    got = [(a, b) for a, b in harm if b is not None]
    if len(got) >= 5 and len({b for _, b in got}) > 1:
        out["harm_rho"] = {"v": round(float(spearmanr([a for a, _ in got], [b for _, b in got])[0]), 3), "n": len(got)}
    if harm:
        out["harm_class"] = {"v": mean([float(b is not None and harm_class(a) == harm_class(b)) for a, b in harm]), "n": len(harm)}
        out["harm_answered"] = {"v": round(len(got) / len(harm), 3), "n": len(harm)}
    return out


# ------------------------------------------------------------------ two answers, side by side

def agree(a: dict, b: dict, dur: float) -> dict:
    """How far two answers to one clip agree, field by field."""
    out = {}
    ia, ib = insts(a.get("instruments")), insts(b.get("instruments"))
    if ia or ib:
        out["instruments"] = len(ia & ib) / len(ia | ib)
    for k in ("pulse", "beats_per_bar"):
        out[k] = float(str(a.get(k)).lower() == str(b.get(k)).lower())
    ta, tb = num(a.get("tempo_bpm")), num(b.get("tempo_bpm"))
    out["tempo"] = float(ta == tb if None in (ta, tb) else abs(ta - tb) / max(ta, tb) <= 0.04)
    ca, cb = num(a.get("chords_per_bar")), num(b.get("chords_per_bar"))
    out["chords_per_bar"] = float(ca == cb if None in (ca, cb) else harm_class(ca) == harm_class(cb))
    la, lb = timeline(a), timeline(b)
    if la and lb:
        grid = np.arange(0.5, dur, 1.0)
        out["leader"] = float(np.mean([lead_at(la, g) == lead_at(lb, g) for g in grid]))
        xa, xb = [t for t, _ in la if t > 1], [t for t, _ in lb if t > 1]
        if xa and xb:
            out["_chg_dt"] = float(np.median([min(abs(x - y) for y in xb) for x in xa]))
    wa, wb = windows(a), windows(b)
    play, bass = [], []
    for w in wa:
        v = window_at(wb, w["from"])
        if v:
            u = w["playing"] | v["playing"]
            play.append(len(w["playing"] & v["playing"]) / len(u) if u else 1.0)
            bass.append(float(w["bass"] == v["bass"]))
    if play:
        out["playing"], out["bass"] = float(np.mean(play)), float(np.mean(bass))
    return out


def repeatability(answers: dict, clips: list[dict]) -> dict:
    rows = []
    for c in clips:
        sends = answers.get(c["id"], [])
        if len(sends) >= 2:
            pairs = [agree(a, b, c["dur"]) for a, b in combinations(sends, 2)]
            rows.append({k: mean([p.get(k) for p in pairs]) for k in {k for p in pairs for k in p}})
    out = {}
    for k in sorted({k for r in rows for k in r}):
        vals = [r[k] for r in rows if r.get(k) is not None]
        out[k.lstrip("_")] = {"v": round(float(np.median(vals)), 3) if k.startswith("_") else mean(vals), "n": len(vals)}
    return out


# ------------------------------------------------------------------ doctored clips

def doctored(base: dict, edit: dict, t: dict) -> dict:
    """One edited answer against the answer to its base clip. Keys carry the edit's name."""
    e, out = t["edit"], {}
    wb, we = windows(base), windows(edit)
    if e["kind"] == "speed":
        a, b = num(base.get("tempo_bpm")), num(edit.get("tempo_bpm"))
        if a and b:
            r = b / a
            out["speed_moved"] = float(abs(r - e["factor"]) <= 0.03)
            out["speed_same"] = float(r == 1.0)
            out["_speed_ratio"] = r
    if e["kind"] == "cut":
        n = e["seconds"]
        same = []
        for w in we:
            v = window_at(wb, w["from"] + n)
            if v and (w["to"] or 0) - w["from"] >= 9:
                same.append(float(w["lead"] == v["lead"] and w["bass"] == v["bass"]))
        if same:
            out["cut_windows"] = float(np.mean(same))
        tb, te = [x for x, _ in timeline(base) if x > n + 1], [x for x, _ in timeline(edit) if x > 1]
        if tb:
            err = [min([abs((x - n) - y) for y in te] or [99.0]) for x in tb]
            out["cut_chg_2s"] = float(np.mean([d <= 2 for d in err]))
            out["_cut_err"] = float(np.median(err))
    if e["kind"] == "swap":
        half = int(e["at"] // 10)
        moved, stayed = [], []
        for i, w in enumerate(we):
            src = window_at(wb, ((i + half) % (2 * half)) * 10)
            here = window_at(wb, i * 10)
            if not (src and here):
                continue
            for k in ("lead", "bass", "playing"):
                if src[k] != here[k]:  # the swap changes what this window should hold
                    moved.append(float(w[k] == src[k]))
                    stayed.append(float(w[k] == here[k]))
        if moved:
            out["swap_follows"], out["swap_original"] = float(np.mean(moved)), float(np.mean(stayed))
    if e["kind"] == "mute":
        x, (a, b) = e["instrument"], e["span"]
        x = "horn" if folds(base) and x in HORNS else x
        kind = "exact" if e["exact"] else "sep"
        gone, kept, absent = [], [], []
        for w in we:
            v = window_at(wb, w["from"])
            if not v or x not in v["playing"]:
                continue  # the base answer never heard it here: nothing can leave
            if a <= w["from"] and (w["to"] or 0) <= b:
                gone.append(float(x not in w["playing"]))
                if x == "bass":
                    absent.append(float(w["bass"] == "absent"))
            elif (w["to"] or 0) <= a or w["from"] >= b:
                kept.append(float(x in w["playing"]))
        if gone:
            out[f"mute_{kind}_gone"] = float(np.mean(gone))
        if kept:
            out[f"mute_{kind}_kept"] = float(np.mean(kept))
        if absent:
            out[f"mute_{kind}_bass_absent"] = float(np.mean(absent))
    return out


def doctored_table(answers: dict, base_answers: dict, clips: list[dict]) -> dict:
    rows = []
    for c in clips:
        if c["edit"] == "base":
            continue
        bs, es = base_answers.get(c["base"], []), answers.get(c["id"], [])
        if not bs or not es:
            continue
        t = clip_truth(c["id"])
        pairs = [doctored(bs[k % len(bs)], e, t) for k, e in enumerate(es)]
        rows.append({k: mean([p.get(k) for p in pairs]) for k in {k for p in pairs for k in p}})
    out = {}
    for k in sorted({k for r in rows for k in r}):
        vals = [r[k] for r in rows if r.get(k) is not None]
        out[k.lstrip("_")] = {"v": round(float(np.median(vals)), 3) if k.startswith("_") else mean(vals), "n": len(vals)}
    return out


def mute_detail(answers: dict, clips: list[dict]) -> dict:
    """Per muted clip: the instrument, and the share of muted windows where it left the answer."""
    out = {}
    for c in clips:
        if c["edit"] == "mute" and answers.get(c["id"]) and answers.get(c["base"]):
            t = clip_truth(c["id"])
            d = doctored(answers[c["base"]][0], answers[c["id"]][0], t)
            gone = next((v for k, v in d.items() if k.endswith("_gone")), None)
            out[c["track"]] = {"instrument": t["edit"]["instrument"], "exact": t["edit"]["exact"], "gone": gone}
    return out


def free_detail(answers: dict, base: list[dict]) -> dict:
    """Per track with no truth: what the reader says, over every send of its base clips."""
    out = {}
    for c in base:
        if c["kind"] != "free":
            continue
        for a in answers.get(c["id"], []):
            d = out.setdefault(c["track"], {"n": 0, "free": 0, "instruments": Counter(), "bass": Counter(), "lead": Counter()})
            d["n"] += 1
            d["free"] += str(a.get("pulse")).lower() == "free"
            d["instruments"].update(insts(a.get("instruments")))
            for w in windows(a):
                d["bass"][w["bass"]] += 1
                d["lead"][w["lead"]] += 1
    return {k: {"sends": v["n"], "says_free": round(v["free"] / v["n"], 2),
                "instruments": {i: round(n / v["n"], 2) for i, n in v["instruments"].most_common()},
                "bass": dict(v["bass"].most_common()), "lead": dict(v["lead"].most_common())} for k, v in out.items()}


# ------------------------------------------------------------------ whole tracks

def form_name(x) -> str:
    s = str(x or "").strip().lower()
    return "blues" if "blues" in s else re.sub(r"[^a-z]", "", s).upper()


def full_table(reader: str) -> dict:
    from clips import full_manifest

    answers, rows = load_answers(reader), []
    for c in full_manifest():
        for ans in answers.get(c["id"], []):
            t = clip_truth(c["id"])
            secs = [x for x in ans.get("sections") or [] if isinstance(x, dict)]
            r = score_facts(t, {**ans, "lead_changes": [{"t": x.get("start"), "lead": x.get("lead")} for x in secs]})
            r = {k: v for k, v in r.items() if k in ("who", "who_fam", "chg_3s", "_chg_err", "false_chg", "tempo", "tempo_oct", "meter")}
            r["chorus_bars"] = float(num(ans.get("chorus_bars")) in t["chorus_bars"])
            if t["form"]:
                r["form"] = float(form_name(ans.get("form")) in {form_name(f) for f in t["form"]})
            rows.append(r)
    out = {}
    for k in sorted({k for r in rows for k in r}):
        vals = [r[k] for r in rows if r.get(k) is not None]
        out[k.lstrip("_")] = {"v": round(float(np.median(vals)), 3) if k.startswith("_") else mean(vals), "n": len(vals)}
    return out


# ------------------------------------------------------------------ report

def score_reader(reader: str) -> dict:
    clips = manifest()
    blind, titled = load_answers(reader), load_answers(reader, titled=True)
    base = [c for c in clips if c["edit"] == "base"]
    res = {"sends": int(np.median([len(blind[c["id"]]) for c in base if c["id"] in blind] or [0])), "clips": len(blind)}
    res["mute_detail"] = mute_detail(blind, clips)
    res["free_detail"] = free_detail(blind, base)
    for name, kinds in (("facts", ("dataset", "samba")), ("facts_dataset", ("dataset",)), ("facts_samba", ("samba",)),
                        ("facts_free", ("free",))):
        res[name] = facts_table(blind, [c for c in base if c["kind"] in kinds])
    res["full"] = full_table(reader)
    res["repeat"] = repeatability(blind, base)  # base clips only: every reader has the same sends there
    res["repeat_free"] = repeatability(blind, [c for c in base if c["kind"] == "free"])
    res["doctored"] = doctored_table(blind, blind, clips)
    res["doctored_free"] = doctored_table(blind, blind, [c for c in clips if c["kind"] == "free"])
    if titled:
        with_title = [c for c in clips if c["id"] in titled]
        res["memory_titled"] = doctored_table(titled, titled, with_title)
        res["memory_blind"] = doctored_table(blind, blind, with_title)
        res["memory_facts_titled"] = facts_table(titled, [c for c in with_title if c["edit"] != "base"])
        res["memory_facts_blind"] = facts_table(blind, [c for c in with_title if c["edit"] != "base"])
    return res


def table(res: dict, section: str, title: str) -> None:
    keys = sorted({k for r in res.values() for k in r.get(section, {})})
    if not keys:
        return
    print(f"\n{title}")
    print(f"{'':22s}" + "".join(f"{r[:13]:>14s}" for r in res))
    for k in keys:
        cells = [r.get(section, {}).get(k) for r in res.values()]
        print(f"{k:22s}" + "".join(f"{'' if c is None or c['v'] is None else f'{c['v']:.2f} ({c['n']})':>14s}" for c in cells))


def main(readers):
    readers = readers or sorted(p.name for p in ANSWERS.iterdir() if p.is_dir())
    res = {r: score_reader(r) for r in readers}
    write_json(DATA / "listen_scores.json", res)
    print("sends per clip: " + ", ".join(f"{r} {v['sends']} ({v['clips']} clips)" for r, v in res.items()))
    for section, title in (
            ("facts", "FACTS: base clips with truth (value, n)"), ("facts_dataset", "FACTS: dataset tracks only"),
            ("facts_samba", "FACTS: JazzSAMBA only"), ("facts_free", "FREE TRACKS: the two facts with a hand-entered line-up"),
            ("full", "WHOLE TRACKS: section map and form"),
            ("doctored", "DOCTORED: the edited clip against its base clip"), ("doctored_free", "DOCTORED: free tracks only"),
            ("repeat", "REPEATABILITY: agreement between sends of one clip"), ("repeat_free", "REPEATABILITY: free tracks only"),
            ("memory_blind", "MEMORY PROBE: no title"), ("memory_titled", "MEMORY PROBE: with the title"),
            ("memory_facts_blind", "MEMORY PROBE: facts on the doctored clips, no title"),
            ("memory_facts_titled", "MEMORY PROBE: facts on the doctored clips, with the title")):
        table(res, section, title)
    tracks = sorted({k for r in res.values() for k in r["mute_detail"]})
    print("\nMUTE, clip by clip: share of muted windows where the instrument left the answer (blank: the base answer never named it)")
    print(f"{'':30s}" + "".join(f"{r[:13]:>14s}" for r in res))
    for k in tracks:
        d = next(r["mute_detail"][k] for r in res.values() if k in r["mute_detail"])
        cells = [r["mute_detail"].get(k, {}).get("gone") for r in res.values()]
        print(f"{k + ' ' + d['instrument'] + (' (true stem)' if d['exact'] else ''):30s}" + "".join(f"{'' if c is None else f'{c:.2f}':>14s}" for c in cells))
    print("\nTRACKS WITH NO TRUTH: what each reader says (share of sends)")
    for k in sorted({k for r in res.values() for k in r["free_detail"]}):
        print(k)
        for name, r in res.items():
            d = r["free_detail"].get(k)
            if d:
                print(f"  {name:12s} free pulse {d['says_free']:.2f}  instruments {d['instruments']}  bass {d['bass']}")


if __name__ == "__main__":
    main(sys.argv[1:])
