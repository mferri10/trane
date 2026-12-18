// The map of the records (trane-a98; docs/ux-map.md, "The home screen"). A point is a record, at the place that
// code computed at build time (`map.json`, `trane/v2/layout.py`): near means connected, and no axis means anything.
// A line is one of the best connections of a record (`mapLines`); it wears `--alike` or `--apart`, the two colours
// of the connection figure, and a connection that is both draws both. Two records of one leader that are only alike
// get one thin grey line. A layer shows the lines of that layer only; the points never move.
// With a mouse, a pointer on a point shows its name and all its connections, and a click opens the record. With a
// finger, the first tap shows them and the second tap, or a tap on the card, opens the record. Every point is a
// link, so the keyboard walks the map too. The legend and the zoom buttons stand in one row above the map, so a button
// never covers a point. The buttons, a pinch, or ctrl and the wheel zoom; zoomed in, every point
// shows its name. The map shows; it does not push: no "next", no listened marks (charter rule 11).

import { Component, ElementRef, afterNextRender, computed, inject, input, signal, viewChild, OnDestroy } from '@angular/core';
import { CoverDirective } from '../shared/cover';
import { WHOLE, fitMap, linesOf, mapCounts, mapLines, placeLabels, pointSize, zoomMap } from './pure';
import type { MapLayer, MapLine, MapView } from './pure';
import type { V2MapLine, V2MapPoint, V2RecordLine } from './types';

interface Seg { key: string; x1: number; y1: number; x2: number; y2: number; kind: 'alike' | 'apart' | 'obvious'; w: number; o: number }

/** Under this width the box is tall and the map is turned. */
const NARROW = 560;
/** From this zoom every point shows its name. */
const NAMES = 1.9;

