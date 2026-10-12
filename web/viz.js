// Canvas drawing (section strip, waveform, notes, pulse curve), scrubbing, and the form grid maths.

import { css, fmt, nearest, upperBound } from "./util.js";

export const KIND = { sax: "--k-sax", piano: "--k-piano", bass: "--k-bass", drums: "--k-drums", head: "--k-head" };
export const VIZ_H = 112;
export const LANES = [["horn", "--k-sax", "Horn"], ["piano", "--k-piano", "Piano"], ["bass", "--k-bass", "Bass"], ["drums", "--k-drums", "Drums"]];
const LANE_H = 6, LANE_GAP = 2;

/** Rows of the canvas, in px. The lanes sit between the note markers and the curve when the track has them.
 * Blind: the waveform only. */
export function vizLayout(o) {
  const L = { strip: [0, 6], wave: [12, 74] };
  if (o.blind) return { ...L, h: 80 };
  let y = 80;
  if (o.lanes) { L.lanes = [y + 6, y + 6 + LANES.length * (LANE_H + LANE_GAP) - LANE_GAP]; y = L.lanes[1]; }
  L.curve = [y + 4, y + 32];
  L.h = L.curve[1];
  return L;
}

export function sizeCanvas(cv, h) {
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth;
  if (cv.style.height !== `${h}px`) cv.style.height = `${h}px`;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w };
}

/** A note's trust: an unchecked note is drawn hollow. A literature note is a verified quote. */
export const isChecked = (n) => n.checked === true;

// opts: {an, from, to, now, sections, notes, chorusLines, activeNote, lanes, tempo, noteSpan, blind}
// `lanes` is the evidence lanes ({step, horn, piano, bass, drums}); `tempo` is tempoCurve(); both optional.
export function drawViz(cv, o) {
  const L = vizLayout(o);
  const { ctx, w } = sizeCanvas(cv, L.h);
  const span = o.to - o.from;
  const X = (t) => ((t - o.from) / span) * w;
  ctx.clearRect(0, 0, w, L.h);

  // section strip
  const secs = o.blind ? [] : o.sections || [];
  secs.forEach((s, i) => {
    const end = secs[i + 1]?.start ?? o.an.duration;
    const x0 = Math.max(0, X(s.start)), x1 = Math.min(w, X(end));
    if (x1 <= x0) return;
    ctx.fillStyle = css(KIND[s.kind] || "--k-head");
    ctx.globalAlpha = o.now >= s.start && o.now < end ? 1 : 0.55;
    ctx.fillRect(x0, L.strip[0], Math.max(1, x1 - x0 - 1.5), L.strip[1]);
  });
  ctx.globalAlpha = 1;

  // chorus lines
  ctx.fillStyle = css("--faint");
  if (!o.blind) for (const t of o.chorusLines || []) { if (t > o.from && t < o.to) ctx.fillRect(Math.round(X(t)), L.wave[0], 1, L.wave[1] - L.wave[0]); }

  // waveform
  const peaks = o.an.peaks, P = peaks.length, dur = o.an.duration;
  const mid = (L.wave[0] + L.wave[1]) / 2, half = (L.wave[1] - L.wave[0]) / 2;
  const step = 3, bw = 2;
  const cWave = css("--wave"), cPlayed = css("--wave-played");
  for (let x = 0; x < w; x += step) {
    const t0 = o.from + (x / w) * span, t1 = o.from + ((x + step) / w) * span;
    const i0 = Math.floor((t0 / dur) * P), i1 = Math.max(i0 + 1, Math.ceil((t1 / dur) * P));
    let m = 0; for (let i = i0; i < i1 && i < P; i++) m = Math.max(m, peaks[i]);
    const hgt = Math.max(1, Math.pow(m, 0.8) * half);
    ctx.fillStyle = t0 < o.now ? cPlayed : cWave;
    ctx.fillRect(x, mid - hgt, bw, hgt * 2);
  }

  if (!o.blind) {
    // note markers: a triangle per authored note, solid when checked, hollow when not; a small diamond per quote
    const accent = css("--accent"), ink = css("--ink");
    for (const n of o.notes || []) {
      if (n.t < o.from || n.t > o.to) continue;
      const x = X(n.t), y = L.wave[1];
      ctx.globalAlpha = n.id === o.activeNote ? 1 : 0.6;
      ctx.beginPath();
      if (n.kind === "literature") {
        ctx.moveTo(x, y); ctx.lineTo(x - 3.5, y + 3.5); ctx.lineTo(x, y + 7); ctx.lineTo(x + 3.5, y + 3.5); ctx.closePath();
        ctx.fillStyle = ink; ctx.fill();
      } else {
        ctx.moveTo(x, y - 1); ctx.lineTo(x - 5, y + 6); ctx.lineTo(x + 5, y + 6); ctx.closePath();
        if (isChecked(n)) { ctx.fillStyle = accent; ctx.fill(); }
        else { ctx.fillStyle = css("--bg"); ctx.fill(); ctx.strokeStyle = accent; ctx.lineWidth = 1.5; ctx.stroke(); }
      }
    }
    ctx.globalAlpha = 1;

    if (L.lanes) drawLanes(ctx, o, L, w, X);
    if (o.tempo) drawTempo(ctx, o, L, w);
    else drawPulse(ctx, o, L, w);
  }

  // playhead
  if (o.now >= o.from && o.now <= o.to) {
    ctx.fillStyle = css("--ink");
    ctx.fillRect(Math.round(X(o.now)) - 1, 0, 2, L.h);
  }
}

