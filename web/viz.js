// Canvas drawing (section strip, waveform, notes, pulse curve), scrubbing, and the form grid maths.

import { css, nearest, upperBound } from "./util.js";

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

export function gridPos(starts, form, t) {
  if (t < starts[0]) return null;
  const i = upperBound(starts, t) - 1;
  const len = (starts[i + 1] ?? starts[i] + (starts[i] - (starts[i - 1] ?? starts[i] - 2))) - starts[i];
  const frac = Math.min(0.999, Math.max(0, (t - starts[i]) / len));
  return { bar: i, chorus: Math.floor(i / form.bars) + 1, inChorus: i % form.bars, beat: Math.floor(frac * 4) };
}

/** The chorus grid: one square per bar, four beat dots each. The 12-bar blues marks bars 5 and 9. */
export function gridHTML(form, esc) {
  return `<div class="grid" style="grid-template-columns:repeat(${form.perRow || 4},1fr)">
    ${Array.from({ length: form.bars }, (_, i) => `<div class="bar${form.bars === 12 && (i === 4 || i === 8) ? " landmark" : ""}">
      <span class="bn">${i + 1}</span>${form.chords ? `<span class="ch">${esc(form.chords[i])}</span>` : ""}
      <span class="beats"><i></i><i></i><i></i><i></i></span></div>`).join("")}
  </div>`;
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
