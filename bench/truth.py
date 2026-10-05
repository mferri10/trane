"""Build bench/truth/<track>.json from WJazzD, JSD and JAAH, aligned to our audio files.

Run: uv run python truth.py [track-id ...]

Each dataset was annotated on its own copy of the recording. Our files differ in offset,
and sometimes in speed (So What runs about 3.5 % slower). Each source gets a linear time
map t_ours = a * t_src + b:

- WJazzD: the transcribed solo notes are matched against a pitch-salience map of our
  audio. Pitch and timing together make the match unambiguous.
- JAAH: its published chroma features are aligned to our chroma with DTW.
- JSD: shares WJazzD's audio. Its offset comes from the first beat of each WJazzD solo.

Truth fields (seconds on our timeline):
  beats, downbeats      exhaustive inside beat_spans only
  chorus_starts         bar 1 of each chorus
  sections              JSD segments with the soloist and the band
  bars                  bar start, chord root pitch class (from JAAH or WJazzD)
  bass                  per-beat bass pitch (WJazzD solo spans)
  solo_notes            the WJazzD transcription
"""

import re
import sqlite3
import sys

import librosa
import numpy as np

from common import DATASETS, SR, TRUTH, load_audio, read_json, root_pc, track, tracks, write_json

WJ = DATASETS / "wjazzd.db"
JSD = DATASETS / "jsd" / "data"
JAAH = DATASETS / "jaah"

HOP = 256
FMIN_MIDI = 34
BINS_PER_SEMI = 3
N_SEMI = 62


# ---------------------------------------------------------------- WJazzD

def wj_solo(melid: int) -> dict:
    db = sqlite3.connect(WJ)
    info = db.execute(
        "select performer, title, instrument, chorus_count, key from solo_info where melid=?", (melid,)
    ).fetchone()
    notes = db.execute(
        "select onset, pitch, duration from melody where melid=? order by onset", (melid,)
    ).fetchall()
    beats = db.execute(
        "select onset, bar, beat, chord, bass_pitch, chorus_id, form from beats where melid=? order by onset",
        (melid,),
    ).fetchall()
    return {
        "melid": melid,
        "performer": info[0],
        "instrument": info[2],
        "choruses": info[3],
        "notes": np.array(notes, dtype=float),
        "beats": beats,
    }


def salience(y: np.ndarray) -> np.ndarray:
    """Log CQT, whitened per frame: high where a pitch stands out of the mix."""
    C = np.abs(
        librosa.cqt(
            y, sr=SR, hop_length=HOP, fmin=librosa.midi_to_hz(FMIN_MIDI),
            n_bins=N_SEMI * BINS_PER_SEMI, bins_per_octave=12 * BINS_PER_SEMI,
        )
    )
    L = np.log1p(100 * C)
    L -= np.median(L, axis=0, keepdims=True)
    L /= L.std(axis=0, keepdims=True) + 1e-6
    return L


