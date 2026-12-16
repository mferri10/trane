"""Measured features of a track: named measures that a listener can hear (trane-a87).

Every function here takes audio arrays and beat times and returns plain numbers. It reads no file and knows
no stage, so the bench (`bench/candidates/features.py`) scores the same code that the `features` stage runs.
`docs/listening-review.md`, "Measured features", holds the proof of each measure.

A measure is a dict: `value` (one number for the track, or None), `curve` (`{"step": seconds, "values": [...]}`,
None where a window has no value), `n` (how many observations made the value) and, when the value is None,
`absent`: the reason in plain words. A value that cannot be computed is a result. It is never zero.

All audio is mono at `SR`.
"""

import numpy as np

SR = 22050
WINDOW = 20.0  # seconds per point of a curve


def measure(value, curve=None, n=None, absent=None, **more) -> dict:
    out = {"value": None if value is None else round(float(value), 3)}
    if curve is not None:
        out["curve"] = {"step": WINDOW, "values": [None if v is None else round(float(v), 3) for v in curve]}
    if n is not None:
        out["n"] = int(n)
    if out["value"] is None:
        out["absent"] = absent or "not measured"
    return {**out, **more}


def windows(duration: float, step: float = WINDOW) -> list[tuple[float, float]]:
    edges = np.arange(0, max(duration, step), step)
    return [(float(a), float(min(a + step, duration))) for a in edges if duration - a >= step / 2 or a == 0]


def beat_period(beats: np.ndarray):
    """The local beat period at a time: the median of the eight beat intervals around it."""
    b = np.asarray(beats, dtype=float)
    ibi = np.diff(b)
    mid = (b[:-1] + b[1:]) / 2

    def at(t: float) -> float:
        i = int(np.searchsorted(mid, t))
        return float(np.median(ibi[max(0, i - 4): i + 4]))
    return at


# ------------------------------------------------------------------ swing ratio

SWING_FMIN = 5000.0   # the band of the ride cymbal and the hi-hat
SWING_HOP = 64        # 2.9 ms: the short part of a fast swing pair is under 100 ms
SWING_MIN_N = 30
SWING_MAX_SPREAD = 0.8