@Component({
  selector: 'app-v2-map',
  imports: [CoverDirective],
  template: `
    <div class="top">
      <p class="legend" aria-label="What a line means">
        <span class="al"><i></i>Alike</span><span class="op"><i></i>Apart</span><span class="bo"><i></i>Alike and apart</span><span class="sl"><i></i>One leader</span>
      </p>
      <div class="zoom">
        <button type="button" aria-label="Zoom in" (click)="step(1.6)">+</button>
        <button type="button" aria-label="Zoom out" [disabled]="view().zoom <= 1" (click)="step(1 / 1.6)">−</button>
        <button type="button" aria-label="The whole map" title="The whole map" [disabled]="view().zoom <= 1" (click)="view.set(whole)">◻</button>
      </div>
    </div>
    <nav class="map" #box aria-label="The map of the records" [class.zoomed]="view().zoom > 1" [style.height.px]="g().h"
         (pointerdown)="down($event)" (pointermove)="move($event)" (pointerup)="up($event)" (pointercancel)="up($event)" (pointerleave)="up($event)"
         (wheel)="wheel($event)" (click)="ground($event)" (keydown.escape)="clear()">
      <svg aria-hidden="true">
        @for (s of g().segs; track s.key) {
          <line [attr.x1]="s.x1" [attr.y1]="s.y1" [attr.x2]="s.x2" [attr.y2]="s.y2" [attr.class]="s.kind" [attr.stroke-width]="s.w" [attr.stroke-opacity]="s.o" stroke-linecap="round"/>
        }
      </svg>
      @for (p of g().pts; track p.id) {
        <a class="pt" [href]="'#/v2/record/' + p.id" [class.sel]="p.sel" [class.hit]="p.hit" [class.dim]="p.dim" draggable="false"
           [style.left.px]="p.x" [style.top.px]="p.y" [style.width.px]="p.r" [style.height.px]="p.r" [attr.aria-label]="p.label"
           (pointerenter)="over($event, p.id)" (pointerleave)="out($event)" (focus)="focus(p.id)" (click)="tap($event, p.id)">
          <img [appCover]="p.id" [size]="48" alt="" draggable="false">
        </a>
      }
      @for (l of g().labels; track l.id) {<span class="lbl" [class.me]="l.me" [style.left.px]="l.x" [style.top.px]="l.y">{{ l.text }}</span>}
    </nav>
    @if (card(); as c) {
      <a class="card" [href]="'#/v2/record/' + c.id">
        <img [appCover]="c.id" [size]="56" alt="">
        <span>
          <b>{{ c.title }}</b>
          <span class="sub">{{ c.artist }} · <span class="num">{{ c.year }}</span></span>
          <span class="cnt">
            @if (c.alike + c.apart + c.same === 0) {No connection yet} @else {
              @if (c.alike) {<span class="al">{{ c.alike }} alike</span>}
              @if (c.apart) {<span class="op">{{ c.apart }} apart</span>}
              @if (c.same) {<span>{{ c.same }} more by the leader</span>}
            }
          </span>
          <span class="open">Open the record →</span>
        </span>
      </a>
    }
    @if (view().zoom > 1) {<p class="hint">Drag to move. ◻ shows the whole map.</p>}
  `,
  styles: `
    :host { display: block; position: relative; container-type: inline-size; }
    .map { display: block; position: relative; background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; overflow: hidden; user-select: none; -webkit-user-select: none; touch-action: pan-y; }
    .map.zoomed { touch-action: none; cursor: grab; }
    svg { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
    line.alike { stroke: var(--alike); } line.apart { stroke: var(--apart); } line.obvious { stroke: var(--faint); }
    .pt { position: absolute; display: block; border: 1px solid var(--ink); border-radius: 3px; background: var(--rule); transform: translate(-50%, -50%); transition: opacity .15s; overflow: hidden; -webkit-touch-callout: none; }
    .pt img { display: block; width: 100%; height: 100%; object-fit: cover; pointer-events: none; }
    .pt.dim { opacity: .22; }
    .pt.hit { outline: 2px solid var(--ink); outline-offset: 2px; z-index: 4; }
    .pt.sel { outline: 3px solid var(--accent); outline-offset: 1px; z-index: 5; }
    .pt:focus-visible { outline: 3px solid var(--accent); outline-offset: 1px; z-index: 5; }
    .lbl { position: absolute; transform: translate(-50%, 0); font: 500 10.5px/1.15 "Oswald", sans-serif; letter-spacing: .06em; text-transform: uppercase; text-align: center; max-width: 120px; pointer-events: none; z-index: 6; padding: 1px 4px; border-radius: 2px; background: color-mix(in srgb, var(--surface) 86%, transparent); }
    .lbl.me { font-weight: 600; font-size: 12px; z-index: 7; }
    .top { display: flex; align-items: center; gap: 12px; margin: 0 0 6px; }
    .legend { flex: 1; display: flex; flex-wrap: wrap; gap: 4px 16px; font: 400 11px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); margin: 0; }
    .legend i { display: inline-block; width: 22px; height: 0; border-top: 2.5px solid; vertical-align: middle; margin-right: 6px; }
    .legend .al i { border-color: var(--alike); } .legend .op i { border-color: var(--apart); }
    .legend .bo i { border-top: 2.5px solid var(--alike); border-bottom: 2.5px solid var(--apart); height: 3px; }
    .legend .sl i { border-color: var(--faint); border-top-width: 1.5px; }
    .zoom { display: flex; gap: 4px; flex: none; }
    .zoom button { width: 36px; height: 36px; border-radius: 50%; border: 1px solid var(--rule); background: var(--surface); color: var(--ink); cursor: pointer; font: 500 16px "Oswald", sans-serif; }
    .zoom button:disabled { color: var(--faint); cursor: default; }
    .card { position: absolute; left: 8px; bottom: 8px; z-index: 12; max-width: min(360px, calc(100% - 16px)); display: grid; grid-template-columns: 56px minmax(0, 1fr); gap: 12px; align-items: center; background: var(--bg); border: 1px solid var(--ink); border-radius: 6px; padding: 10px 12px; box-shadow: var(--shadow); text-decoration: none; }
    .card img { width: 56px; height: 56px; border-radius: 3px; object-fit: cover; background: var(--rule); display: block; }
    .card b { font: 600 18px/1.05 "Oswald", sans-serif; text-transform: uppercase; display: block; }
    .card .sub { font-size: 14px; color: var(--muted); display: block; }
    .cnt { font: 400 12px "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); display: flex; flex-wrap: wrap; gap: 2px 10px; margin-top: 3px; }
    .cnt .al { color: var(--ink); border-bottom: 2px solid var(--alike); } .cnt .op { color: var(--ink); border-bottom: 2px solid var(--apart); }
    .open { font: 500 11px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--accent); display: block; margin-top: 5px; }
    .hint { font-size: 13px; color: var(--muted); margin: 8px 0 0; }
    /* On a phone the card stands under the map: it must not cover points. */
    @container (max-width: 559px) { .card { position: static; max-width: none; margin-top: 8px; } }
  `,
})
export class V2MapComponent implements OnDestroy {
  readonly points = input.required<V2MapPoint[]>();
  readonly lines = input.required<V2MapLine[]>();
  readonly records = input.required<V2RecordLine[]>();
  readonly layer = input<MapLayer>('all');
  /** The records the search found: they stay lit, the others dim. Null: no search. */
  readonly hits = input<Set<string> | null>(null);