def align_notes(S: np.ndarray, notes: np.ndarray, guess: float | None, a_range) -> tuple[float, float, float]:
    """Grid-search t_ours = a*onset + b. Returns (a, b, score)."""
    fps = SR / HOP
    n_frames = S.shape[1]
    onsets, pitches = notes[:, 0], notes[:, 1]
    keep = (pitches >= FMIN_MIDI) & (pitches < FMIN_MIDI + N_SEMI)
    onsets, pitches = onsets[keep], pitches[keep]
    # Max over +-1 bin absorbs tuning drift.
    Smax = np.maximum(S, np.maximum(np.roll(S, 1, 0), np.roll(S, -1, 0)))
    # Average over the first 60 ms of each note.
    k = int(0.06 * fps)
    Ssm = np.apply_along_axis(lambda r: np.convolve(r, np.ones(k) / k, mode="full")[k - 1 :], 1, Smax)
    lo, hi = (guess - 90, guess + 90) if guess is not None else (-onsets.min(), n_frames / fps)
    bs = np.arange(lo, hi, 0.5 / fps)
    best = (1.0, 0.0, -np.inf)
    for a in a_range:
        shift = -12 * np.log2(a)  # a slower copy also sounds lower
        rows = np.round((pitches + shift - FMIN_MIDI) * BINS_PER_SEMI).astype(int)
        rows = np.clip(rows, 0, S.shape[0] - 1)
        for chunk in np.array_split(bs, max(1, len(bs) // 2000)):
            f = np.round((a * onsets[None, :] + chunk[:, None]) * fps).astype(int)
            valid = (f >= 0) & (f < n_frames)
            vals = np.where(valid, Ssm[rows[None, :], np.clip(f, 0, n_frames - 1)], -1.0)
            score = vals.mean(axis=1)
            i = score.argmax()
            if score[i] > best[2]:
                best = (float(a), float(chunk[i]), float(score[i]))
    return best


def wjazzd_part(t: dict, S: np.ndarray, jsd_rel: dict) -> tuple[dict, list[dict]]:
    """Align every WJazzD solo of a track. One shared speed, one offset per solo."""
    solos = [wj_solo(m) for m in t["wjazzd"]]
    # Speed: fit on the longest solo over a wide range, then hold it for the others.
    main = max(solos, key=lambda s: len(s["notes"]))
    g = jsd_rel.get(main["melid"])
    a_coarse = np.arange(0.95, 1.051, 0.005)
    a, _, _ = align_notes(S, main["notes"], g, a_coarse)
    a_fine = np.arange(a - 0.004, a + 0.0041, 0.0005)
    a, _, _ = align_notes(S, main["notes"], g, a_fine)
    out = []
    for s in solos:
        g = jsd_rel.get(s["melid"])
        _, b, score = align_notes(S, s["notes"], g, [a])
        out.append({"solo": s, "a": a, "b": b, "score": score})
        print(f"  wjazzd {s['melid']} {s['performer']}: a={a:.4f} b={b:.3f} score={score:.2f}")
    return {"a": a}, out


# ---------------------------------------------------------------- JAAH

def jaah_part(t: dict, y: np.ndarray) -> tuple[dict, dict]:
    d = read_json(JAAH / "annotations" / f"{t['jaah']}.json")
    import gzip

    rows = [list(map(float, l.split(","))) for l in gzip.open(JAAH / "features" / f"{t['jaah']}.csv.gz", "rt")]
    F = np.array(rows)
    times_src, X = F[:, 0], F[:, 1:].T
    hop_src = float(np.median(np.diff(times_src)))
    hop = int(round(hop_src * SR))
    Y = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=hop)
    Xn = librosa.util.normalize(X, axis=0)
    # JAAH chroma may start on a different pitch class. Pick the rotation that fits.
    rot = max(range(12), key=lambda r: float(np.dot(np.roll(Xn.mean(1), r), Y.mean(1))))
    Xr = np.roll(Xn, rot, axis=0) + 1e-3
    Y = Y + 1e-3
    _, wp = librosa.sequence.dtw(X=Xr, Y=Y, metric="cosine", subseq=False)
    wp = wp[::-1]
    ts, to = times_src[wp[:, 0]], wp[:, 1] * hop / SR
    a, b = np.polyfit(ts, to, 1)
    for _ in range(3):  # trim DTW outliers and refit
        r = to - (a * ts + b)
        m = np.abs(r) < max(0.15, 2.5 * np.std(r))
        a, b = np.polyfit(ts[m], to[m], 1)
    resid = float(np.median(np.abs(to - (a * ts + b))))
    print(f"  jaah {t['jaah']}: a={a:.4f} b={b:.3f} rot={rot} median|resid|={resid:.3f}s")
    return {"a": float(a), "b": float(b), "dtw_resid": resid, "rot": rot}, d


def _period(syms: list[str]) -> int:
    """Shortest bar period after which the chord chart repeats (90 % of bars must match)."""
    n = len(syms)
    for p in range(4, n // 2 + 1):
        if n % p:
            continue
        same = sum(syms[i] == syms[i + p] for i in range(n - p))
        if same >= 0.9 * (n - p):
            return p
    return n


def _syms(p: dict) -> list[str]:
    return [s.strip() for s in "".join(p["chords"]).split("|") if s.strip()]


def jaah_truth(d: dict, a: float, b: float) -> dict:
    beats, downbeats, chorus_starts, bars, spans, parts = [], [], [], [], [], []
    # The tune's form: the most common chart period over parts with a full chart.
    periods = [_period(_syms(p)) for p in d["parts"] if _syms(p) and not any(s.startswith("N") for s in _syms(p))]
    tune_form = max(set(periods), key=periods.count) if periods else None
    for p in d["parts"]:
        pb = [a * x + b for x in p["beats"]]
        if not pb:
            continue
        metre = p.get("metre") or d.get("metre") or "4/4"
        bpb = int(metre.split("/")[0])
        bar_syms = _syms(p)
        m = re.search(r"\*(\d+)", p["name"])
        reps = int(m.group(1)) if m else 1
        beats += pb
        db = pb[::bpb]
        downbeats += db
        spans.append([pb[0], pb[-1]])
        n_bars = len(db)
        if m:
            # "*N" names the chorus count. Trust it only when it gives the tune's form length.
            form = n_bars // reps if n_bars % reps == 0 and n_bars // reps == tune_form else n_bars
        elif bar_syms and not all(s.startswith("N") for s in bar_syms):
            form = _period(bar_syms)
        else:
            form = n_bars  # no chart (a drum intro): only the part start is known
        if form < n_bars and n_bars % form == 0:
            chorus_starts += [db[i] for i in range(0, n_bars, form)]
        elif "extra" not in p["name"].lower():
            chorus_starts.append(db[0])
        for i, t0 in enumerate(db):
            sym = bar_syms[i % len(bar_syms)].split()[0] if bar_syms else "N"
            bars.append({"t": round(t0, 3), "root": root_pc(sym), "chord": sym})
        parts.append({"start": round(pb[0], 3), "name": p["name"]})
    return {
        "beats": beats, "downbeats": downbeats, "chorus_starts": chorus_starts,
        "bars": bars, "beat_spans": _merge(spans), "parts": parts,
    }


# ---------------------------------------------------------------- JSD

INSTR = {"ts": "sax", "as": "sax", "ss": "sax", "bs": "sax", "tp": "trumpet", "cor": "trumpet",
         "tb": "trombone", "p": "piano", "b": "bass", "dr": "drums", "vib": "vibes", "g": "guitar"}


def jsd_rel() -> dict:
    import csv

    rel = {}
    with open(JSD / "track_relationships.csv") as fh:
        for row in csv.DictReader(fh):
            if row["query_start"] not in ("-1", ""):
                rel[int(row["melid"])] = float(row["query_start"])
    return rel


def jsd_sections(name: str) -> list[dict]:
    out = []
    for line in (JSD / "annotations_csv" / f"{name}.csv").read_text().splitlines()[1:]:
        s, e, label, inst = line.split(";")
        codes = [c for c in inst.split(",") if c]
        solo = [c[2:] for c in codes if c.startswith("s_")]
        band = sorted({INSTR.get(c.split("_")[-1], c) for c in codes})
        kind = label.split("_")[0]
        if kind == "solo" and solo:
            kind = INSTR.get(solo[0], solo[0])
        elif kind == "theme":
            kind = "head"
        elif kind in ("intro", "outro"):
            # Who leads an intro or outro: bass with drums is a bass intro, drums alone a drum intro.
            lead = {INSTR.get(c, c) for c in codes}
            kind = "drums" if lead == {"drums"} else "bass" if lead <= {"bass", "drums"} and "bass" in lead else "head"
        out.append({"start": float(s), "end": float(e), "label": label, "kind": kind,
                    "soloist": solo[0] if solo else None, "band": band})
    return out


# ---------------------------------------------------------------- helpers

def _merge(spans):
    spans = sorted(spans)
    out = []
    for s, e in spans:
        if out and s <= out[-1][1] + 1.0:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [[round(s, 3), round(e, 3)] for s, e in out]


def _r(xs):
    return sorted(round(float(x), 3) for x in xs)


def jaah_kind(name: str) -> str | None:
    n = name.lower()
    if n.startswith("extra"):
        return None  # continues the previous part
    for word, kind in (("head", "head"), ("theme", "head"), ("trade", "trade"), ("tenor", "sax"), ("alto", "sax"),
                       ("sax", "sax"), ("trumpet", "trumpet"), ("piano", "piano"), ("bass", "bass"), ("drum", "drums")):
        if word in n:
            return kind
    return "other"


def jaah_sections(parts: list[dict], duration: float) -> list[dict]:
    out = []
    for p in parts:
        k = jaah_kind(p["name"])
        if k is None or (out and out[-1]["kind"] == k):
            continue
        out.append({"start": p["start"], "kind": k, "label": p["name"], "source": "jaah"})
    for i, s in enumerate(out):
        s["end"] = out[i + 1]["start"] if i + 1 < len(out) else duration
    return out


def impose_solos(base: list[dict], solos: list[dict], duration: float) -> list[dict]:
    """Cut the base sections at each WJazzD solo span. Inside a span the WJazzD soloist wins."""
    cuts = sorted(solos, key=lambda s: s["start"])
    out = []
    for s in base:
        pieces = [(s["start"], s["end"])]
        for so in cuts:
            nxt = []
            for a, b in pieces:
                if so["end"] <= a or so["start"] >= b:
                    nxt.append((a, b))
                    continue
                if a < so["start"]:
                    nxt.append((a, so["start"]))
                if so["end"] < b:
                    nxt.append((so["end"], b))
            pieces = nxt
        for a, b in pieces:
            if b - a > 1.0:
                out.append({**s, "start": round(a, 3), "end": round(b, 3)})
    for so in cuts:
        out.append({"start": so["start"], "end": so["end"], "kind": INSTR.get(so["instrument"], so["instrument"]),
                    "soloist": so["instrument"], "performer": so["performer"], "label": f"wjazzd {so['melid']}",
                    "source": "wjazzd"})
    out.sort(key=lambda s: s["start"])
    merged = []
    for s in out:  # join neighbours with the same kind
        if merged and merged[-1]["kind"] == s["kind"] and s["start"] - merged[-1]["end"] < 2.0:
            merged[-1]["end"] = max(merged[-1]["end"], s["end"])
        else:
            merged.append(dict(s))
    return merged


# ---------------------------------------------------------------- taps

TAP_KIND = {"theme": "head", "sax solo": "sax", "bass solo": "bass", "drums solo": "drums", "collective": "collective",
            "other": "other", "alto (Henry)": "sax", "tenor (Rollins)": "sax", "piano (Monk)": "piano",
            "bass (Pettiford)": "bass", "drums (Roach)": "drums"}


def build_taps(t: dict) -> None:
    """Truth from Marco's taps: sections for every tapped track, chorus starts for Brilliant Corners."""
    tid = t["id"]
    src = TRUTH / "taps" / f"{tid}.json"
    if not src.exists():
        print(f"{tid}: no taps yet")
        return
    taps = sorted(read_json(src)["taps"], key=lambda x: x["t"])
    duration = len(load_audio(t)) / SR
    field = "what" if tid == "ghosts" else "who"
    secs = []
    for x in taps:
        k = TAP_KIND.get(x.get(field) or "", None)
        if k is None or (secs and secs[-1]["kind"] == k):
            continue
        secs.append({"start": round(x["t"], 3), "kind": k, "label": x.get(field), "source": "taps"})
    if secs and secs[0]["start"] > 3.0:
        secs.insert(0, {"start": 0.0, "kind": None, "label": "before the first tap", "source": "taps"})
    for i, s in enumerate(secs):
        s["end"] = secs[i + 1]["start"] if i + 1 < len(secs) else round(duration, 3)
    truth = {"id": tid, "style": t["style"], "duration": round(duration, 3), "sources": ["taps"],
             "maps": {"taps": {"lag_s": read_json(src).get("lag")}}, "sections": secs,
             "beats": [], "downbeats": [], "beat_spans": [], "bars": [], "bass": [], "solo_notes": [], "solos": [],
             "disputed": [], "chorus_starts": []}
    if tid == "brilliant-corners":
        sure = [x for x in taps if not x.get("unsure")]
        truth["chorus_starts"] = [round(x["t"], 3) for x in sure]
        truth["chorus_tempo"] = [{"t": round(x["t"], 3), "tempo": x.get("tempo")} for x in sure]
        # One beat, for the bar-1 tolerance: chorus length over its bars, slow choruses only.
        d = [b["t"] - a["t"] for a, b in zip(sure, sure[1:]) if a.get("tempo") == "slow"]
        if d and t.get("form_bars"):
            truth["ibi"] = round(float(np.median(d)) / (t["form_bars"] * 4), 3)
    write_json(TRUTH / f"{tid}.json", truth)
    print(f"{tid}: {len(secs)} sections, {len(truth['chorus_starts'])} chorus starts from taps")


def apply_ab(truth: dict, t: dict) -> None:
    """Marco's St. Thomas A/B: his pick sets the bar phase inside each WJazzD solo."""
    src = TRUTH / "taps" / "st-thomas-ab.json"
    if t["id"] != "st-thomas" or not src.exists():
        return
    choice = read_json(src).get("choice", {})
    melid = {"st-thomas-1": 385, "st-thomas-2": 386}
    jm = truth["maps"]["jaah"]
    jaah_down = jaah_truth(read_json(JAAH / "annotations" / f"{t['jaah']}.json"), jm["a"], jm["b"])["downbeats"]
    truth["maps"]["ab"] = choice
    for key, c in choice.items():
        so = next((s for s in truth["solos"] if s["melid"] == melid.get(key)), None)
        if so is None:
            continue
        inside = lambda x: so["start"] - 0.1 <= x <= so["end"] + 0.1
        if c.get("source") == "jaah":
            truth["downbeats"] = sorted([x for x in truth["downbeats"] if not inside(x)] +
                                        [round(x, 3) for x in jaah_down if inside(x)])
        elif c.get("source") != "wjazzd":
            truth["downbeat_uncertain"] = truth.get("downbeat_uncertain", []) + [[so["start"], so["end"]]]


# ---------------------------------------------------------------- build

def build(tid: str) -> None:
    t = track(tid)
    print(tid)
    y = load_audio(t)
    duration = len(y) / SR
    truth = {"id": tid, "style": t["style"], "duration": round(duration, 3), "sources": [], "maps": {}}
    beats, downbeats, chorus_starts, bars, spans = [], [], [], [], []
    bass, notes, solos = [], [], []

    if "wjazzd" in t:
        S = salience(y)
        rel = jsd_rel()
        _, aligned = wjazzd_part(t, S, rel)
        truth["sources"].append("wjazzd")
        a_wj = aligned[0]["a"]
        truth["maps"]["wjazzd"] = [
            {"melid": x["solo"]["melid"], "a": round(x["a"], 5), "b": round(x["b"], 3), "score": round(x["score"], 2)}
            for x in aligned
        ]
        for x in aligned:
            s, a, b = x["solo"], x["a"], x["b"]
            sb = [(a * r[0] + b, *r[1:]) for r in s["beats"]]
            body = [r for r in sb if r[1] >= 1]  # bar <= 0 is the pickup before the solo
            if not body:
                continue
            spans.append([body[0][0], body[-1][0]])
            solos.append({"melid": s["melid"], "performer": s["performer"], "instrument": s["instrument"],
                          "start": round(body[0][0], 3), "end": round(body[-1][0], 3)})
            chord = None
            prev_chorus = None
            for t0, bar, beat, ch, bp, cid, form in body:
                beats.append(t0)
                if ch:
                    chord = ch
                if beat == 1:
                    downbeats.append(t0)
                    bars.append({"t": round(t0, 3), "root": root_pc(chord), "chord": chord})
                    if cid != prev_chorus:
                        chorus_starts.append(t0)
                        prev_chorus = cid
                if bp is not None:
                    bass.append({"t": round(t0, 3), "pitch": int(bp)})
            for on, p, du in s["notes"]:
                notes.append({"t": round(a * on + b, 3), "pitch": int(p), "dur": round(a * du, 3)})

    if "jaah" in t:
        m, d = jaah_part(t, y)
        truth["sources"].append("jaah")
        truth["maps"]["jaah"] = m
        j = jaah_truth(d, m["a"], m["b"])
        # JAAH covers the whole track. It replaces WJazzD's beats, keeps WJazzD's bass and notes.
        # JAAH beat marks carry a lag on some tracks (190 ms on St. Thomas, measured against the
        # onset envelope). WJazzD beats are the reference: shift JAAH onto them.
        if beats:
            wj = np.array(sorted(beats))
            jb = np.array(sorted(j["beats"]))
            idx = np.abs(wj[:, None] - jb[None, :]).argmin(axis=1)
            signed = wj - jb[idx]
            # Beats are periodic: try whole-beat slips and keep the shift with the smallest spread.
            ibi = float(np.median(np.diff(jb)))
            cal = float(np.median(signed))
            for k in (-1, 1):
                alt = signed + k * ibi
                if abs(np.median(alt)) < abs(cal) and np.std(alt) <= np.std(signed) * 1.05:
                    cal = float(np.median(alt))
            m["calibration_s"] = round(cal, 3)
            m["b"] += cal
            print(f"  jaah calibrated by {cal*1000:+.0f} ms onto wjazzd beats")
            j = jaah_truth(d, m["a"], m["b"])
            jb = np.array(sorted(j["beats"]))
            near = np.abs(wj[:, None] - jb[None, :]).min(axis=1)
            truth["maps"]["cross_check_ms"] = {
                "median": round(float(np.median(near)) * 1000, 1),
                "p90": round(float(np.percentile(near, 90)) * 1000, 1),
            }
            print(f"  wjazzd vs jaah beats: median {np.median(near)*1000:.0f} ms, p90 {np.percentile(near,90)*1000:.0f} ms")
        if beats:
            # Bar phase: WJazzD wins inside its solo spans. JAAH fills the rest of the track.
            # A disagreement is recorded in beats (JAAH bar 1 minus WJazzD bar 1).
            ibi = float(np.median(np.diff(jb)))
            jd = np.array(j["downbeats"])
            disagree = []
            for so in solos:
                wd = np.array([x for x in downbeats if so["start"] - 0.05 <= x <= so["end"] + 0.05])
                if len(wd) and len(jd):
                    off = float(np.median((jd[np.abs(wd[:, None] - jd[None, :]).argmin(axis=1)] - wd))) / ibi
                    disagree.append({"melid": so["melid"], "jaah_minus_wjazzd_beats": round(off, 2)})
            truth["maps"]["bar_phase"] = disagree
            offs = [x["jaah_minus_wjazzd_beats"] for x in disagree]
            ks = {round(o) for o in offs}
            uncertain = []
            if len(ks) == 1 and all(abs(o - round(o)) < 0.2 for o in offs) and ks != {0}:
                # JAAH's bars sit k beats off WJazzD's in every solo: move them onto WJazzD's phase.
                k = ks.pop()
                jb_all = np.array(sorted(j["beats"]))
                def mv(x, k=k):
                    i = int(np.abs(jb_all - x).argmin()) - k
                    return float(jb_all[min(max(i, 0), len(jb_all) - 1)])
                j["downbeats"] = [mv(x) for x in j["downbeats"]]
                j["chorus_starts"] = [mv(x) for x in j["chorus_starts"]]
                j["bars"] = [{**x, "t": round(mv(x["t"]), 3)} for x in j["bars"]]
                truth["maps"]["jaah"]["bar_shift_beats"] = -k
            elif ks != {0}:
                # The datasets disagree in different directions. JAAH bar phase is unknown outside the solos.
                cuts = sorted((so["start"], so["end"]) for so in solos)
                for s0, s1 in j["beat_spans"]:
                    cur = s0
                    for c0, c1 in cuts:
                        if c0 > cur:
                            uncertain.append([round(cur, 3), round(min(c0, s1), 3)])
                        cur = max(cur, c1)
                    if cur < s1:
                        uncertain.append([round(cur, 3), round(s1, 3)])
            truth["downbeat_uncertain"] = uncertain
            inside = lambda x: any(so["start"] - 0.1 <= x <= so["end"] + ibi for so in solos)
            beats = beats + [x for x in j["beats"] if not inside(x)]
            downbeats = downbeats + [x for x in j["downbeats"] if not inside(x)]
            chorus_starts = chorus_starts + [x for x in j["chorus_starts"] if not inside(x)]
            bars = bars + [x for x in j["bars"] if not inside(x["t"])]
            spans = spans + j["beat_spans"]
        else:
            beats, downbeats, chorus_starts, bars, spans = j["beats"], j["downbeats"], j["chorus_starts"], j["bars"], j["beat_spans"]
        truth["parts"] = j["parts"]
        truth["jaah_sections"] = jaah_sections(j["parts"], duration)

    if "jsd" in t:
        secs = jsd_sections(t["jsd"])
        # JSD shares WJazzD's audio. Offset: first bar of each WJazzD solo vs the nearest JSD boundary.
        a = a_wj
        # Offset: the one that puts the most JSD boundaries within 1.5 s of independent
        # references (WJazzD solo starts and ends, JAAH part starts). Robust to a few disagreements.
        refs = [so["start"] for so in solos] + [so["end"] for so in solos] + [p["start"] for p in truth.get("parts", [])]
        jb_src = np.array(sorted({s["start"] for s in secs} | {s["end"] for s in secs}))
        refs = np.array(refs)
        best = (-1, np.inf, 0.0)
        # JSD and our file differ by at most their length difference, plus a little lead-in.
        dur_jsd = float(next(l.split(",")[1] for l in (JSD / "track_durations.csv").read_text().splitlines()
                             if l.split(",")[0] == t["jsd"]))
        diff = duration - a * dur_jsd
        for g in np.arange(min(0.0, diff) - 3, max(0.0, diff) + 3, 0.02):
            d = np.abs((a * jb_src + g)[:, None] - refs[None, :]).min(axis=0)
            n, med = int((d < 1.5).sum()), float(np.median(d[d < 1.5])) if (d < 1.5).any() else np.inf
            if (n, -med) > (best[0], -best[1]):
                best = (n, med, float(g))
        b = best[2]
        offs = [best[0], len(refs)]
        truth["sources"].append("jsd")
        truth["maps"]["jsd"] = {"a": round(a, 5), "b": round(b, 3), "refs_matched": offs}
        for s in secs:
            s["start"], s["end"] = round(a * s["start"] + b, 3), round(a * s["end"] + b, 3)
        truth["jsd_sections"] = [s for s in secs if s["label"] != "silence"]

    # Sections, by trust: WJazzD solo spans, then JAAH parts, then JSD segments.
    base = truth.get("jaah_sections") or truth.get("jsd_sections") or []
    truth["sections"] = impose_solos(base, solos, duration)
    # Disputed: JAAH and JSD name a different leader, outside the WJazzD solos. Not scored.
    disputed = []
    if truth.get("jaah_sections") and truth.get("jsd_sections"):
        def kind_at(secs, x):
            k = None
            for s in secs:
                if s["start"] <= x:
                    k = s["kind"]
            return k
        in_solo = lambda x: any(so["start"] <= x <= so["end"] for so in solos)
        for x in np.arange(0, duration, 0.5):
            if not in_solo(x) and kind_at(truth["jaah_sections"], x) != kind_at(truth["jsd_sections"], x):
                if disputed and x - disputed[-1][1] <= 0.5:
                    disputed[-1][1] = float(x)
                else:
                    disputed.append([float(x), float(x)])
    truth["disputed"] = [[round(a, 1), round(b + 0.5, 1)] for a, b in disputed if b - a >= 2.0]

    # Merge chorus starts closer than 1 s. The first listed (WJazzD) wins.
    merged = []
    for c in chorus_starts:
        if all(abs(c - m) >= 1.0 for m in merged):
            merged.append(c)
    truth.update({
        "beats": _r(beats), "downbeats": _r(downbeats), "chorus_starts": _r(merged),
        "beat_spans": _merge(spans), "bars": sorted(bars, key=lambda x: x["t"]), "bass": bass,
        "solo_notes": sorted(notes, key=lambda n: n["t"]), "solos": solos,
    })
    apply_ab(truth, t)
    write_json(TRUTH / f"{tid}.json", truth)


if __name__ == "__main__":
    ids = sys.argv[1:] or [t["id"] for t in tracks()]
    for tid in ids:
        build_taps(track(tid)) if track(tid).get("taps") else build(tid)