// One heat row per instrument family: dark where the family plays. The span of the current note is lit
// behind the rows, so the listener sees who plays while the note speaks.
function drawLanes(ctx, o, L, w, X) {
  const span = o.to - o.from, st = o.lanes.step, step = 2;
  if (o.noteSpan) {
    const x0 = Math.max(0, X(o.noteSpan[0])), x1 = Math.min(w, X(o.noteSpan[1]));
    if (x1 > x0) { ctx.fillStyle = css("--rule"); ctx.fillRect(x0, L.lanes[0] - 3, x1 - x0, L.lanes[1] - L.lanes[0] + 6); }
  }
  LANES.forEach(([key, color], r) => {
    const v = o.lanes[key];
    if (!v) return;
    const y = L.lanes[0] + r * (LANE_H + LANE_GAP);
    ctx.fillStyle = css(color);
    for (let x = 0; x < w; x += step) {
      const t0 = o.from + (x / w) * span, t1 = o.from + ((x + step) / w) * span;
      let m = 0;
      for (let i = Math.floor(t0 / st), e = Math.max(i + 1, Math.ceil(t1 / st)); i < e && i < v.length; i++) m = Math.max(m, v[i] ?? 0);
      if (m < 0.15) continue;
      ctx.globalAlpha = 0.15 + 0.85 * m;
      ctx.fillRect(x, y, step, LANE_H);
    }
  });
  ctx.globalAlpha = 1;
}

// The old steadiness curve: for views that pass no tempo (the pairing cards).
function drawPulse(ctx, o, L, w) {
  const span = o.to - o.from, pulse = o.an.pulse, st = o.an.curveStep;
  const [cy0, cy1] = L.curve, ch = cy1 - cy0;
  ctx.strokeStyle = css("--rule"); ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(0, cy1 - 0.5); ctx.lineTo(w, cy1 - 0.5); ctx.stroke();
  ctx.beginPath();
  for (let x = 0; x <= w; x += 2) {
    const t = o.from + (x / w) * span;
    const v = pulse[Math.min(pulse.length - 1, Math.floor(t / st))] ?? 0;
    const y = cy1 - v * ch;
    x === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  }
  const curve = css("--curve");
  ctx.strokeStyle = curve; ctx.lineWidth = 1.5; ctx.stroke();
  ctx.lineTo(w, cy1); ctx.lineTo(0, cy1); ctx.closePath();
  ctx.globalAlpha = 0.18; ctx.fillStyle = curve; ctx.fill(); ctx.globalAlpha = 1;
}

/**
 * The tempo of the tracked beats, against the track's own tempo. One point per `step` s:
 * `ratio` (local beats per minute over the track's median), or null where there is no steady beat
 * (fewer than 3 beats in the 6 s window, or a steadiness under 0.2). `marks` are runs of at least 8 s
 * at about twice ("x2") or half ("half") the track's tempo.
 */
