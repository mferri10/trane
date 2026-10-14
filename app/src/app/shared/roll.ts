// The note lane: a scrolling piano roll of the solo line. Time runs left to right past a fixed playhead,
// pitch runs bottom to top. Dataset notes (hand transcriptions) are solid. Machine notes are pale: about two
// in five are wrong. A note in the content can mark a motif; its ranges are lit behind the notes.
// Drag to scrub.

import { Component, ElementRef, computed, inject, input, output, signal } from '@angular/core';
import { ROLL_GUTTER, ROLL_H, ROLL_HEAD, ROLL_WINDOW, motifAt, pitchName, pitchRange, type Motif } from '../core/roll';
import { upperBound } from '../core/util';
import type { NoteLane } from '../core/types';
import type { Seek } from './strip';

@Component({
  selector: 'app-roll',
  template: `<svg [attr.viewBox]="viewBox()" [attr.height]="H" width="100%" preserveAspectRatio="none">
    @if (!blind()) {
      @for (s of solos(); track $index) {<rect class="solo" [attr.x]="s.x" y="0" [attr.width]="s.w" [attr.height]="H"/>}
      @for (m of motifRects(); track $index) {
        <rect class="motif" [attr.x]="m.x" y="0" [attr.width]="m.w" [attr.height]="H" [attr.opacity]="m.opacity"/>
        @if (m.label) {<text class="motif-label" [attr.x]="m.x + 3" y="11">{{ m.label }}</text>}
      }
      @for (o of octaves(); track o.p) {
        <rect class="rule" [attr.x]="G" [attr.y]="o.y" [attr.width]="pw()" height="1"/>
        <text class="octave" x="2" [attr.y]="o.ty">{{ o.name }}</text>
      }
      @for (b of barLines(); track $index) {<rect [class]="b.chorus ? 'bar chorus' : 'bar'" [attr.x]="b.x" y="0" width="1" [attr.height]="H"/>}
      @for (n of visibleNotes(); track $index) {
        <rect [class]="n.sounding ? 'note sounding' : 'note'" [attr.x]="n.x" [attr.y]="n.y" [attr.width]="n.w" [attr.height]="n.h" [attr.opacity]="n.opacity"/>
      }
      <rect class="playhead" [attr.x]="headX() - 1" y="0" width="2" [attr.height]="H"/>
    }
  </svg>`,
  styles: `
    :host { display: block; position: relative; margin-top: 12px; touch-action: none; user-select: none; -webkit-user-select: none; cursor: grab; border-top: 1px solid var(--rule); border-bottom: 1px solid var(--rule); }
    svg { display: block; width: 100%; }
    .solo { fill: var(--surface); }
    .motif { fill: var(--accent); }
    .motif-label { fill: var(--accent); font: 600 10px "Oswald", sans-serif; }
    .rule { fill: var(--rule); }
    .octave { fill: var(--muted); font: 400 9.5px "Oswald", sans-serif; }
    .bar { fill: var(--rule); }
    .bar.chorus { fill: var(--faint); }
    .note { fill: var(--k-sax); }
    .note.sounding { fill: var(--ink); }
    .playhead { fill: var(--ink); }
  `,
  host: {
    class: 'roll',
    '(pointerdown)': 'down($event)',
    '(pointermove)': 'move($event)',
    '(pointerup)': 'end($event)',
    '(pointercancel)': 'end($event)',
  },
})
export class NoteRollComponent {
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly H = ROLL_H;
  readonly G = ROLL_GUTTER;

  readonly lane = input.required<NoteLane>();
  readonly motifs = input<Motif[]>([]);
  /** Bar-start times, and the bar-1 times of every chorus. */
  readonly bars = input<number[]>([]);
  readonly lines = input<number[]>([]);
  readonly now = input.required<number>();
  readonly activeNote = input<string | null | undefined>(null);
  readonly blind = input(false);
  readonly seek = output<Seek>();

  readonly width = signal(0);
  readonly viewBox = computed(() => `0 0 ${this.width()} ${ROLL_H}`);
  private readonly pitches = computed(() => pitchRange(this.lane().items));
  private readonly rowH = computed(() => { const [lo, hi] = this.pitches(); return ROLL_H / (hi - lo + 1); });
  private readonly from = computed(() => this.now() - ROLL_WINDOW * ROLL_HEAD);
  readonly pw = computed(() => Math.max(0, this.width() - ROLL_GUTTER));
  readonly headX = computed(() => Math.round(ROLL_GUTTER + ROLL_HEAD * this.pw()));

