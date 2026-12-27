// The light strip of the record page (trane-a110): the four stems of a track as four lanes, each mirrored around its
// own line, in the four stem colours. It draws from the strips file of the record (`strips/<id>.json`, 360 points a
// lane), so a page of many tracks shows every strip at once.
// With `tempo` (the record page, trane-a125) a band of its own under the lanes, on the same time axis, holds the tempo
// as a thin line: the middle is the track's own tempo, higher is faster, a gap has no steady beat. A track with no
// steady beat says so and draws no line.
// A click plays from there. A drag moves the play head, and the release plays from there; up and down still scrolls a
// touch screen.
// A lane whose instrument does not play is a flat line. Listen blind draws one grey shape: no lanes, no numbers.
// The number of each timed note stands on the strip at its time. Numbers that would cover each other stand in rows.
// In a path the strip marks the window of the clip (`span`, trane-a111): a cyan frame, and a veil over the rest.
// The numbers are for the pointer; the list of the notes under the strip holds the same actions as buttons.

import { Component, ElementRef, computed, inject, input, output, signal, viewChild } from '@angular/core';
import { greyPath, laneShapes, markRows, tempoPath } from './pure';
import type { V2Span, V2Strip } from './types';

/** The size of a number and the distance between two rows of numbers, in px. */
const MARK = 19, ROW = 21;
/** The height of the lanes and of the tempo band, in px. */
const STRIP_H = 104, TEMPO_H = 22;
/** A pointer that moves less than this, in px, is a click. */
const DRAG = 5;

@Component({
  selector: 'app-v2-strip',
  template: `
    <div class="box" #box [style.margin-top.px]="air()" [style.height.px]="height()" (click)="at($event)"
      (pointerdown)="down($event)" (pointermove)="move($event)" (pointerup)="up($event)" (pointercancel)="cancel()">
      <svg viewBox="0 0 360 104" height="104" preserveAspectRatio="none" aria-hidden="true">
        @if (blind()) {
          <path class="grey" [attr.d]="grey()"/>
        } @else {
          @for (l of lanes(); track l.lane) {<path [attr.d]="l.d" [class.flat]="l.flat" [style.fill]="'var(' + l.color + ')'"/>}
        }
      </svg>
      @if (band()) {
        <div class="band">
          @if (curve(); as d) {<svg viewBox="0 0 360 22" height="22" preserveAspectRatio="none" aria-hidden="true"><path class="own" d="M0 11H360"/><path class="tempo" [attr.d]="d"/></svg>}
          @else if (strip()?.tempo === null) {<span class="free">No steady beat</span>}
        </div>
      }
      @if (frame(); as f) {<i class="veil" [style.width.%]="f.a"></i><i class="veil" [style.left.%]="f.b" [style.right.px]="0"></i><i class="frame" [style.left.%]="f.a" [style.width.%]="f.b - f.a"></i>}
      @if (strip() === null) {<span class="nostems">No stems for this track yet</span>}
      @if (!blind()) {
        @for (m of placed(); track m.i) {
          <span class="mk" [class.hot]="hot() === m.i" [class.up]="m.row > 0" [style.left.%]="m.x" [style.top.px]="m.top" [style.--stem.px]="m.stem"
            (mouseenter)="over.emit(m.i)" (mouseleave)="over.emit(null)" (click)="pick($event, m.i)">{{ m.i + 1 }}</span>
        }
      }
      @if (head(); as x) {<i class="head" [style.left.%]="x"></i>}
    </div>
  `,
  styles: `
    :host { display: flow-root; }
    .box { position: relative; cursor: pointer; touch-action: pan-y; background: var(--card); box-shadow: 0 0 0 1px var(--rule); -webkit-user-select: none; user-select: none; }
    svg { display: block; width: 100%; }
    .band { height: 22px; box-sizing: border-box; border-top: 1px solid var(--rule); overflow: hidden; } .band svg { margin-top: -1px; }
    .own, .tempo { fill: none; vector-effect: non-scaling-stroke; }
    .own { stroke: var(--faint); stroke-width: 1; stroke-dasharray: 2 4; } .tempo { stroke: var(--ink); stroke-width: 1.5; stroke-linejoin: round; }
    .free { display: block; padding: 0 8px; font: 400 10.5px/21px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
    .flat { opacity: .55; }
    .grey { fill: var(--faint); }
    .nostems { position: absolute; inset: 0 0 auto; height: 104px; display: grid; place-items: center; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
    .mk { position: absolute; width: 19px; height: 19px; margin-left: -9px; background: var(--ink); color: var(--paper); font: 500 11.5px/19px "Oswald", sans-serif; text-align: center; z-index: 2; }
    .mk.up { z-index: 1; }
    .mk.up::after { content: ''; position: absolute; left: 9px; top: 19px; width: 1.5px; height: var(--stem); background: var(--ink); }
    .mk.hot { background: var(--cyan); color: var(--on-cyan); z-index: 3; }
    .veil { position: absolute; top: 0; bottom: 0; left: 0; background: var(--card); opacity: .62; pointer-events: none; }
    .frame { position: absolute; top: 0; bottom: 0; box-sizing: border-box; min-width: 6px; border: 2px solid var(--ink); background: color-mix(in srgb, var(--cyan) 18%, transparent); pointer-events: none; }
    .head { position: absolute; top: 0; bottom: 0; width: 2px; margin-left: -1px; background: var(--ink); pointer-events: none; }
  `,
})
export class V2StripComponent {
  /** The lanes; null: the track has no stems; undefined: the file still loads. */
  readonly strip = input<V2Strip | null | undefined>();
  readonly duration = input.required<number>();
  /** The times of the notes, in the order of their numbers. */
  readonly marks = input<number[]>([]);
  readonly hot = input<number | null>(null);
  readonly now = input<number | null>(null);
  readonly blind = input(false);
  /** The tempo stands under the lanes. */
  readonly tempo = input(false);
  /** The window of a clip, in seconds. */
  readonly span = input<V2Span | null>(null);
  readonly seek = output<number>();
  readonly note = output<number>();
  readonly over = output<number | null>();