export function tempoCurve(an, step = 1) {
  const b = an.beats || [];
  if (b.length < 8) return null;
  const ibi = b.slice(1).map((x, i) => x - b[i]);
  const median = (xs) => { const s = [...xs].sort((p, q) => p - q); return s[s.length >> 1]; };
  const med = median(ibi);
  const n = Math.ceil(an.duration / step), ratio = new Array(n).fill(null);
  for (let k = 0; k < n; k++) {
    const t = k * step;
    const pulse = an.pulse?.[Math.floor(t / (an.curveStep || 0.5))];
    if (pulse != null && pulse < 0.2) continue;
    const i0 = upperBound(b, t - 3), i1 = upperBound(b, t + 3);
    if (i1 - i0 < 3) continue;
    ratio[k] = med / median(ibi.slice(i0, i1 - 1));
  }
  const marks = [];
  const kindOf = (r) => (r == null ? null : r > 1.7 ? "x2" : r < 0.6 ? "half" : null);
  for (let k = 0; k < n;) {
    const kind = kindOf(ratio[k]);
    let e = k + 1;
    while (e < n && kindOf(ratio[e]) === kind) e++;
    if (kind && (e - k) * step >= 8) marks.push({ kind, start: k * step, end: e * step });
    k = e;
  }
  return { step, ratio, marks, bpm: Math.round(60 / med) };
}

// The tempo lane: a line around the track's own tempo (the middle rule). Higher is faster, on a log scale.
// A gap is time with no steady beat. A run at double or half tempo is drawn in the accent colour and labelled.
function drawTempo(ctx, o, L, w) {
  const span = o.to - o.from, tc = o.tempo;
  const [y0, y1] = L.curve, midY = (y0 + y1) / 2, h = (y1 - y0) / 2;
  const Y = (r) => midY - Math.max(-1, Math.min(1, Math.log2(r) / 1.2)) * h;
  const X = (t) => ((t - o.from) / span) * w;
  ctx.strokeStyle = css("--rule"); ctx.lineWidth = 1;
  ctx.setLineDash([2, 3]);
  ctx.beginPath(); ctx.moveTo(0, midY + 0.5); ctx.lineTo(w, midY + 0.5); ctx.stroke();
  ctx.setLineDash([]);
  const inMark = (t) => tc.marks.find((m) => t >= m.start && t < m.end);
  const curve = css("--curve"), accent = css("--k-drums");
  let open = false, lastMark = null;
  ctx.lineWidth = 1.5;
  for (let x = 0; x <= w; x += 2) {
    const t = o.from + (x / w) * span;
    const r = tc.ratio[Math.min(tc.ratio.length - 1, Math.floor(t / tc.step))];
    const m = inMark(t) || null;
    if (r == null || m !== lastMark) {
      if (open) ctx.stroke();
      open = false;
    }
    lastMark = m;
    if (r == null) continue;
    if (!open) { ctx.beginPath(); ctx.strokeStyle = m ? accent : curve; ctx.moveTo(x, Y(r)); open = true; }
    else ctx.lineTo(x, Y(r));
  }
  if (open) ctx.stroke();
  ctx.fillStyle = accent;
  ctx.font = '500 10px "Oswald", sans-serif';
  for (const m of tc.marks) {
    if (m.end < o.from || m.start > o.to) continue;
    ctx.fillText(m.kind === "x2" ? "×2" : "½", Math.max(1, X(m.start)), y0 + 9);
  }
}

export function bindScrub(el, from, to, seek) {
  let down = false;
  const at = (e) => { const r = el.getBoundingClientRect(); return from() + Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * (to() - from()); };
  el.addEventListener("pointerdown", (e) => { down = true; el.setPointerCapture(e.pointerId); seek(at(e), false); });
  el.addEventListener("pointermove", (e) => { if (down) seek(at(e), false); });
  el.addEventListener("pointerup", (e) => { if (down) { down = false; seek(at(e), true); } });
  el.addEventListener("pointercancel", () => { down = false; });
}

/* ---------------- form grid ---------------- */

// A track's form is an ordered list of spans (docs/architecture.md). Only `chorus` and `vamp` spans have bars.
export const GRID_KINDS = ["chorus", "vamp"];
const NO_GRID = {
  break: ["Break", "The form stops. One player takes the time alone. The grid comes back with the band."],
  free: ["Free time", "No bars and no chorus here. Follow the steadiness curve and the energy instead."],
  rubato: ["Rubato", "The time stretches and breathes. No steady beat, so no bars."],
};