  private X(t: number): number { return ROLL_GUTTER + ((t - this.from()) / ROLL_WINDOW) * this.pw(); }
  private Y(p: number): number { return ROLL_H - (p - this.pitches()[0] + 1) * this.rowH(); }

  private clipX(a: number, b: number): { x: number; w: number } | null {
    const x0 = Math.max(ROLL_GUTTER, this.X(a)), x1 = Math.min(this.width(), this.X(b));
    return x1 > x0 ? { x: x0, w: x1 - x0 } : null;
  }

  // dataset solos: a faint ground, so the switch from machine to hand transcription shows
  readonly solos = computed(() => this.lane().solos.map((s) => this.clipX(s.start, s.end)).filter((r): r is { x: number; w: number } => !!r));

  // motifs: every range of every motif faint, the current motif's ranges stronger
  readonly hit = computed(() => motifAt(this.motifs(), this.now(), this.activeNote()));
  readonly motifRects = computed(() => {
    const hit = this.hit();
    return this.motifs().flatMap((m) => m.ranges.map(([a, b], i) => {
      const r = this.clipX(a, b);
      if (!r) return null;
      const cur = hit?.m === m;
      return { ...r, opacity: cur ? (hit!.i === i ? 0.3 : 0.16) : 0.07, label: cur ? (i === 0 ? 'M' : String(i)) : '' };
    })).filter((r): r is NonNullable<typeof r> => !!r);
  });

  // octave rows and labels (concert pitch)
  readonly octaves = computed(() => {
    const [lo, hi] = this.pitches(), rowH = this.rowH(), out: { p: number; y: number; ty: number; name: string }[] = [];
    for (let p = lo; p <= hi; p++) {
      if (p % 12) continue;
      const y = Math.round(this.Y(p) + rowH);
      out.push({ p, y, ty: Math.min(ROLL_H - 2, y + 3), name: pitchName(p) });
    }
    return out;
  });

  // bar lines; chorus lines darker
  readonly barLines = computed(() => {
    const from = this.from(), to = from + ROLL_WINDOW, bars = this.bars();
    const chorus = new Set(this.lines().map((t) => t.toFixed(2)));
    const out: { x: number; chorus: boolean }[] = [];
    for (let i = Math.max(0, upperBound(bars, from) - 1); i < bars.length && bars[i] <= to; i++) {
      if (bars[i] < from) continue;
      out.push({ x: Math.round(this.X(bars[i])), chorus: chorus.has(bars[i].toFixed(2)) });
    }
    return out;
  });

  readonly visibleNotes = computed(() => {
    const from = this.from(), to = from + ROLL_WINDOW, now = this.now(), [lo, hi] = this.pitches(), rowH = this.rowH();
    const out: { x: number; y: number; w: number; h: number; sounding: boolean; opacity: number }[] = [];
    for (const [t, d, p, ds] of this.lane().items) {
      if (t + d < from) continue;
      if (t > to) break;
      if (p < lo || p > hi) continue;
      const x0 = Math.max(ROLL_GUTTER, this.X(t)), x1 = this.X(t + d);
      if (x1 <= x0) continue;
      const sounding = t <= now && now < t + d;
      out.push({ x: x0, y: this.Y(p) + 0.5, w: Math.max(2, x1 - x0 - 1), h: Math.max(2, rowH - 1), sounding, opacity: (ds ? 1 : 0.4) * (t + d < now && !sounding ? 0.7 : 1) });
    }
    return out;
  });

  constructor() {
    const el = this.host.nativeElement;
    new ResizeObserver(() => this.width.set(el.clientWidth)).observe(el);
  }

  /* ---------------- drag: the tape moves under the finger ---------------- */

  private drag: { x: number; t: number } | null = null;
  private spp(): number { return ROLL_WINDOW / Math.max(1, this.pw()); }

  down(e: PointerEvent): void { this.host.nativeElement.setPointerCapture(e.pointerId); this.drag = { x: e.clientX, t: this.now() }; }
  move(e: PointerEvent): void { if (this.drag) this.seek.emit({ t: this.drag.t - (e.clientX - this.drag.x) * this.spp(), commit: false }); }
  end(e: PointerEvent): void {
    if (!this.drag) return;
    this.seek.emit({ t: this.drag.t - (e.clientX - this.drag.x) * this.spp(), commit: true });
    this.drag = null;
  }
}
