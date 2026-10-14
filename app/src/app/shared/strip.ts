// The listening strip: one SVG with the section strip, waveform, note markers, instrument lanes and
// the tempo lane. The track view and the pairing cards use it.
// Touch: drag to scrub, tap a note marker to jump to it, double-tap or pinch to zoom to one chorus.

import { Component, ElementRef, computed, effect, inject, input, output, signal, untracked } from '@angular/core';
import { kindVar, lanePaths, pulseGeometry, tempoCurve, tempoGeometry, vizLayout, waveColumns, wavePaths } from '../core/viz';
import type { Analysis, Evidence, Note, Section } from '../core/types';

const DOUBLE_TAP_MS = 320;
const FREE_WINDOW = 60; // s shown when the zoom lands outside a chorus

export interface Seek { t: number; commit: boolean }

@Component({
  selector: 'app-strip',
  template: `<svg [attr.viewBox]="viewBox()" [attr.height]="layout().h" width="100%" preserveAspectRatio="none">
    @if (!blind()) {
      @for (s of sectionRects(); track s.id) {<rect [attr.x]="s.x" y="0" [attr.width]="s.w" height="6" [style.fill]="s.fill" [attr.opacity]="s.on ? 1 : 0.55"/>}
      @for (x of lineXs(); track $index) {<rect class="chorus-line" [attr.x]="x" [attr.y]="layout().wave[0]" width="1" [attr.height]="layout().wave[1] - layout().wave[0]"/>}
    }
    <path class="wave" [attr.d]="wave().rest"/>
    <path class="wave played" [attr.d]="wave().played"/>
    @if (!blind()) {
      @if (noteSpanRect(); as r) {<rect class="note-span" [attr.x]="r.x" [attr.y]="r.y" [attr.width]="r.w" [attr.height]="r.h"/>}
      @for (lane of laneGeom(); track $index) {
        @for (p of lane.paths; track $index) {<path [attr.d]="p.d" [style.fill]="lane.color" [attr.opacity]="p.opacity"/>}
      }
      @for (m of markers(); track m.id) {
        <path [class]="m.cls" [attr.d]="m.d" [attr.opacity]="m.active ? 1 : 0.6"/>
      }
      @if (tempoGeom(); as tg) {
        <line class="rule dashed" x1="0" [attr.x2]="width()" [attr.y1]="tg.midY + 0.5" [attr.y2]="tg.midY + 0.5"/>
        @for (s of tg.segments; track $index) {<path class="tempo" [class.accent]="s.accent" [attr.d]="s.d"/>}
        @for (m of tg.marks; track $index) {<text class="tempo-mark" [attr.x]="m.x" [attr.y]="m.y">{{ m.label }}</text>}
      } @else if (pulseGeom(); as pg) {
        <line class="rule" x1="0" [attr.x2]="width()" [attr.y1]="pg.baseY" [attr.y2]="pg.baseY"/>
        <path class="pulse-area" [attr.d]="pg.area"/>
        <path class="pulse" [attr.d]="pg.line"/>
      }
    }
    @if (headX(); as x) {<rect class="playhead" [attr.x]="x - 1" y="0" width="2" [attr.height]="layout().h"/>}
  </svg>`,
  styles: `
    :host { display: block; position: relative; margin-top: 10px; touch-action: none; user-select: none; -webkit-user-select: none; cursor: pointer; }
    :host(.zoomed) { box-shadow: inset 0 -2px 0 var(--accent); }
    svg { display: block; width: 100%; }
    .chorus-line { fill: var(--faint); }
    .wave { fill: var(--wave); }
    .wave.played { fill: var(--wave-played); }
    .note-span { fill: var(--rule); }
    .mark { fill: var(--accent); }
    .mark.hollow { fill: var(--bg); stroke: var(--accent); stroke-width: 1.5; }
    .mark.lit { fill: var(--ink); }
    .rule { stroke: var(--rule); stroke-width: 1; }
    .rule.dashed { stroke-dasharray: 2 3; }
    .tempo { fill: none; stroke: var(--curve); stroke-width: 1.5; }
    .tempo.accent { stroke: var(--k-drums); }
    .tempo-mark { fill: var(--k-drums); font: 500 10px "Oswald", sans-serif; }
    .pulse { fill: none; stroke: var(--curve); stroke-width: 1.5; }
    .pulse-area { fill: var(--curve); opacity: .18; }
    .playhead { fill: var(--ink); }
  `,
  host: {
    class: 'viz',
    '[class.zoomed]': '!!win()',
    '(pointerdown)': 'down($event)',
    '(pointermove)': 'move($event)',
    '(pointerup)': 'up($event, true)',
    '(pointercancel)': 'up($event, false)',
    '(dblclick)': '$event.preventDefault()',
  },
})
export class ListeningStripComponent {
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  readonly an = input.required<Analysis>();
  readonly ev = input<Evidence | null>(null);
  readonly notes = input<Note[]>([]);
  readonly sections = input<Section[]>([]);
  /** Bar-1 times of every chorus. */
  readonly lines = input<number[]>([]);
  readonly now = input.required<number>();
  readonly activeNote = input<string | null | undefined>(null);
  readonly noteSpan = input<[number, number] | null>(null);
  readonly blind = input(false);
  /** A fixed window, for a clip card. It disables the zoom. */
  readonly range = input<[number, number] | null>(null);
  readonly withTempo = input(true);