/** Bar starts from the anchor on. When the form's beats per bar matches the tracked meter, the tracked
 * downbeats give the bars, each moved by the anchor's offset in beats from its nearest downbeat (an anchor
 * one beat after the tracked phase keeps that phase). Else every bpb-th beat counts. */
export function barStarts(form, beats, downbeats = [], meter = null) {
  const bpb = Math.max(1, Math.round(form.beatsPerBar));
  if (downbeats.length && bpb === meter) {
    const d0 = nearest(downbeats, form.anchor);
    const k = nearest(beats, form.anchor) - nearest(beats, downbeats[d0]);
    const starts = [form.anchor];
    for (let j = d0 + 1; j < downbeats.length; j++) {
      const i = nearest(beats, downbeats[j]) + k;
      if (i >= 0 && i < beats.length) starts.push(beats[i]);
    }
    return starts;
  }
  const i0 = nearest(beats, form.anchor);
  const starts = [form.anchor];
  for (let i = i0 + bpb; i < beats.length; i += bpb) starts.push(beats[i]);
  return starts;
}

/** Bar starts per grid span, cut at the span's end. Explicit `barTimes` win over the tracked beats.
 * The same rule as span_bars() in trane/listen.py. */
export function spanBars(spans, beats, downbeats = [], meter = null) {
  return spans.filter((s) => GRID_KINDS.includes(s.kind)).map((s) => {
    const st = s.barTimes?.length ? [...s.barTimes] : barStarts(s, beats, downbeats ?? [], meter);
    return { span: s, starts: st.filter((x) => x < (s.end ?? Infinity)) };
  });
}

/** The span that holds time t. Before the first span: the first span. */
export function spanAt(spans, t) {
  let s = spans[0] || null;
  for (const x of spans) if (x.start <= t) s = x;
  return s;
}

/** Bars per chorus; a vamp counts in phrases of `bars` (default 4). */
export const phrase = (s) => (s.kind === "vamp" ? s.bars || 4 : s.bars);

/** Times of bar 1 of every chorus (or vamp phrase), for the canvas. */
export const chorusLines = (grids) => grids.flatMap((g) => g.starts.filter((_, i) => (i + (g.span.firstBar || 1) - 1) % phrase(g.span) === 0));

/** Choruses in a grid span: its bars, from `firstBar`, over the bars per chorus, rounded. A short tag at the
 * end does not count as a chorus. */
export const choruses = (g) => Math.round((g.starts.length + (g.span.firstBar || 1) - 1) / phrase(g.span));

export function gridPos(starts, form, t) {
  if (!starts.length || t < starts[0] || t >= (form.end ?? Infinity)) return null;
  const n = phrase(form);
  const i = upperBound(starts, t) - 1;
  const len = (starts[i + 1] ?? starts[i] + (starts[i] - (starts[i - 1] ?? starts[i] - 2))) - starts[i];
  const frac = Math.min(0.999, Math.max(0, (t - starts[i]) / len));
  const k = i + (form.firstBar || 1) - 1; // a span may start mid-chorus: `firstBar` is the bar at its anchor
  return { bar: i, chorus: Math.floor(k / n) + 1, inChorus: k % n, beat: Math.floor(frac * 4) };
}

const barCell = (i, label, landmark) => `<div class="bar${landmark ? " landmark" : ""}">
  <span class="bn">${i + 1}</span>${label != null ? `<span class="ch">${label}</span>` : ""}
  <span class="beats"><i></i><i></i><i></i><i></i></span></div>`;

/** The grid of one span. Chorus: one square per bar, four beat dots each; the 12-bar blues marks bars 5 and 9;
 * `rows` sets the bars per line for an uneven form. Vamp: one phrase. Break, free, rubato: a plain card. */