  private readonly box = viewChild.required<ElementRef<HTMLElement>>('box');
  private readonly width = signal(0);

  readonly lanes = computed(() => laneShapes(this.strip() ?? null, STRIP_H));
  readonly grey = computed(() => greyPath(this.strip() ?? null, STRIP_H));
  readonly band = computed(() => this.tempo() && !this.blind());
  readonly height = computed(() => STRIP_H + (this.band() ? TEMPO_H : 0));
  readonly curve = computed(() => tempoPath(this.strip()?.tempo, TEMPO_H / 2, TEMPO_H / 2 - 2));
  readonly placed = computed(() => {
    const d = this.duration() || 1, ts = this.marks(), w = this.width(), row = w ? markRows(ts, d, w, MARK + 2) : ts.map(() => 0);
    return ts.map((t, i) => ({ i, x: Math.min(100, (t / d) * 100), row: row[i], top: -10 - row[i] * ROW, stem: row[i] * ROW - 9 }));
  });
  /** The room over the strip for the rows of numbers, in px. */
  readonly air = computed(() => (this.blind() || !this.marks().length ? 0 : 10 + ROW * Math.max(...this.placed().map((m) => m.row))));
  /** Where a drag holds the play head, in seconds; null: no drag. */
  private readonly held = signal<number | null>(null);
  readonly head = computed(() => { const t = this.held() ?? this.now(), d = this.duration(); return t && d ? Math.min(100, (t / d) * 100) : null; });

  /** The window in percent of the strip. */
  readonly frame = computed(() => { const s = this.span(), d = this.duration(); return s && d ? { a: Math.max(0, (s.start / d) * 100), b: Math.min(100, (s.end / d) * 100) } : null; });

  constructor() {
    const el = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
    new ResizeObserver(() => this.width.set(el.clientWidth)).observe(el);
  }

  private timeAt(e: MouseEvent): number {
    const r = this.box().nativeElement.getBoundingClientRect();
    return Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * this.duration();
  }

  /** The pointer that may drag, and where it went down; `dragged` swallows the click that follows a drag. */
  private from: { id: number; x: number } | null = null;
  private dragged = false;

  down(e: PointerEvent): void { this.dragged = false; if (e.isPrimary && e.button === 0) this.from = { id: e.pointerId, x: e.clientX }; }
  move(e: PointerEvent): void {
    if (this.from?.id !== e.pointerId) return;
    if (this.held() === null) {
      if (Math.abs(e.clientX - this.from.x) < DRAG) return;
      this.box().nativeElement.setPointerCapture(e.pointerId);
    }
    this.held.set(this.timeAt(e));
  }
  up(e: PointerEvent): void {
    if (this.from?.id !== e.pointerId) return;
    if (this.held() !== null) { this.dragged = true; this.seek.emit(this.timeAt(e)); }
    this.cancel();
  }
  cancel(): void { this.from = null; this.held.set(null); }

  at(e: MouseEvent): void { if (!this.dragged) this.seek.emit(this.timeAt(e)); }

  pick(e: Event, i: number): void { e.stopPropagation(); if (!this.dragged) this.note.emit(i); }
}
