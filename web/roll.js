// The note lane: a scrolling piano roll of the solo line. Time runs left to right past a fixed playhead,
// pitch runs bottom to top. Dataset notes (hand transcriptions) are solid. Machine notes are pale: about two
// in five are wrong. A note in the content can mark a motif; its ranges are lit behind the notes.
// Drag to scrub.

import { css } from "./util.js";
import { sizeCanvas } from "./viz.js";

export const ROLL_H = 120;
const WINDOW = 10; // seconds on screen
const HEAD = 0.35; // playhead position, as a share of the width
const GUTTER = 26; // px for the octave labels
const NAMES = ["C", "D♭", "D", "E♭", "E", "F", "G♭", "G", "A♭", "A", "B♭", "B"];
export const pitchName = (p) => `${NAMES[p % 12]}${Math.floor(p / 12) - 1}`;

/** The pitch rows to show: the middle 96 % of the notes, at least two octaves. */
export function pitchRange(items) {
  const ps = items.map((n) => n[2]).sort((a, b) => a - b);
  if (!ps.length) return [55, 79];
  let lo = ps[Math.floor(ps.length * 0.02)] - 2, hi = ps[Math.ceil(ps.length * 0.98) - 1] + 2;
  while (hi - lo < 24) { lo--; hi++; }
  return [lo, hi];
}

/** The motifs marked in the notes: [{note, label, ranges}]. */
export const motifsOf = (notes) => notes.filter((n) => n.motif?.ranges?.length).map((n) => ({ note: n.id, label: n.motif.label, ranges: n.motif.ranges }));

/** Where `now` sits among the motifs: the motif that holds it, else the active note's motif. */
export function motifAt(motifs, now, activeNote) {
  for (const m of motifs) {
    const i = m.ranges.findIndex(([a, b]) => a <= now && now < b);
    if (i >= 0) return { m, i };
  }
  const m = motifs.find((x) => x.note === activeNote);
  return m ? { m, i: -1 } : null;
}

/** What the caption says about a motif position. */
export function motifLine(hit) {
  if (!hit) return "";
  const { m, i } = hit, n = m.ranges.length - 1;
  if (i === 0) return `${m.label} · first statement`;
  if (i > 0) return n === 1 ? `${m.label} · the return` : `${m.label} · return ${i} of ${n}`;
  return `${m.label} · ${n} return${n === 1 ? "" : "s"} marked`;
}

/**
 * el: a `.roll` element that holds one canvas.
 * o: {lane: evidence notes block, motifs, bars(): bar-start times, lines(): chorus-line times, seek(time, commit)}
 * Returns {draw(now, {activeNote, blind}) → motif hit, sourceAt(now) → "dataset" | "machine" | null}.
 */
export function noteRoll(el, o) {
  const cv = el.querySelector("canvas");
  const items = o.lane.items, [lo, hi] = pitchRange(items);
  let last = 0;

  // drag: the tape moves under the finger
  let drag = null;
  const spp = () => WINDOW / Math.max(1, el.clientWidth - GUTTER);
  el.addEventListener("pointerdown", (e) => { el.setPointerCapture(e.pointerId); drag = { x: e.clientX, t: last }; });
  el.addEventListener("pointermove", (e) => { if (drag) o.seek(drag.t - (e.clientX - drag.x) * spp(), false); });
  const end = (e) => { if (!drag) return; o.seek(drag.t - (e.clientX - drag.x) * spp(), true); drag = null; };
  el.addEventListener("pointerup", end);
  el.addEventListener("pointercancel", end);

  const sourceAt = (now) => {
    if (o.lane.solos.some((s) => s.start <= now && now < s.end)) return "dataset";
    return o.lane.machine ? "machine" : null;
  };

  function draw(now, { activeNote, blind } = {}) {
    last = now;
    if (blind) return null;
    const { ctx, w } = sizeCanvas(cv, ROLL_H);
    const h = ROLL_H, pw = w - GUTTER;
    const from = now - WINDOW * HEAD, to = from + WINDOW;
    const X = (t) => GUTTER + ((t - from) / WINDOW) * pw;
    const rowH = h / (hi - lo + 1);
    const Y = (p) => h - (p - lo + 1) * rowH;
    ctx.clearRect(0, 0, w, h);

    // dataset solos: a faint ground, so the switch from machine to hand transcription shows
    ctx.fillStyle = css("--surface");
    for (const s of o.lane.solos) { const x0 = Math.max(GUTTER, X(s.start)), x1 = Math.min(w, X(s.end)); if (x1 > x0) ctx.fillRect(x0, 0, x1 - x0, h); }

    // motifs: every range of every motif faint, the current motif's ranges stronger
    const hit = motifAt(o.motifs, now, activeNote);
    const accent = css("--accent");
    ctx.fillStyle = accent;
    for (const m of o.motifs) {
      m.ranges.forEach(([a, b], i) => {
        const x0 = Math.max(GUTTER, X(a)), x1 = Math.min(w, X(b));
        if (x1 <= x0) return;
        const cur = hit?.m === m;
        ctx.globalAlpha = cur ? (hit.i === i ? 0.3 : 0.16) : 0.07;
        ctx.fillRect(x0, 0, x1 - x0, h);
        if (cur) { ctx.globalAlpha = 1; ctx.font = "600 10px Oswald, sans-serif"; ctx.fillText(i === 0 ? "M" : String(i), x0 + 3, 11); ctx.globalAlpha = 0.16; }
      });
    }
    ctx.globalAlpha = 1;

    // octave rows and labels (concert pitch)
    ctx.font = "400 9.5px Oswald, sans-serif";
    for (let p = lo; p <= hi; p++) {
      if (p % 12) continue;
      const y = Math.round(Y(p) + rowH);
      ctx.fillStyle = css("--rule"); ctx.fillRect(GUTTER, y, pw, 1);
      ctx.fillStyle = css("--muted"); ctx.fillText(pitchName(p), 2, Math.min(h - 2, y + 3));
    }

    // bar lines; chorus lines darker
    const lines = new Set((o.lines?.() || []).map((t) => t.toFixed(2)));
    for (const t of o.bars?.() || []) {
      if (t < from || t > to) continue;
      ctx.fillStyle = css(lines.has(t.toFixed(2)) ? "--faint" : "--rule");
      ctx.fillRect(Math.round(X(t)), 0, 1, h);
    }

    // notes
    const sax = css("--k-sax"), ink = css("--ink");
    for (const [t, d, p, ds] of items) {
      if (t + d < from) continue;
      if (t > to) break;
      if (p < lo || p > hi) continue;
      const x0 = Math.max(GUTTER, X(t)), x1 = X(t + d);
      if (x1 <= x0) continue;
      const sounding = t <= now && now < t + d;
      ctx.globalAlpha = (ds ? 1 : 0.4) * (t + d < now && !sounding ? 0.7 : 1);
      ctx.fillStyle = sounding ? ink : sax;
      ctx.fillRect(x0, Y(p) + 0.5, Math.max(2, x1 - x0 - 1), Math.max(2, rowH - 1));
    }
    ctx.globalAlpha = 1;

    // playhead
    ctx.fillStyle = ink;
    ctx.fillRect(Math.round(X(now)) - 1, 0, 2, h);
    return hit;
  }

  return { draw, sourceAt };
}