  readonly seek = output<Seek>();
  readonly zoom = output<[number, number] | null>();

  readonly width = signal(0);
  readonly win = signal<[number, number] | null>(null);

  readonly lanes = computed(() => this.ev()?.lanes || null);
  readonly layout = computed(() => vizLayout({ lanes: !!this.lanes(), blind: this.blind() }));
  readonly tempo = computed(() => (this.withTempo() ? tempoCurve(this.an()) : null));
  readonly viewRange = computed<[number, number]>(() => this.range() ?? this.win() ?? [0, this.an().duration]);
  readonly viewBox = computed(() => `0 0 ${this.width()} ${this.layout().h}`);

  private X(t: number): number {
    const [from, to] = this.viewRange();
    return ((t - from) / (to - from)) * this.width();
  }

  readonly sectionRects = computed(() => {
    const [from, to] = this.viewRange(), w = this.width(), now = this.now(), secs = this.sections(), dur = this.an().duration;
    const X = (t: number) => ((t - from) / (to - from)) * w;
    return secs.map((s, i) => {
      const end = secs[i + 1]?.start ?? dur;
      const x0 = Math.max(0, X(s.start)), x1 = Math.min(w, X(end));
      return { id: s.id, x: x0, w: Math.max(1, x1 - x0 - 1.5), fill: kindVar(s.kind), on: now >= s.start && now < end, ok: x1 > x0 };
    }).filter((r) => r.ok);
  });

  readonly lineXs = computed(() => {
    const [from, to] = this.viewRange();
    return this.lines().filter((t) => t > from && t < to).map((t) => Math.round(this.X(t)));
  });

  // The columns depend on the window and the width only; the split at the playhead is per frame.
  private readonly waveCols = computed(() => {
    const [from, to] = this.viewRange(), L = this.layout();
    return waveColumns(this.an(), from, to, this.width(), (L.wave[1] - L.wave[0]) / 2);
  });
  readonly wave = computed(() => {
    const L = this.layout();
    return wavePaths(this.waveCols(), (L.wave[0] + L.wave[1]) / 2, this.X(this.now()));
  });

  // Note markers: a triangle per authored note, solid when checked, hollow when not; a small diamond per quote.
  readonly markers = computed(() => {
    const [from, to] = this.viewRange(), y = this.layout().wave[1], active = this.activeNote();
    return this.notes().filter((n) => n.t >= from && n.t <= to).map((n) => {
      const x = this.X(n.t);
      const lit = n.kind === 'literature';
      const d = lit
        ? `M${x} ${y}L${x - 3.5} ${y + 3.5}L${x} ${y + 7}L${x + 3.5} ${y + 3.5}z`
        : `M${x} ${y - 1}L${x - 5} ${y + 6}L${x + 5} ${y + 6}z`;
      return { id: n.id, d, cls: lit ? 'mark lit' : n.checked === true ? 'mark' : 'mark hollow', active: n.id === active };
    });
  });

  readonly noteSpanRect = computed(() => {
    const L = this.layout(), span = this.noteSpan();
    if (!L.lanes || !span) return null;
    const x0 = Math.max(0, this.X(span[0])), x1 = Math.min(this.width(), this.X(span[1]));
    return x1 > x0 ? { x: x0, y: L.lanes[0] - 3, w: x1 - x0, h: L.lanes[1] - L.lanes[0] + 6 } : null;
  });

  readonly laneGeom = computed(() => {
    const lanes = this.lanes(), [from, to] = this.viewRange();
    return lanes ? lanePaths(lanes, from, to, this.width(), this.layout()) : [];
  });

  readonly tempoGeom = computed(() => {
    const tc = this.tempo(), [from, to] = this.viewRange();
    return tc ? tempoGeometry(tc, from, to, this.width(), this.layout()) : null;
  });

  readonly pulseGeom = computed(() => {
    const [from, to] = this.viewRange();
    return this.tempo() ? null : pulseGeometry(this.an(), from, to, this.width(), this.layout());
  });

