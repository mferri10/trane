// Canvas drawing (section strip, waveform, notes, pulse curve), scrubbing, and the form grid maths.

import { css, fmt, nearest, upperBound } from "./util.js";

export const KIND = { sax: "--k-sax", piano: "--k-piano", bass: "--k-bass", drums: "--k-drums", head: "--k-head" };
export const VIZ_H = 112;
const L = { strip: [0, 6], wave: [12, 74], curve: [84, 112] };

function sizeCanvas(cv) {
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth;
  if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(VIZ_H * dpr); }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w };
}

// opts: {an, from, to, now, sections, notes, chorusLines, activeNote}
export function drawViz(cv, o) {
  const { ctx, w } = sizeCanvas(cv);
  const span = o.to - o.from;
  const X = (t) => ((t - o.from) / span) * w;
  ctx.clearRect(0, 0, w, VIZ_H);

  // section strip
  const secs = o.sections || [];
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
  for (const t of o.chorusLines || []) { if (t > o.from && t < o.to) ctx.fillRect(Math.round(X(t)), L.wave[0], 1, L.wave[1] - L.wave[0]); }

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

  // note markers
  for (const n of o.notes || []) {
    if (n.t < o.from || n.t > o.to) continue;
    const x = X(n.t);
    ctx.fillStyle = css("--accent");
    ctx.globalAlpha = n.id === o.activeNote ? 1 : 0.6;
    ctx.beginPath(); ctx.moveTo(x, L.wave[1] - 1); ctx.lineTo(x - 5, L.wave[1] + 6); ctx.lineTo(x + 5, L.wave[1] + 6); ctx.closePath(); ctx.fill();
  }
  ctx.globalAlpha = 1;

  // steadiness curve
  const pulse = o.an.pulse, st = o.an.curveStep;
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

  // playhead
  if (o.now >= o.from && o.now <= o.to) {
    ctx.fillStyle = css("--ink");
    ctx.fillRect(Math.round(X(o.now)) - 1, 0, 2, VIZ_H);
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
      q(".chorus-n").innerHTML = pos ? `${unit} <b>${pos.chorus}</b> · bar ${pos.inChorus + 1}` : "";
      const at = g.starts[0] ?? s.anchor;
      q(".grid-note").textContent = pos || now >= (s.end ?? Infinity) ? ""
        : s === spans[0] ? `${s.before || "Before the form"}: the grid starts at ${fmt(at)}.`
        : `The grid starts at ${fmt(at)}.`;
    },
  };
}