export function gridHTML(span, esc) {
  if (!GRID_KINDS.includes(span.kind)) {
    const [title, text] = NO_GRID[span.kind] || [span.kind, ""];
    return `<div class="grid nogrid"><b>${esc(title)}</b><span>${esc(text)}</span></div>`;
  }
  const n = phrase(span);
  const cell = (i) => barCell(i, span.chords ? esc(span.chords[i]) : null, n === 12 && (i === 4 || i === 8));
  if (span.rows?.length) {
    const w = Math.max(...span.rows);
    let i = 0;
    return `<div class="grid rows">${span.rows.map((r) => `<div class="grid-row" style="grid-template-columns:repeat(${w},1fr)">
      ${Array.from({ length: r }, () => cell(i++)).join("")}</div>`).join("")}</div>`;
  }
  return `<div class="grid" style="grid-template-columns:repeat(${span.perRow || 4},1fr)">${Array.from({ length: n }, (_, i) => cell(i)).join("")}</div>`;
}

/**
 * Light the grid at time `t`. Returns a painter: paint(starts, t, force) -> {pos, changed}.
 * It touches the DOM only when the bar or the beat changes.
 */
export function gridPainter(grid, form) {
  const cells = [...grid.querySelectorAll(".bar")];
  let last = null;
  return (starts, t, force) => {
    const pos = gridPos(starts, form, t);
    const key = pos ? `${pos.bar}:${pos.beat}` : "idle";
    if (key === last && !force) return { pos, changed: false };
    last = key;
    grid.classList.toggle("idle", !pos);
    cells.forEach((c, i) => {
      c.classList.toggle("cur", !!pos && i === pos.inChorus);
      c.classList.toggle("past", !!pos && i < pos.inChorus);
      c.querySelectorAll(".beats i").forEach((b, j) => b.classList.toggle("on", !!pos && i === pos.inChorus && j <= pos.beat));
    });
    return { pos, changed: true };
  };
}

function spanLabel(s) {
  if (s.kind === "vamp") return ["Vamp", s.mode || s.chord || s.name].filter(Boolean).join(" · ");
  if (!GRID_KINDS.includes(s.kind)) return NO_GRID[s.kind]?.[0] || s.kind;
  return [s.name, s.key].filter(Boolean).join(" · ");
}

/**
 * The form panel of one track: it shows the span that holds the playhead and swaps the grid when the span
 * changes. `el` holds `.lbl`, `.chorus-n`, `.gridbox` and `.grid-note`. onSpan(span) runs after a swap.
 * Returns {span, lines, regrid(), update(now, force)}.
 */
export function formPanel(el, spans, an, esc, onSpan = () => {}) {
  const q = (s) => el.querySelector(s);
  let grids = spanBars(spans, an.beats, an.downbeats, an.meter);
  let cur = null, paint = null;
  const gridOf = (s) => grids.find((g) => g.span === s);
  function show(s) {
    cur = s;
    q(".lbl").textContent = spanLabel(s);
    q(".gridbox").innerHTML = gridHTML(s, esc);
    paint = GRID_KINDS.includes(s.kind) ? gridPainter(q(".gridbox .grid"), s) : null;
    onSpan(s);
  }
  return {
    get span() { return cur; },
    get lines() { return chorusLines(grids); },
    get bars() { return grids.flatMap((g) => g.starts); },
    regrid() { grids = spanBars(spans, an.beats, an.downbeats, an.meter); if (cur) show(cur); },
    update(now, force) {
      const s = spanAt(spans, now);
      if (!s) return;
      if (s !== cur) { show(s); force = true; }
      if (!paint) {
        if (force) { q(".chorus-n").innerHTML = ""; q(".grid-note").textContent = ""; }
        return;
      }
      const g = gridOf(s);
      const { pos, changed } = paint(g.starts, now, force);
      if (!changed) return;
      const unit = s.kind === "vamp" ? "Phrase" : "Chorus";
      const total = s.kind === "vamp" ? 0 : choruses(g);
      q(".chorus-n").innerHTML = pos ? `${unit} <b>${pos.chorus}</b>${total ? ` of ${Math.max(total, pos.chorus)}` : ""} · bar ${pos.inChorus + 1}` : "";
      const at = g.starts[0] ?? s.anchor;
      q(".grid-note").textContent = pos || now >= (s.end ?? Infinity) ? ""
        : s === spans[0] ? `${s.before || "Before the form"}: the grid starts at ${fmt(at)}.`
        : `The grid starts at ${fmt(at)}.`;
    },
  };
}