  readonly headX = computed(() => {
    const [from, to] = this.viewRange(), now = this.now();
    return now >= from && now <= to ? Math.round(this.X(now)) : null;
  });

  constructor() {
    const el = this.host.nativeElement;
    const ro = new ResizeObserver(() => this.width.set(el.clientWidth));
    ro.observe(el);
    // A zoomed strip follows the playhead: it moves on to the chorus that holds it.
    effect(() => {
      const w = this.win(), now = this.now();
      if (w && (now < w[0] || now >= w[1])) untracked(() => this.setWin(this.windowAt(now)));
    });
  }

  /* ---------------- zoom ---------------- */

  // The chorus that holds t, from the chorus lines. Outside a chorus (or a chorus over 2 min): a fixed window.
  private windowAt(t: number): [number, number] {
    const lines = [...this.lines()].sort((p, q) => p - q), dur = this.an().duration;
    for (let i = 0; i < lines.length - 1; i++) {
      if (lines[i] <= t && t < lines[i + 1] && lines[i + 1] - lines[i] <= 120) return [lines[i], lines[i + 1]];
    }
    const a = Math.max(0, Math.min(dur - FREE_WINDOW, t - FREE_WINDOW / 2));
    return [a, Math.min(dur, a + FREE_WINDOW)];
  }

  private setWin(w: [number, number] | null): void {
    this.win.set(w);
    this.zoom.emit(w);
  }

  zoomTo(t: number): void { if (!this.range()) this.setWin(this.windowAt(t)); }
  unzoom(): void { this.setWin(null); }

  /* ---------------- pointer ---------------- */

  private readonly pts = new Map<number, { x: number; y: number }>();
  private scrubbing = false;
  private pinch: { d: number; done: boolean } | null = null;
  private lastTap = { t: 0, x: -99 };

  private timeAt(x: number): number {
    const r = this.host.nativeElement.getBoundingClientRect(), [a, b] = this.viewRange();
    return a + Math.min(1, Math.max(0, (x - r.left) / r.width)) * (b - a);
  }

  // Marker hit test: a tap in the marker row within 10 px of a note.
  private markerAt(e: PointerEvent): Note | null {
    if (this.blind()) return null;
    const r = this.host.nativeElement.getBoundingClientRect(), L = this.layout();
    const y = e.clientY - r.top;
    if (y < L.wave[1] - 4 || y > L.wave[1] + 12) return null;
    const [a, b] = this.viewRange(), X = (t: number) => r.left + ((t - a) / (b - a)) * r.width;
    let best: Note | null = null, bd = 10;
    for (const n of this.notes()) { const d = Math.abs(X(n.t) - e.clientX); if (d < bd) { bd = d; best = n; } }
    return best;
  }

  private dist(): number { const [p, q] = [...this.pts.values()]; return Math.hypot(p.x - q.x, p.y - q.y); }

  down(e: PointerEvent): void {
    this.host.nativeElement.setPointerCapture(e.pointerId);
    this.pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (this.pts.size === 2) {
      // a second finger: a pinch, not a scrub
      this.scrubbing = false;
      this.pinch = { d: this.dist(), done: false };
      return;
    }
    const now = performance.now();
    if (!this.range() && now - this.lastTap.t < DOUBLE_TAP_MS && Math.abs(e.clientX - this.lastTap.x) < 30) {
      this.lastTap = { t: 0, x: -99 };
      this.scrubbing = false;
      this.win() ? this.unzoom() : this.zoomTo(this.timeAt(e.clientX));
      return;
    }
    this.lastTap = { t: now, x: e.clientX };
    const n = this.markerAt(e);
    if (n) { this.seek.emit({ t: n.t, commit: true }); return; }
    this.scrubbing = true;
    this.seek.emit({ t: this.timeAt(e.clientX), commit: false });
  }

  move(e: PointerEvent): void {
    if (!this.pts.has(e.pointerId)) return;
    this.pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (this.pinch && this.pts.size === 2 && !this.pinch.done) {
      const k = this.dist() / this.pinch.d;
      if (k > 1.25 && !this.win()) { this.pinch.done = true; const [p, q] = [...this.pts.values()]; this.zoomTo(this.timeAt((p.x + q.x) / 2)); }
      if (k < 0.8 && this.win()) { this.pinch.done = true; this.unzoom(); }
      return;
    }
    if (this.scrubbing) this.seek.emit({ t: this.timeAt(e.clientX), commit: false });
  }

  up(e: PointerEvent, commit: boolean): void {
    if (!this.pts.has(e.pointerId)) return;
    this.pts.delete(e.pointerId);
    if (this.pts.size === 0) this.pinch = null;
    if (this.scrubbing) { this.scrubbing = false; this.seek.emit({ t: this.timeAt(e.clientX), commit }); }
  }
}