def cymbal_flux(y: np.ndarray) -> np.ndarray:
    """Spectral flux above 5 kHz, one value per hop. Computed in blocks of 30 s: a hop of 64 samples over a
    whole track would hold some gigabytes at once."""
    import librosa

    keep = librosa.fft_frequencies(sr=SR, n_fft=1024) >= SWING_FMIN
    block, out, prev = 30 * SR // SWING_HOP * SWING_HOP, [], None
    for start in range(0, len(y), block):
        seg = y[max(0, start - 1024): start + block + 1024]
        S = np.abs(librosa.stft(seg, n_fft=1024, hop_length=SWING_HOP, center=True))[keep]
        first = (start - max(0, start - 1024)) // SWING_HOP
        band = np.log1p(50 * S[:, first: first + block // SWING_HOP])
        if prev is not None:
            band = np.c_[prev, band]
        flux = np.maximum(0, np.diff(band, axis=1)).sum(axis=0)
        out.append(flux if prev is not None else np.r_[0, flux])
        prev = band[:, -1:]
    return np.concatenate(out)[: 1 + len(y) // SWING_HOP]


def cymbal_onsets(y: np.ndarray) -> np.ndarray:
    """Onset times in the cymbal band."""
    import librosa

    on = librosa.onset.onset_detect(onset_envelope=cymbal_flux(y), sr=SR, hop_length=SWING_HOP, units="frames", backtrack=False,
                                    delta=0.12, wait=int(0.05 * SR / SWING_HOP))
    return librosa.frames_to_time(on, sr=SR, hop_length=SWING_HOP)


def swing_pairs(onsets, period) -> list[tuple[float, float]]:
    """(time, long part / short part) for every three onsets in a row that span one beat. `period` is a number of
    seconds or a function of time. The middle onset is the offbeat stroke. No bar grid and no beat phase is used:
    only the length of a beat."""
    on, out = np.asarray(onsets, dtype=float), []
    for a, b, c in zip(on, on[1:], on[2:]):
        p = period(a) if callable(period) else period
        if 0.85 * p <= c - a <= 1.15 * p and min(b - a, c - b) > 0.12 * p:
            out.append((float(a), float(max(b - a, c - b) / min(b - a, c - b))))
    return out


def swing_stats(onsets, period) -> tuple[int, float | None, float | None]:
    """(count, median ratio, spread) of the swing pairs at one beat period."""
    r = np.array([x for _, x in swing_pairs(onsets, period)])
    if len(r) < 4:
        return len(r), None, None
    return len(r), float(np.median(r)), float(np.percentile(r, 75) - np.percentile(r, 25))


def swing_ratio(y: np.ndarray | None, beats, duration: float, onsets=None) -> dict:
    """The long-short ratio of the cymbal eighth notes: 1 is even, 2 is a triplet feel, 3 is a dotted feel.
    `y` is the drum stem or the mix; `onsets` are its cymbal onsets when the caller has them. Absent when the
    strokes make no steady pattern: random strokes give a median near 2.2 with a spread above 2, so a wide
    spread is the mark of no pattern."""
    if beats is None or len(beats) < 16:
        return measure(None, absent="no beat")
    pairs = swing_pairs(cymbal_onsets(y) if onsets is None else onsets, beat_period(beats))
    r = np.array([x for _, x in pairs])
    t = np.array([x for x, _ in pairs])
    curve = []
    for a, b in windows(duration):
        w = r[(t >= a) & (t < b)]
        ok = len(w) >= 8 and np.percentile(w, 75) - np.percentile(w, 25) <= SWING_MAX_SPREAD
        curve.append(float(np.median(w)) if ok else None)
    if len(r) < SWING_MIN_N:
        return measure(None, curve, len(r), "too few offbeat cymbal strokes")
    spread = float(np.percentile(r, 75) - np.percentile(r, 25))
    if spread > SWING_MAX_SPREAD:
        return measure(None, curve, len(r), "the cymbal strokes make no steady pattern", spread=round(spread, 3))
    return measure(np.median(r), curve, len(r), spread=round(spread, 3))


# ------------------------------------------------------------------ the beat level

def halves(beats) -> np.ndarray:
    """The beats with one more beat in the middle of each pair."""
    b = np.asarray(beats, dtype=float)
    return np.sort(np.r_[b, (b[:-1] + b[1:]) / 2])


def one_level(beats) -> np.ndarray:
    """The beats at one metrical level. The tracker changes level inside some tracks: it follows the quarter
    note, then the half note. A beat of about twice the median length gets a beat in its middle. In a run of
    beats of about half the median length, every other beat goes."""
    b = np.asarray(beats, dtype=float)
    if len(b) < 16:
        return b
    ref = float(np.median(np.diff(b)))
    out, i = [b[0]], 0
    while i < len(b) - 1:
        gap = b[i + 1] - b[i]
        if 1.7 * ref <= gap <= 2.3 * ref:
            out += [(b[i] + b[i + 1]) / 2, b[i + 1]]
            i += 1
        elif i + 2 < len(b) and 0.43 * ref <= gap <= 0.59 * ref and 0.43 * ref <= b[i + 2] - b[i + 1] <= 0.59 * ref:
            out.append(b[i + 2])
            i += 2
        else:
            out.append(b[i + 1])
            i += 1
    return np.array(out)


SWUNG = 1.5  # a pair with a long part of 1.5 times the short part or more is a swing pair


def beat_level(beats, cym_onsets) -> tuple[np.ndarray, int, str]:
    """The tracked beats at the level of the quarter note. The tracker follows a fast swing tune at half its
    tempo now and then (two of the 17 bench tracks). The sign: 30 or more swing pairs fit a beat of half the
    tracked length in a steady pattern, and the pairs that fit the tracked beat are even. A swing pair spans
    one quarter note; three quarter notes in a row are even. A tune in straight eighths gives even pairs at
    half the beat, and a swing tune at the right tempo gives swing pairs at the tracked beat: neither is
    doubled. Returns (beats, factor, reason). The factor is 2 when the beats were doubled."""
    b = one_level(beats if beats is not None else [])
    if len(b) < 16:
        return b, 1, ""
    at = beat_period(b)
    n, ratio, spread = swing_stats(cym_onsets, lambda t: at(t) / 2)
    _, full, _ = swing_stats(cym_onsets, at)
    if n >= SWING_MIN_N and spread <= SWING_MAX_SPREAD and ratio >= SWUNG and (full is None or full < SWUNG):
        return halves(b), 2, f"{n} swing pairs (ratio {ratio:.2f}) fit half the tracked beat; at the tracked beat the pairs are even"
    return b, 1, ""


# ------------------------------------------------------------------ note density

QUIET_DB = -20.0  # a stem this far under the mix does not sound


def level_db(y: np.ndarray, mix: np.ndarray, a: float, b: float) -> float:
    i, j = int(a * SR), int(b * SR)
    num, den = float(np.sqrt(np.mean(y[i:j] ** 2) + 1e-12)), float(np.sqrt(np.mean(mix[i:j] ** 2) + 1e-12))
    return 20 * np.log10(num / den + 1e-9)


def onset_times(y: np.ndarray) -> np.ndarray:
    import librosa

    return librosa.onset.onset_detect(y=y, sr=SR, hop_length=256, units="time", backtrack=False)


def density(y: np.ndarray, mix: np.ndarray, beats, duration: float | None = None, onsets=None) -> dict:
    """Onsets per beat of one stem, over the windows where the stem sounds on a steady beat (three quarters of
    the beats of the window are steady). `onsets` replaces the onset detector (the notes of a transcriber, for a
    horn)."""
    duration = duration or len(mix) / SR
    if beats is None or len(beats) < 16:
        return measure(None, absent="no beat")
    b = np.asarray(beats, dtype=float)
    on = onset_times(y) if onsets is None else np.asarray(onsets, dtype=float)
    steady, mid = steady_beats(b), (b[:-1] + b[1:]) / 2
    curve, counts, nbeats = [], 0, 0
    for a, e in windows(duration):
        k = int(((b >= a) & (b < e)).sum())
        w = steady[(mid >= a) & (mid < e)]
        if k < 4 or level_db(y, mix, a, e) < QUIET_DB or not len(w) or w.mean() < 0.75:  # "per beat" needs a steady beat
            curve.append(None)
            continue
        c = int(((on >= a) & (on < e)).sum())
        curve.append(c / k)
        counts, nbeats = counts + c, nbeats + k
    if nbeats < 16:
        return measure(None, curve, nbeats, "the part does not sound on a steady beat")
    return measure(counts / nbeats, curve, nbeats)


def rate(y: np.ndarray, mix: np.ndarray, duration: float | None = None) -> dict:
    """Onsets per second of one stem, over the windows where the stem sounds. It needs no beat, so a free track
    has it too."""
    duration = duration or len(mix) / SR
    on = onset_times(y)
    curve, counts, secs = [], 0, 0.0
    for a, e in windows(duration):
        if level_db(y, mix, a, e) < QUIET_DB:
            curve.append(None)
            continue
        c = int(((on >= a) & (on < e)).sum())
        curve.append(c / (e - a))
        counts, secs = counts + c, secs + (e - a)
    if secs < WINDOW:
        return measure(None, curve, 0, "the part does not sound")
    return measure(counts / secs, curve, counts)


# ------------------------------------------------------------------ bass

BASS_FMIN, BASS_FMAX = "E1", "G3"
BASS_WINDOW_BEATS = 16
WALK_MOVE, PEDAL_HOLD = 0.6, 0.7


def bass_f0(bass: np.ndarray):
    import librosa

    f0, _, _ = librosa.pyin(bass, fmin=librosa.note_to_hz(BASS_FMIN), fmax=librosa.note_to_hz(BASS_FMAX), sr=SR,
                            frame_length=2048, hop_length=256)
    return f0, librosa.times_like(f0, sr=SR, hop_length=256)


def beat_pitches(f0, times, beats) -> list:
    """One MIDI pitch per beat: the median of the voiced frames in the first four fifths of the beat. None when
    the beat has no clear pitch."""
    import librosa

    b, out = np.asarray(beats, dtype=float), []
    for a, e in zip(b[:-1], b[1:]):
        seg = f0[(times >= a) & (times < a + 0.8 * (e - a))]
        seg = seg[~np.isnan(seg)]
        out.append(int(round(float(np.median(librosa.hz_to_midi(seg))))) if len(seg) >= 3 else None)
    return out


def bass_facts(pitches: list) -> tuple[float, float] | None:
    """(move, hold) of a run of beat pitches. move: the share of beats that bring a new pitch. hold: the share of
    beats on the most common pitch class. None when under half of the beats have a pitch."""
    known = [p for p in pitches if p is not None]
    pairs = [(a, b) for a, b in zip(pitches, pitches[1:]) if a is not None and b is not None]
    if len(known) < max(4, len(pitches) / 2) or len(pairs) < 4:
        return None
    hold = np.bincount(np.array(known) % 12, minlength=12).max() / len(known)
    return float(np.mean([a != b for a, b in pairs])), float(hold)


def bass_state(move: float, hold: float) -> str:
    return "walk" if move >= WALK_MOVE and hold < PEDAL_HOLD else "pedal" if hold >= PEDAL_HOLD else "other"


def bass(bass_y: np.ndarray, mix: np.ndarray, beats, duration: float | None = None, f0=None, times=None) -> dict:
    """What the bass does. Four measures and a timeline of states.
      bass_out    the share of the track where the bass stem is 20 dB under the mix: the bass lays out
      bass_move   where it plays on a steady beat: the share of beats that bring a new pitch (a walking line is
                  above 0.6). 16 beats count only when 12 of them are steady
      bass_hold   where it plays: the share of beats on the most common pitch class of each 16 beats
                  (a pedal is above 0.7)
      bass_walk, bass_pedal   the share of the track in each state
    `states` lists [start, state] with state one of walk, pedal, other, out."""
    duration = duration or len(mix) / SR
    wins = windows(duration)
    out_flags = [level_db(bass_y, mix, a, e) < QUIET_DB for a, e in wins]
    res = {"bass_out": measure(float(np.mean(out_flags)), [1.0 if f else 0.0 for f in out_flags], len(wins))}
    if beats is None or len(beats) < 2 * BASS_WINDOW_BEATS:
        for k in ("bass_move", "bass_hold", "bass_walk", "bass_pedal"):
            res[k] = measure(None, absent="no beat")
        res["states"] = {"value": None, "states": [[round(a, 1), "out" if f else "other"] for (a, _), f in zip(wins, out_flags)]}
        return res
    b = np.asarray(beats, dtype=float)
    if f0 is None:
        f0, times = bass_f0(bass_y)
    pitches = beat_pitches(f0, times, b)
    steady = steady_beats(b)
    runs = []  # (start, end, move, hold) per 16 beats where the bass sounds
    for i in range(0, len(pitches) - BASS_WINDOW_BEATS + 1, BASS_WINDOW_BEATS):
        a, e = float(b[i]), float(b[i + BASS_WINDOW_BEATS])
        if level_db(bass_y, mix, a, e) < QUIET_DB:
            runs.append((a, e, None, None, "out"))
            continue
        if steady[i:i + BASS_WINDOW_BEATS].mean() < 0.75:  # no steady beat here: a pitch per beat says nothing
            runs.append((a, e, None, None, "other"))
            continue
        f = bass_facts(pitches[i:i + BASS_WINDOW_BEATS])
        runs.append((a, e, *(f or (None, None)), bass_state(*f) if f else "other"))
    known = [r for r in runs if r[2] is not None]

    def curve(idx):
        vals = []
        for a, e in wins:
            w = [r[idx] for r in known if r[0] < e and r[1] > a]
            vals.append(float(np.mean(w)) if w else None)
        return vals
    if len(known) < 2:
        sounding = [r for r in runs if r[4] != "out"]
        why = "the bass has no clear pitch" if sounding and any(steady[np.searchsorted(b, r[0]):np.searchsorted(b, r[1])].mean() >= 0.75
                                                                 for r in sounding) else "no steady beat where the bass plays"
        for k in ("bass_move", "bass_hold"):
            res[k] = measure(None, absent=why if sounding else "the bass lays out", n=len(known))
    else:
        res["bass_move"] = measure(np.mean([r[2] for r in known]), curve(2), len(known))
        res["bass_hold"] = measure(np.mean([r[3] for r in known]), curve(3), len(known))
    span = sum(r[1] - r[0] for r in runs) or 1.0
    for name, state in (("bass_walk", "walk"), ("bass_pedal", "pedal")):
        res[name] = measure(sum(r[1] - r[0] for r in runs if r[4] == state) / span, n=len(runs))
    res["states"] = {"value": None, "states": [[round(r[0], 1), r[4]] for i, r in enumerate(runs) if i == 0 or runs[i - 1][4] != r[4]]}
    return res


# ------------------------------------------------------------------ harmony rate

HARMONY_STAY = 4.0   # what a chord change costs the decoder; set on the bench
_TRIADS = None


def triads() -> np.ndarray:
    """24 unit templates: 12 major and 12 minor triads."""
    global _TRIADS
    if _TRIADS is None:
        t = np.array([np.roll(q, k) for q in ([1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0], [1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0])
                      for k in range(12)], dtype=float)
        _TRIADS = t / np.linalg.norm(t, axis=1, keepdims=True)
    return _TRIADS


def decode(scores: np.ndarray, stay: float) -> np.ndarray:
    """The best path through (steps, states) scores when a change of state costs `stay`."""
    n, k = scores.shape
    dp, back = scores[0].copy(), np.zeros((n, k), dtype=int)
    for i in range(1, n):
        best, arg = dp.max(), int(dp.argmax())
        keep = dp + stay >= best
        back[i] = np.where(keep, np.arange(k), arg)
        dp = np.where(keep, dp + stay, best) + scores[i]
    path = [int(dp.argmax())]
    for i in range(n - 1, 0, -1):
        path.append(int(back[i][path[-1]]))
    return np.array(path[::-1])


def beat_triads(harm: np.ndarray, beats, stay: float = HARMONY_STAY) -> np.ndarray:
    """One triad (0..23) per beat: chroma of the harmony signal per beat, matched to 24 triads, smoothed."""
    import librosa

    b = np.asarray(beats, dtype=float)
    chroma = librosa.feature.chroma_cqt(y=harm, sr=SR, hop_length=512)
    cols = librosa.util.sync(chroma, librosa.time_to_frames(b, sr=SR, hop_length=512), aggregate=np.median)[:, 1:][:, :len(b)]
    cols = cols / (np.linalg.norm(cols, axis=0, keepdims=True) + 1e-9)
    return decode((triads() @ cols).T * 10, stay)


def harmony_rate(harm: np.ndarray, beats, duration: float | None = None) -> dict:
    """How fast the harmony moves: triad changes per four beats. `harm` is the piano stem plus the bass stem (a
    horn line carries notes outside the chord). The tracked bar length is not used: no reader gives it off 4/4.
    The decoder is slow to change, so the number is lower than a count of the written chords: it ranks tracks,
    and it is not a chord count. A modal tune is near 0.25, a tune with two chords a bar is near 0.7."""
    duration = duration or len(harm) / SR
    if beats is None or len(beats) < 32:
        return measure(None, absent="no beat")
    b = np.asarray(beats, dtype=float)
    path = beat_triads(harm, b)
    change = np.r_[0, np.diff(path) != 0][: len(b)].astype(float)
    curve = []
    for a, e in windows(duration):
        m = (b[: len(change)] >= a) & (b[: len(change)] < e)
        curve.append(float(change[m].sum() / (m.sum() / 4)) if m.sum() >= 8 else None)
    return measure(change.sum() / (len(change) / 4), curve, len(change))


# ------------------------------------------------------------------ pulse, tempo, bar grid

STEADY_FLOOR = 0.03  # seconds: the tracker's grid of 20 ms moves a beat length by up to 20 ms
STEADY_MIN = 0.6     # under this share of steady beats a track has no tempo: the bench's free tracks are at 0.5 or under,
#                      its steady ones at 0.79 or over


SPREAD_MAX = 0.5     # a tempo that moves more than this inside the track is no tempo: steady bench tracks are at 0.24 or
#                      under, free ones at 1.05 or over, and a second encoding keeps each on its side


def tempo_spread(beats) -> float:
    """The 10th to 90th percentile range of the length of eight beats in a row, over its median."""
    b = np.asarray(beats, dtype=float)
    eight = (b[8:] - b[:-8]) / 8
    return float((np.percentile(eight, 90) - np.percentile(eight, 10)) / np.median(eight))


GRID_MIN = 0.35      # a track with this share on a grid has a beat: the steady bench tracks are at 0.35 or over, the free
                     # ones at 0.05 or under
NO_STEADY = "no steady beat"
NO_ONE_TEMPO = "no one tempo: the tempo changes inside the track"


def grid_seconds(b: np.ndarray, ok: np.ndarray) -> float:
    """The seconds inside runs of 16 or more steady beats."""
    covered, i = 0.0, 0
    while i < len(ok):
        j = i
        while j < len(ok) and ok[j]:
            j += 1
        if j - i >= 16:
            covered += b[j] - b[i]
        i = max(j, i + 1)
    return covered


def no_tempo(beats) -> str | None:
    """Why the tracked beats are not one tempo, or None when they are. The tracker gives beats on a free track
    too; there under 60 % of them are steady, or the tempo wanders and no long run is steady: "no steady beat".
    A track with long steady runs can still have no one tempo: a suite, a ballad that the tracker follows at two
    levels, a tune that changes its tempo."""
    b = np.asarray(beats if beats is not None else [], dtype=float)
    if len(b) < 16:
        return "no beat"
    ok = steady_beats(b)
    if ok.mean() < STEADY_MIN:
        return NO_STEADY
    if tempo_spread(b) <= SPREAD_MAX:
        return None
    return NO_ONE_TEMPO if grid_seconds(b, ok) / (b[-1] - b[0]) >= GRID_MIN else NO_STEADY


def has_tempo(beats) -> bool:
    """True when the tracked beats are one tempo (see `no_tempo`)."""
    return no_tempo(beats) is None


def steady_beats(beats) -> np.ndarray:
    """One flag per beat length: within 10 % (30 ms at least) of the median of the eight around it."""
    b = np.asarray(beats, dtype=float)
    ibi = np.diff(b)
    at = beat_period(b)
    local = np.array([at(t) for t in (b[:-1] + b[1:]) / 2])
    return np.abs(ibi - local) <= np.maximum(0.1 * local, STEADY_FLOOR)


def pulse(beats, duration: float) -> dict:
    """Facts about the beat, from the beats alone.
      tempo        beats per minute: the median length of eight beats in a row, over eight. The tracker gives
                   times on a grid of 20 ms, so one beat is too coarse a ruler. Absent when the beats are no
                   tempo (`has_tempo`): the tracker gives beats on a free track too
      tempo_drift  the tempo of the last quarter of the beats over the tempo of the first quarter, minus 1
                   (0.05 is 5 % faster at the end)
      tempo_spread the 10th to 90th percentile range of the length of eight beats, over its median: how far
                   the tempo moves inside the track. Cut at 1: above that the number means only "no tempo"
      beat_steady  the share of beats whose length is within 10 % (30 ms at least) of the eight beats around them
      grid_share   the share of the track inside runs of 16 or more steady beats"""
    res = {}
    b = np.asarray(beats if beats is not None else [], dtype=float)
    if len(b) < 16:
        for k in ("tempo", "tempo_drift", "tempo_spread", "beat_steady"):
            res[k] = measure(None, absent="no beat")
        res["grid_share"] = measure(0.0, n=len(b))
        return res
    ibi = np.diff(b)
    eight = (b[8:] - b[:-8]) / 8
    mid = (b[:-1] + b[1:]) / 2
    ok = steady_beats(b)
    q = max(2, len(eight) // 4)
    if not has_tempo(b):  # the tracker gives beats on a free track too: they are no tempo
        res["tempo"] = measure(None, absent=no_tempo(b), n=len(ibi))
        res["tempo_drift"] = measure(None, absent=no_tempo(b), n=len(ibi))
    else:
        res["tempo"] = measure(60 / np.median(eight), n=len(ibi))
        res["tempo_drift"] = measure(np.median(eight[:q]) / np.median(eight[-q:]) - 1, n=len(ibi))
    res["tempo_spread"] = measure(min(1.0, tempo_spread(b)), n=len(ibi))
    curve = []
    for a, e in windows(duration):
        w = ok[(mid >= a) & (mid < e)]
        curve.append(float(w.mean()) if len(w) >= 4 else None)
    res["beat_steady"] = measure(ok.mean(), curve, len(ok))
    res["grid_share"] = measure(min(1.0, grid_seconds(b, ok) / duration), n=len(ok))
    return res


# ------------------------------------------------------------------ the share that each part leads

def lead_share(sections: list[dict], duration: float) -> dict:
    """The share of the track that each instrument leads, from a section map (the `hearing` stage). A section
    runs to the start of the next one. `band` is a section that nobody leads."""
    secs = sorted(sections or [], key=lambda s: s["start"])
    if not secs or duration <= 0:
        return {}
    shares = {}
    for s, nxt in zip(secs, secs[1:] + [{"start": duration}]):
        who = (s.get("lead") or "band").strip().lower() or "band"
        shares[who] = shares.get(who, 0.0) + max(0.0, nxt["start"] - s["start"])
    return {who: round(v / duration, 3) for who, v in sorted(shares.items(), key=lambda kv: -kv[1])}


# ------------------------------------------------------------------ what ships

VERSION = 1
EMBEDDER = "mert"  # the embedding model of the `embed` stage; the bench chose it
# The measures that the bench proved: only these enter the `features` stage. name -> (method, source).
# A measure that is not here stays in the bench until its proof (docs/listening-review.md, Measured features).
ABOUT = {
    "beat_level": ("the tracked beats at one level, doubled when swing pairs fit half a beat", "mix, beats"),
    "tempo": ("the median length of eight beats in a row", "beats"),
    "tempo_spread": ("the 10th to 90th percentile range of the length of eight beats, over its median; cut at 1", "beats"),
    "grid_share": ("the share of the track inside runs of 16 or more steady beats", "beats"),
    "swing_ratio": ("the long part over the short part of three cymbal onsets in a row that span one beat; the median", "mix above 5 kHz, beats"),
    "density.piano": ("onsets per beat where the stem sounds on a steady beat (spectral flux)", "piano stem, beats"),
    "density.drums": ("onsets per beat where the stem sounds on a steady beat (spectral flux)", "drum stem, beats"),
    "rate.piano": ("onsets per second where the stem sounds (spectral flux); no beat needed", "piano stem"),
    "rate.drums": ("onsets per second where the stem sounds (spectral flux); no beat needed", "drum stem"),
    "harmony_rate": ("triad changes per four beats: chroma per beat, 24 triads, a decoder that is slow to change", "piano and bass stems, beats"),
    "bass_out": ("the share of the track where the stem is 20 dB under the mix", "bass stem, mix"),
    "bass_move": ("the share of beats that bring a new pitch (pYIN, one pitch per beat)", "bass stem, beats"),
    "bass_hold": ("the share of beats on the most common pitch class of each 16 beats", "bass stem, beats"),
    "bass_walk": ("the share of the track where bass_move is 0.6 or more and bass_hold is under 0.7", "bass stem, beats"),
    "bass_pedal": ("the share of the track where bass_hold is 0.7 or more", "bass stem, beats"),
    "states": ("the bass state of each 16 beats: walk, pedal, other, out", "bass stem, beats"),
    "lead_share": ("the share of the track that each instrument leads, from the sections of the hearing model", "hearing"),
}


# A measure whose value ranks tracks, and whose curve over the track did not pass the bench: the stage keeps
# the value and leaves the curve out.
NO_CURVE = ("harmony_rate",)


def proven(name: str) -> bool:
    return name in ABOUT


def shipped(name: str, m: dict) -> dict:
    """The measure as the stage stores it: with its method and source, without a curve that is not proven."""
    return {k: v for k, v in m.items() if not (k == "curve" and name in NO_CURVE)} | about(name)


def about(name: str) -> dict:
    method, source = ABOUT[name]
    return {"method": f"features@{VERSION}: {method}", "source": source}


# ------------------------------------------------------------------ every measure of one track

FAMILIES = ("horn", "piano", "bass", "drums")


def measures(stems: dict, mix: np.ndarray, beats, duration: float | None = None, sections: list | None = None,
             horn_notes=None) -> dict:
    """Every measure of one track. `stems` maps a family (horn, piano, bass, drums) to its signal; a family
    that the separator does not give is left out. `beats` are the tracked beats. `sections` is the section map
    of the hearing stage, when there is one. `horn_notes` are the onset times of the transcribed horn notes."""
    duration = duration or len(mix) / SR
    cym = cymbal_onsets(mix)
    f0 = times = None
    if "bass" in stems:
        f0, times = bass_f0(stems["bass"])
    b, factor, why = beat_level(beats, cym)
    # A measure "per beat" needs a tempo. On a free track the tracker's beats are arbitrary (a second encoding of
    # one track gave other beats), so those measures are absent there, with the reason of `no_tempo`.
    pb = b if has_tempo(b) else None
    m = {"beat_level": {"value": factor, "why": why}, "swing_ratio": swing_ratio(None, pb, duration, onsets=cym)}
    if "drums" in stems:
        m["swing_ratio_drums"] = swing_ratio(stems["drums"], pb, duration)
    for k in FAMILIES:
        if k in stems:
            m[f"density.{k}"] = density(stems[k], mix, pb, duration)
            m[f"rate.{k}"] = rate(stems[k], mix, duration)
    if horn_notes is not None and "horn" in stems:
        m["density.horn_notes"] = density(stems["horn"], mix, pb, duration, onsets=horn_notes)
    if "bass" in stems:
        m.update(bass(stems["bass"], mix, pb, duration, f0=f0, times=times))
        harm = stems["bass"] + stems["piano"] if "piano" in stems else stems["bass"] + stems["horn"]
        m["harmony_rate"] = harmony_rate(harm, pb, duration)
    if pb is None and len(b) >= 16:
        for v in m.values():
            if v.get("absent") == "no beat":
                v["absent"] = no_tempo(b)
    m.update(pulse(b, duration))
    if sections:
        m["lead_share"] = {"value": None, "shares": lead_share(sections, duration), "n": len(sections)}
    return m