  private readonly box = viewChild.required<ElementRef<HTMLElement>>('box');
  private readonly w = signal(0);
  /** The chosen point; `held`: a tap or the keyboard chose it, so a pointer that leaves does not drop it. */
  readonly sel = signal<string | null>(null);
  private readonly held = signal(false);
  readonly view = signal<MapView>(WHOLE);
  readonly whole = WHOLE;
  private readonly observer = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => this.w.set(this.box().nativeElement.clientWidth)) : null;

  constructor() {
    afterNextRender(() => { this.w.set(this.box().nativeElement.clientWidth); this.observer?.observe(this.box().nativeElement); });
  }

  ngOnDestroy(): void { this.observer?.disconnect(); }

  private readonly byId = computed(() => new Map(this.records().map((r) => [r.id, r])));
  /** Only a record of the list has a point: the two files of one bundle agree, but a read may cross a build. */
  private readonly shown = computed(() => this.points().filter((p) => this.byId().has(p.id)));

  private readonly box_ = computed(() => {
    const w = this.w(), tall = w < NARROW, h = Math.round(tall ? w * 1.45 : Math.min(w * 0.6, 640));
    const r = pointSize(w, h, this.shown().length);
    return { w, h, tall, r, pad: r * 0.9 + 8 };
  });

  /** Everything the template draws: the lines, the points and the names. */
  readonly g = computed(() => {
    const { w, h, tall, r, pad } = this.box_();
    if (!w) return { h: 320, segs: [] as Seg[], pts: [], labels: [] };
    const at = fitMap(this.shown(), w, h - 14, pad, tall, this.view());
    const layer = this.layer(), hits = this.hits(), all = this.lines().filter((l) => at.has(l.a) && at.has(l.b));
    const sel = this.sel() && at.has(this.sel()!) ? this.sel() : null;
    const mine = sel ? linesOf(all, sel, layer) : [];
    const near = new Map<string, number>(mine.map((l) => [l.a === sel ? l.b : l.a, l.score]));
    const thin = tall ? 0.62 : 1, full = layer === 'all' ? 2.6 : 1;
    const segs: Seg[] = [];
    const seg = (l: MapLine, lit: boolean, dim: boolean): void => {
      const [x1, y1] = at.get(l.a)!, [x2, y2] = at.get(l.b)!;
      const width = (l.obvious ? 1 : 1.2 + 1.6 * Math.min(1, l.score / full)) * thin + (lit ? 0.8 : 0);
      const o = dim ? 0.1 : lit ? 0.95 : l.obvious ? 0.7 : 0.62, key = `${l.a}|${l.b}`;
      const one = (kind: Seg['kind'], dx: number, dy: number) => segs.push({ key: `${key}|${kind}`, x1: x1 + dx, y1: y1 + dy, x2: x2 + dx, y2: y2 + dy, kind, w: width, o });
      if (l.obvious) one('obvious', 0, 0);
      else if (l.alike && l.apart) {
        // Both: two lines side by side.
        const len = Math.hypot(x2 - x1, y2 - y1) || 1, nx = (-(y2 - y1) / len) * 1.9, ny = ((x2 - x1) / len) * 1.9;
        one('alike', nx, ny);
        one('apart', -nx, -ny);
      } else one(l.apart ? 'apart' : 'alike', 0, 0);
    };
    for (const l of mapLines(all, layer)) {
      if (sel && (l.a === sel || l.b === sel)) continue;
      seg(l, false, !!sel || (!!hits && !(hits.has(l.a) && hits.has(l.b))));
    }
    for (const l of mine) seg(l, true, false);

    const names = this.view().zoom >= NAMES, want: { id: string; text: string; x: number; y: number; me: boolean; score: number }[] = [];
    const pts = this.shown().map((p) => {
      const rec = this.byId().get(p.id)!, [x, y] = at.get(p.id)!, me = p.id === sel, size = me ? r * 1.35 : r;
      const lit = me || near.has(p.id);
      // A chosen point names itself and, with room, its connections. With no point chosen: the search's records, or
      // every record when the map is zoomed in.
      if (me || (sel ? lit && !tall : names || !!hits?.has(p.id))) want.push({ id: p.id, text: rec.title, x, y: y + size / 2 + 3, me, score: me ? Infinity : near.get(p.id) ?? 0 });
      return { id: p.id, x, y, r: Math.round(size), sel: me, hit: !!hits?.has(p.id), dim: sel ? !lit : !!hits && !hits.has(p.id),
        label: `${rec.title}, ${rec.artist}${rec.year ? `, ${rec.year}` : ''}` };
    }).filter((p) => p.x > -40 && p.y > -40 && p.x < w + 40 && p.y < h + 40);
    return { h, segs, pts, labels: placeLabels(want.sort((a, b) => b.score - a.score), w) };
  });

  readonly card = computed(() => {
    const rec = this.sel() ? this.byId().get(this.sel()!) : null;
    return rec ? { id: rec.id, title: rec.title, artist: rec.artist, year: rec.year, ...mapCounts(this.lines(), rec.id) } : null;
  });

  clear(): void { this.sel.set(null); this.held.set(false); }

  /* ---- the points ---- */

  private kind = 'mouse';

  over(e: PointerEvent, id: string): void { if (e.pointerType === 'mouse' && !this.held() && !this.drag.size) this.sel.set(id); }
  out(e: PointerEvent): void { if (e.pointerType === 'mouse' && !this.held()) this.sel.set(null); }
  /** The keyboard reached a point. A click focuses a point too: the tap decides then. */
  focus(id: string): void { if (!this.drag.size) { this.sel.set(id); this.held.set(true); } }

  /** With a mouse the link opens the record. With a finger the first tap chooses the point, the second opens it. */
  tap(e: Event, id: string): void {
    if (this.moved) { e.preventDefault(); return; }
    if ((e as MouseEvent).detail === 0) return;                    // the keyboard: Enter opens the record
    if (this.kind === 'mouse' || (this.tapped === id && this.sel() === id)) return;
    e.preventDefault();
    this.tapped = id;
    this.sel.set(id);
    this.held.set(true);
  }
  private tapped: string | null = null;

  /** A tap on the ground of the map drops the choice. */
  ground(e: Event): void {
    if ((e.target as HTMLElement).closest('.pt')) return;
    if (!this.moved) { this.clear(); this.tapped = null; }
  }

  /* ---- zoom and pan ---- */

  private readonly drag = new Map<number, [number, number]>();
  private pinch = 0;
  private moved = false;

  private zoom(factor: number, px?: number, py?: number): void {
    const { w, h, pad } = this.box_();
    this.view.set(zoomMap(this.view(), factor, px ?? w / 2, py ?? (h - 14) / 2, w, h - 14, pad));
  }
  step(factor: number): void { this.zoom(factor); }

  wheel(e: WheelEvent): void {
    if (!e.ctrlKey) return;                       // the plain wheel scrolls the page
    e.preventDefault();
    const b = this.box().nativeElement.getBoundingClientRect();
    this.zoom(e.deltaY < 0 ? 1.25 : 0.8, e.clientX - b.left, e.clientY - b.top);
  }

  down(e: PointerEvent): void {
    this.kind = e.pointerType || 'mouse';
    this.drag.set(e.pointerId, [e.clientX, e.clientY]);
    this.moved = false;
  }

  move(e: PointerEvent): void {
    const prev = this.drag.get(e.pointerId);
    if (!prev) return;
    this.drag.set(e.pointerId, [e.clientX, e.clientY]);
    if (this.drag.size === 2) {
      const [a, b] = [...this.drag.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (this.pinch) {
        const r = this.box().nativeElement.getBoundingClientRect();
        this.zoom(d / this.pinch, (a[0] + b[0]) / 2 - r.left, (a[1] + b[1]) / 2 - r.top);
      }
      this.pinch = d;
      this.moved = true;
      return;
    }
    const v = this.view();
    if (v.zoom <= 1) return;
    const dx = e.clientX - prev[0], dy = e.clientY - prev[1];
    if (Math.abs(dx) + Math.abs(dy) > 2) this.moved = true;
    const { w, h, pad } = this.box_();
    this.view.set({ zoom: v.zoom, cx: v.cx - dx / ((w - 2 * pad) * v.zoom), cy: v.cy - dy / ((h - 14 - 2 * pad) * v.zoom) });
  }

  up(e: PointerEvent): void {
    this.drag.delete(e.pointerId);
    if (this.drag.size < 2) this.pinch = 0;
  }
}
