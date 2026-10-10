// The listening strip: one canvas with the section strip, waveform, note markers, instrument lanes and
// the tempo lane. The track view and the stop's featured track both use it.
// Touch: drag to scrub, tap a note marker to jump to it, double-tap or pinch to zoom to one chorus.

import { drawViz, tempoCurve, vizLayout } from "./viz.js";

const DOUBLE_TAP_MS = 320;
const FREE_WINDOW = 60; // s shown when the zoom lands outside a chorus

/**
 * el: a `.viz` element that holds one canvas.
 * o: {an, ev, notes, sections, lines(): bar-1 times, seek(time, commit), onZoom(window|null)}
 * Returns {draw(now, {activeNote, noteSpan, blind}), zoomTo(t), unzoom(), window}.
 */
export function listeningStrip(el, o) {
  const cv = el.querySelector("canvas");
  const an = o.an, lanes = o.ev?.lanes || null;
  const tempo = tempoCurve(an);
  let win = null, last = { now: 0, blind: false };

  const range = () => win || [0, an.duration];
  const timeAt = (x) => { const r = el.getBoundingClientRect(), [a, b] = range(); return a + Math.min(1, Math.max(0, (x - r.left) / r.width)) * (b - a); };

  // The chorus that holds t, from the chorus lines. Outside a chorus (or a chorus over 2 min): a fixed window.
  function windowAt(t) {
    const lines = (o.lines?.() || []).slice().sort((p, q) => p - q);
    for (let i = 0; i < lines.length - 1; i++) {
      if (lines[i] <= t && t < lines[i + 1] && lines[i + 1] - lines[i] <= 120) return [lines[i], lines[i + 1]];
    }
    const a = Math.max(0, Math.min(an.duration - FREE_WINDOW, t - FREE_WINDOW / 2));
    return [a, Math.min(an.duration, a + FREE_WINDOW)];
  }
  function setWin(w) {
    win = w;
    el.classList.toggle("zoomed", !!w);
    o.onZoom?.(w);
    redraw();
  }
  const zoomTo = (t) => setWin(windowAt(t));
  const unzoom = () => setWin(null);

  // Marker hit test: a tap in the marker row within 10 px of a note.
  function markerAt(e) {
    const r = el.getBoundingClientRect(), L = vizLayout({ lanes, blind: last.blind });
    if (last.blind) return null;
    const y = e.clientY - r.top;
    if (y < L.wave[1] - 4 || y > L.wave[1] + 12) return null;
    const [a, b] = range(), X = (t) => r.left + ((t - a) / (b - a)) * r.width;
    let best = null, bd = 10;
    for (const n of o.notes || []) { const d = Math.abs(X(n.t) - e.clientX); if (d < bd) { bd = d; best = n; } }
    return best;
  }

  const pts = new Map();
  let scrubbing = false, pinch = null, lastTap = { t: 0, x: -99 };
  const dist = () => { const [p, q] = [...pts.values()]; return Math.hypot(p.x - q.x, p.y - q.y); };
  el.addEventListener("pointerdown", (e) => {
    el.setPointerCapture(e.pointerId);
    pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pts.size === 2) {
      // a second finger: a pinch, not a scrub
      scrubbing = false;
      pinch = { d: dist(), done: false };
      return;
    }
    const now = performance.now();
    if (now - lastTap.t < DOUBLE_TAP_MS && Math.abs(e.clientX - lastTap.x) < 30) {
      lastTap = { t: 0, x: -99 };
      scrubbing = false;
      win ? unzoom() : zoomTo(timeAt(e.clientX));
      return;
    }
    lastTap = { t: now, x: e.clientX };
    const n = markerAt(e);
    if (n) { o.seek(n.t, true); return; }
    scrubbing = true;
    o.seek(timeAt(e.clientX), false);
  });
  el.addEventListener("pointermove", (e) => {
    if (!pts.has(e.pointerId)) return;
    pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pinch && pts.size === 2 && !pinch.done) {
      const k = dist() / pinch.d;
      if (k > 1.25 && !win) { pinch.done = true; const [p, q] = [...pts.values()]; zoomTo(timeAt((p.x + q.x) / 2)); }
      if (k < 0.8 && win) { pinch.done = true; unzoom(); }
      return;
    }
    if (scrubbing) o.seek(timeAt(e.clientX), false);
  });
  const up = (e, commit) => {
    if (!pts.has(e.pointerId)) return;
    pts.delete(e.pointerId);
    if (pts.size === 0) pinch = null;
    if (scrubbing) { scrubbing = false; o.seek(timeAt(e.clientX), commit); }
  };
  el.addEventListener("pointerup", (e) => up(e, true));
  el.addEventListener("pointercancel", (e) => up(e, false));
  // The browser would zoom the page on a double-tap.
  el.addEventListener("dblclick", (e) => e.preventDefault());

  let extra = {};
  function redraw() {
    const now = last.now;
    // A zoomed strip follows the playhead: it moves on to the chorus that holds it.
    if (win && (now < win[0] || now >= win[1])) { win = windowAt(now); o.onZoom?.(win); }
    const [from, to] = range();
    drawViz(cv, { an, from, to, now, sections: o.sections, notes: o.notes, chorusLines: o.lines?.(), lanes, tempo, ...extra, blind: last.blind });
  }
  return {
    draw(now, x = {}) { last = { now, blind: !!x.blind }; extra = x; redraw(); },
    zoomTo, unzoom,
    get window() { return win; },
    get hasLanes() { return !!lanes; },
    get tempo() { return tempo; },
  };
}
