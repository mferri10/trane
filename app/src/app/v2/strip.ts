// The light strip of the record page (trane-a110): the four stems of a track as four lanes, each mirrored around its
// own line, in the four stem colours. It draws from the strips file of the record (`strips/<id>.json`, 360 points a
// lane), so a page of many tracks shows every strip at once. The full strip with the tempo curve and the zoom is
// `shared/strip.ts`; it opens under "Detail".
// A lane whose instrument does not play is a flat line. Listen blind draws one grey shape: no lanes, no numbers.
// The number of each timed note stands on the strip at its time. Numbers that would cover each other stand in rows.
// In a path the strip marks the window of the clip (`span`, trane-a111): a cyan frame, and a veil over the rest.
// The numbers are for the pointer; the list of the notes under the strip holds the same actions as buttons.

import { Component, ElementRef, computed, inject, input, output, signal, viewChild } from '@angular/core';
import { greyPath, laneShapes, markRows } from './pure';
import type { V2Span, V2Strip } from './types';

/** The size of a number and the distance between two rows of numbers, in px. */
const MARK = 19, ROW = 21;
/** The height of the strip, in px. */
export const STRIP_H = 104;

@Component({
  selector: 'app-v2-strip',
  template: `
    <div class="box" #box [style.margin-top.px]="air()" (click)="at($event)">
      <svg viewBox="0 0 360 104" height="104" preserveAspectRatio="none" aria-hidden="true">
        @if (blind()) {
          <path class="grey" [attr.d]="grey()"/>
        } @else {
          @for (l of lanes(); track l.lane) {<path [attr.d]="l.d" [class.flat]="l.flat" [style.fill]="'var(' + l.color + ')'"/>}
        }
      </svg>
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
    :host { display: block; }
    .box { position: relative; height: 104px; cursor: pointer; background: var(--card); box-shadow: 0 0 0 1px var(--rule); -webkit-user-select: none; user-select: none; }
    svg { display: block; width: 100%; height: 104px; }
    .flat { opacity: .55; }
    .grey { fill: var(--faint); }
    .nostems { position: absolute; inset: 0; display: grid; place-items: center; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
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
  /** The window of a clip, in seconds. */
  readonly span = input<V2Span | null>(null);
  readonly seek = output<number>();
  readonly note = output<number>();
  readonly over = output<number | null>();

  private readonly box = viewChild.required<ElementRef<HTMLElement>>('box');
  private readonly width = signal(0);

  readonly lanes = computed(() => laneShapes(this.strip() ?? null, STRIP_H));
  readonly grey = computed(() => greyPath(this.strip() ?? null, STRIP_H));
  readonly placed = computed(() => {
    const d = this.duration() || 1, ts = this.marks(), w = this.width(), row = w ? markRows(ts, d, w, MARK + 2) : ts.map(() => 0);
    return ts.map((t, i) => ({ i, x: Math.min(100, (t / d) * 100), row: row[i], top: -10 - row[i] * ROW, stem: row[i] * ROW - 9 }));
  });
  /** The room over the strip for the rows of numbers, in px. */
  readonly air = computed(() => (this.blind() || !this.marks().length ? 0 : 10 + ROW * Math.max(...this.placed().map((m) => m.row))));
  readonly head = computed(() => { const t = this.now(), d = this.duration(); return t && d ? Math.min(100, (t / d) * 100) : null; });

  /** The window in percent of the strip. */
  readonly frame = computed(() => { const s = this.span(), d = this.duration(); return s && d ? { a: Math.max(0, (s.start / d) * 100), b: Math.min(100, (s.end / d) * 100) } : null; });

  constructor() {
    const el = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
    new ResizeObserver(() => this.width.set(el.clientWidth)).observe(el);
  }

  at(e: MouseEvent): void {
    const r = this.box().nativeElement.getBoundingClientRect();
    this.seek.emit(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * this.duration());
  }

  pick(e: Event, i: number): void { e.stopPropagation(); this.note.emit(i); }
}
