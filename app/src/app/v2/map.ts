// The board (trane-a98, trane-a109; docs/ux-map.md, "The home screen"): the records of Trane on one layer that fills
// the window under the head. Marco: "search bar and the board are our centerpiece and should take up the maximum real
// estate available for maximum effect."
// - A record is a card: white, an ink outline, the cover, and a plate with the title, the artist and the year.
// - Code computed every place at build time (`map.json`, `trane/v2/layout.py`): the app computes no layout. There are
//   three arrangements: the constellation on a wide window (near means connected, and no axis means anything), the
//   same turned on a phone (its long side down), and By year (one column per year, under a ruler).
// - The ground is paper with a dot grid that moves and zooms with the camera.
// - A line is a pair that a record keeps in its curated lists (`boardLines`; trane-a113, pre-brief q3 B: "the board
//   draws the curated lines only"). It hangs as a curve from the edge of one card to the edge of the other, with a dot
//   at each end. Alike is solid cyan; apart is dotted ink; a pair that one record keeps as alike and the other as
//   apart draws both. A pair that stands on the model's memory alone is a hollow line: the mark of memory is in sight
//   on the board too.
// - The overlay is a state. A record in focus shows its own lists (`linesOfRecord`), as its sheet does; it and its
//   neighbours stay in full colour and every other cover goes under the cyan overlay. The same holds for the records
//   a search did not find. Nothing on the board is half transparent.
// - The camera: a drag moves it, the wheel or two fingers zoom, the arrow keys travel to the nearest record in that
//   direction, `Esc` goes back. A click on a record flies to it and its neighbours and opens the sheet. A small map in
//   a corner shows every record and the window; a press or a drag on it moves the camera.
// The camera moves the layer with ONE transform, set on the element by hand: no card is laid out again while the
// camera moves, and Angular draws nothing then. The board shows; it does not push: no "next", no listened marks
// (charter rule 11).

import { Component, ElementRef, NgZone, OnDestroy, afterNextRender, computed, effect, inject, input, model, output, signal, untracked, viewChild } from '@angular/core';
import { CoverDirective } from '../shared/cover';
import { BoardSheetComponent } from './board-sheet';
import { DuoDirective } from './duo';
import { HeardDirective } from './heard';
import { LinePainter, rgb } from './lines';
import type { Line } from './lines';
import { ZOOM_MAX, ZOOM_MIN, aim, between, boxOf, boardLines, flyStep, hang, linesOfRecord, midOf, restCam, travel, zoomAt } from './pure';
import type { BoardLine, BoardView, Cam } from './pure';
import type { Arrangement, Places, V2Card, V2Map, V2RecordLine } from './types';

interface Seg extends Line { d: string; ends: string }
/** The width of a line in px of the screen; a line from memory alone is wider, so its hollow middle shows. */
const LINE = 2.2, HOLLOW = 5;

const CARD: V2Card = { w: 160, h: 224 };
/** The width of the sheet on a wide window, and the height of the ruler of By year. */
const SHEET = 460, RULER = 32;
/** Under this zoom a card shows its title only. */
const FAR = 0.56;
const FLY_MS = 720, MOVE_MS = 850;
/** In motion the zoom may change this many times over before the styles that read it follow. At rest they always do.
 * The lines as SVG read it too, and they are dear to draw: they wait longer. */
const K_STEP = 2, K_STEP_SVG = 4;
const ease = (u: number): number => 1 - Math.pow(1 - u, 3);

@Component({
  selector: 'app-v2-map',
  imports: [BoardSheetComponent, CoverDirective, DuoDirective, HeardDirective],
  template: `
    <nav class="stage" #stage aria-label="The board of the records">
      <canvas class="ink" #ink aria-hidden="true" [hidden]="painter() === null"></canvas>
      <div class="world" #world [class.years]="years()" [style.--cw.px]="card().w" [style.--ch.px]="card().h">
        @if (painter() === null) {
        <svg class="links" aria-hidden="true">
          @for (s of g().segs; track s.key) {
            <path [attr.class]="'ln ' + s.kind + (s.off ? ' off' : '')" [attr.d]="s.d" [style.--w]="s.w"/>
            @if (s.mem) {<path [attr.class]="'ln in ' + s.kind" [attr.d]="s.d" [style.--w]="s.w"/>}
            <path [attr.class]="'end ' + s.kind + (s.off ? ' off' : '')" [attr.d]="s.ends" [style.--w]="s.w"/>
          }
        </svg>
        }
        @for (d of decades(); track d.year) {<div class="yr" [style.left.px]="d.left"></div>}
        @for (p of g().cards; track p.id) {
          <a class="pt" [appHeard]="p.id" #h="appHeard" [href]="'#/v2/record/' + p.id" [class.sel]="p.sel" [class.kin]="p.kin" [class.far]="!p.lit" draggable="false"
             [style.left.px]="p.x" [style.top.px]="p.y" [attr.aria-label]="p.label + (h.on() ? ', listened' : '')" [attr.aria-current]="p.sel ? 'true' : null" (click)="tap($event, p.id)">
            <span class="cov" [appDuo]="p.lit"><img [appCover]="p.id" [size]="184" alt="" draggable="false" loading="lazy"></span>
            <span class="lbl"><b>{{ p.title }}</b><span class="by"><i>{{ p.artist }}</i><u>{{ p.year }}</u></span></span>
          </a>
        }
      </div>
    </nav>
    <div class="ruler" #ruler [hidden]="!years()" aria-hidden="true">
      @for (c of columns(); track c.year) {<span [class.dec]="c.dec" [class.has]="c.has"><b>{{ c.year }}</b></span>}
    </div>
    <app-board-sheet [rec]="selRec()" [records]="records()" (close)="sel.set(null)" (hot)="hot.set($event)" (both)="both($event)" (pick)="sel.set($event)" (peek)="peek.set($event)"/>
    <div class="mini" #mini title="The whole board. Press or drag to move.">
      <svg [attr.width]="small().w" [attr.height]="small().h" [attr.viewBox]="small().box" aria-hidden="true">
        @for (p of g().cards; track p.id) {<rect [attr.x]="p.x - card().w / 2" [attr.y]="p.y - card().h / 2" [attr.width]="card().w" [attr.height]="card().h" [attr.class]="p.sel ? 'm-sel' : p.lit ? 'm-lit' : 'm-far'"/>}
        <rect #win class="m-win" [attr.stroke-width]="small().line"/>
      </svg>
    </div>
    <p class="foot" aria-label="How to read and move the board">
      <span><svg width="34" height="10" aria-hidden="true"><path d="M2 3 Q17 12 32 3" class="k-alike"/></svg>Alike</span>
      <span><svg width="34" height="10" aria-hidden="true"><path d="M2 3 Q17 12 32 3" class="k-apart"/></svg>Apart</span>
      <span title="No stored source joins the two records: the model proposed the connection from its memory."><svg width="34" height="10" aria-hidden="true"><path d="M2 3 Q17 12 32 3" class="k-mem"/><path d="M2 3 Q17 12 32 3" class="k-mem in"/></svg>From memory alone</span>
      <span><kbd>←</kbd> <kbd>→</kbd> <kbd>↑</kbd> <kbd>↓</kbd> travel</span><span><kbd>Esc</kbd> back</span><span>Drag to move · wheel to zoom</span>
    </p>
  `,
  styles: `
    :host { display: block; }
    /* the ground: paper with a faint dot grid that moves and zooms with the camera */
    .stage { display: block; position: fixed; inset: 0; z-index: 0; overflow: hidden; cursor: grab; touch-action: none; user-select: none; -webkit-user-select: none;
             background-color: var(--paper); background-image: radial-gradient(circle, var(--dot) 1.2px, transparent 1.75px); }
    .ink { position: absolute; left: 0; top: 0; pointer-events: none; }
    .stage.drag { cursor: grabbing; }
    .world { position: absolute; left: 0; top: 0; transform-origin: 0 0; will-change: transform; --k: 1; }
    .links { position: absolute; left: 0; top: 0; width: 1px; height: 1px; overflow: visible; pointer-events: none; }

    /* a line: a hanging curve from card edge to card edge, with a dot at each end. These rules draw it where there is no
       graphics card (lines.ts). */
    .ln { fill: none; stroke-linecap: round; stroke-width: calc(var(--w) * 1px / var(--k)); transition: stroke .25s; }
    .end { fill: none; stroke-linecap: round; stroke-width: calc((var(--w) * 1px + 5px) / var(--k)); transition: stroke .25s; }
    .alike { stroke: var(--cyan-deep); } .apart { stroke: var(--ink); }
    .ln.apart { stroke-dasharray: calc(1px / var(--k)) calc(8px / var(--k)); }
    .off { stroke: var(--off); }
    /* a line from memory alone is hollow: the same curve again in the colour of the ground, thinner */
    .ln.in { stroke: var(--paper); stroke-width: calc((var(--w) * 1px - 2.6px) / var(--k)); }

    /* a record: one opaque card, the cover and its plate */
    .pt { position: absolute; display: block; width: var(--cw); height: var(--ch); margin: calc(var(--ch) / -2) 0 0 calc(var(--cw) / -2); background: var(--face); text-decoration: none;
          box-shadow: 0 0 0 calc(1.6px / var(--k)) var(--ink); transition: transform .2s cubic-bezier(.2, .8, .3, 1), box-shadow .2s; -webkit-touch-callout: none; }
    /* a listened record: the cut goes through the card, so the ground shows in the corner */
    .pt { --cut: calc(var(--cw) * .26); --cut-w: calc(1.6px / var(--k)); } .pt.sel, .pt:focus-visible { --cut-w: calc(3.5px / var(--k)); }
    .pt .cov { width: var(--cw); height: var(--cw); }
    .pt img { pointer-events: none; }
    .lbl { display: block; height: calc(var(--ch) - var(--cw)); padding: 7px 9px 0; border-top: calc(1.6px / var(--k)) solid var(--ink); overflow: hidden; }
    .lbl b { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; font-family: "Oswald", sans-serif; text-transform: uppercase;
             font-weight: 600; letter-spacing: .01em; line-height: 1.07; font-size: clamp(16px, calc(11px / var(--k)), 25px); }
    .by { display: flex; gap: 8px; margin-top: 3px; font-size: 12.5px; line-height: 1.2; color: var(--muted); }
    .by i { font-style: normal; flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .by u { text-decoration: none; font-family: "Oswald", sans-serif; letter-spacing: .04em; color: var(--ink); }
    .world.farview .by { display: none; }
    @media (hover: hover) { .pt:hover { transform: scale(1.1); z-index: 6; box-shadow: 0 0 0 calc(2.5px / var(--k)) var(--ink); } }
    .pt:focus-visible { outline: none; z-index: 6; box-shadow: 0 0 0 calc(3.5px / var(--k)) var(--ink), 0 0 0 calc(7px / var(--k)) var(--cyan); }
    .pt.kin { z-index: 3; }
    .pt.sel { transform: scale(1.14); z-index: 5; box-shadow: 0 0 0 calc(3.5px / var(--k)) var(--ink), calc(10px / var(--k)) calc(10px / var(--k)) 0 0 var(--cyan); }
    .pt.far .lbl { background: var(--card); } .pt.far .lbl b { color: var(--muted); }

    /* by year: a line at each decade, and a ruler under the head. The ruler moves with the camera. */
    .yr { position: absolute; top: -6000px; height: 12000px; border-left: calc(1.5px / var(--k)) solid var(--faint); display: none; pointer-events: none; }
    .world.years .yr { display: block; }
    .ruler { position: fixed; left: 0; right: 0; top: var(--board-top, 132px); height: 32px; z-index: 15; background: var(--paper); border-bottom: 1.5px solid var(--ink); overflow: hidden; }
    .ruler span { position: absolute; left: 0; bottom: 0; padding-bottom: 9px; white-space: nowrap; font: 400 11.5px "Oswald", sans-serif; letter-spacing: .08em; color: var(--muted); }
    .ruler span b { display: block; font-weight: inherit; transform: translateX(-50%); visibility: hidden; }
    .ruler span::after { content: ''; position: absolute; left: 0; bottom: 0; width: 1px; height: 5px; background: var(--faint); }
    .ruler span.has::after { height: 7px; width: 1.5px; background: var(--ink); }
    .ruler.each span.has b, .ruler span.dec b { visibility: visible; }
    .ruler span.dec { color: var(--ink); font-weight: 600; font-size: 13.5px; }
    .ruler span.dec::after { height: 10px; width: 2.5px; background: var(--ink); }

    /* the small map and the legend */
    .mini { position: fixed; right: calc(24px + var(--sheet, 0px)); bottom: 66px; z-index: 20; background: var(--face); box-shadow: 0 0 0 1.5px var(--ink); cursor: crosshair; line-height: 0; touch-action: none; transition: right .45s cubic-bezier(.22, .8, .24, 1); }
    .mini svg { display: block; }
    .m-sel { fill: var(--ink); } .m-lit { fill: var(--cyan-deep); } .m-far { fill: var(--off); } .m-win { fill: none; stroke: var(--ink); }
    .foot { position: fixed; left: 28px; bottom: 18px; z-index: 20; margin: 0; display: flex; gap: 20px; align-items: center; font: 400 11.5px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted);
            background: var(--paper); box-shadow: 0 0 0 1.5px var(--ink); padding: 7px 14px 6px; }
    .foot svg { vertical-align: middle; margin-right: 7px; }
    .foot path { fill: none; stroke-linecap: round; }
    .k-alike { stroke: var(--cyan-deep); stroke-width: 3; } .k-apart { stroke: var(--ink); stroke-width: 2.6; stroke-dasharray: 1 6; }
    .k-mem { stroke: var(--cyan-deep); stroke-width: 5; } .k-mem.in { stroke: var(--paper); stroke-width: 2.2; }
    .foot kbd { font: inherit; border: 1.5px solid var(--faint); padding: 1px 5px; color: var(--ink); }
    @media (max-width: 1100px) { .foot span:nth-child(n + 4) { display: none; } }
    /* beside the open sheet the keys give way to the three lines */
    @media (max-width: 1900px) { :host(.sheet-up) .foot span:nth-child(n + 4) { display: none; } }
    @media (max-width: 720px) {
      .foot { display: none; }
      .mini { right: 12px; bottom: calc(58px + var(--sheet-b, 0px)); transition: bottom .4s cubic-bezier(.22, .8, .24, 1); }
      :host(.sheet-up) .mini { bottom: calc(12px + var(--sheet-b, 0px)); }
    }
    @media (prefers-reduced-motion: reduce) { .pt, .ln, .end, .mini { transition: none; } }
  `,
  host: { '(document:keydown)': 'key($event)', '(window:resize)': 'size.set(size() + 1)', '[style.--board-top.px]': 'top()', '[class.sheet-up]': '!!selId()' },
})
export class V2MapComponent implements OnDestroy {
  readonly map = input.required<V2Map>();
  readonly records = input.required<V2RecordLine[]>();
  /** The records the search found: they stay in full colour, the others wear the overlay. Null: no search. */
  readonly hits = input<Set<string> | null>(null);
  /** The arrangement By year, in place of the constellation. */
  readonly years = input(false);
  /** A phone: the constellation is turned, and the sheet rises from the bottom. */
  readonly phone = input(false);
  /** Where the head of the home screen ends, in px of the window: the board is in sight under it. */
  readonly top = input(132);
  /** The record in focus. The home screen keeps it in the URL. */
  readonly sel = model<string | null>(null);
  /** `Esc` with no record in focus: the home screen empties the search box. */
  readonly clear = output<void>();

  private readonly zone = inject(NgZone);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly stage = viewChild.required<ElementRef<HTMLElement>>('stage');
  private readonly ink = viewChild.required<ElementRef<HTMLCanvasElement>>('ink');
  private readonly world = viewChild.required<ElementRef<HTMLElement>>('world');
  private readonly ruler = viewChild.required<ElementRef<HTMLElement>>('ruler');
  private readonly mini = viewChild.required<ElementRef<HTMLElement>>('mini');
  private readonly win = viewChild.required<ElementRef<SVGRectElement>>('win');

  readonly size = signal(0);
  /** The connection under the pointer in the sheet: only its line stays lit. */
  readonly hot = signal<string | null>(null);
  /** The height of the sheet in its first step (a phone). */
  readonly peek = signal(0);

  readonly card = computed(() => this.map().card ?? CARD);
  private readonly byId = computed(() => new Map(this.records().map((r) => [r.id, r])));
  private readonly arr = computed<Arrangement>(() => (this.years() ? 'years' : this.phone() ? 'tall' : 'wide'));
  /** Where each card stands in the arrangement. Only a record of the list has a card: the files of one bundle
   * agree, but a read may cross a build. */
  private readonly target = computed<Places>(() => {
    const all = this.map().places?.[this.arr()] ?? {}, out: Places = {};
    for (const r of this.records()) if (all[r.id]) out[r.id] = all[r.id];
    return out;
  });
  private readonly ids = computed(() => Object.keys(this.target()));
  /** The places on the way from one arrangement to the next. Null: every card stands at its place. */
  private readonly moving = signal<Places | null>(null);
  private readonly pos = computed(() => this.moving() ?? this.target());
  /** The lines of the board, and of one record, between cards that stand. */
  private readonly lines = computed(() => { const at = this.target(); return boardLines(this.map()).filter((l) => at[l.a] && at[l.b]); });
  private linesOf(id: string): BoardLine[] { const at = this.target(); return linesOfRecord(this.map(), id).filter((l) => at[l.a] && at[l.b]); }

  readonly selId = computed(() => { const id = this.sel(); return id && this.target()[id] ? id : null; });
  readonly selRec = computed(() => (this.selId() ? this.byId().get(this.selId()!) ?? null : null));

  /** Everything the template draws: the lines, the cards and the words on the lines of the record in focus. */
  readonly g = computed(() => {
    const at = this.pos(), card = this.card(), hits = this.hits(), sel = this.selId(), hot = sel ? this.hot() : null;
    const mine = sel ? this.linesOf(sel) : [];
    const kin = new Set(mine.map((l) => (l.a === sel ? l.b : l.a)));
    const own = new Set(mine.map((l) => `${l.a}|${l.b}`));
    const segs: Seg[] = [];
    const draw = (l: BoardLine, lit: boolean, off: boolean): void => {
      const kinds: Seg['kind'][] = [...(l.alike ? ['alike' as const] : []), ...(l.apart ? ['apart' as const] : [])];
      const w = (l.memory ? HOLLOW : LINE) * (lit ? 1.5 : 1);
      kinds.forEach((kind, i) => {
        const h = hang(at[l.a], at[l.b], i ? -1 : 1, card);
        if (h) segs.push({ key: `${l.a}|${l.b}|${kind}`, kind, q: h.q, d: h.d, ends: h.ends, w, off, mem: l.memory });
      });
    };
    // The lines of the record in focus come last: they lie over the others. A pair that only the other record keeps
    // stays a line of the rest.
    for (const l of this.lines()) {
      if (own.has(`${l.a}|${l.b}`)) continue;
      draw(l, false, !!sel || (!!hits && !(hits.has(l.a) && hits.has(l.b))));
    }
    for (const l of mine) draw(l, true, !!hot && l.a !== hot && l.b !== hot);
    const cards = this.ids().flatMap((id) => {
      const rec = this.byId().get(id), p = at[id];
      if (!rec || !p) return [];
      const me = id === sel, lit = sel ? me || kin.has(id) : !hits || hits.has(id);
      return [{ id, x: p[0], y: p[1], title: rec.title, artist: rec.artist, year: rec.year, sel: me, kin: !!sel && kin.has(id), lit,
        label: `${rec.title}, ${rec.artist}${rec.year ? `, ${rec.year}` : ''}` }];
    });
    return { segs, cards, kin };
  });

  /** The columns of By year, for the ruler, and the lines of the decades. */
  readonly columns = computed(() => (this.map().years ?? []).map((c) => ({ ...c, dec: c.year % 10 === 0 })));
  readonly decades = computed(() => this.columns().filter((c) => c.dec).map((c) => ({ year: c.year, left: c.x - c.w / 2 })));

  /** The small map: the whole arrangement in a box of 210 px (118 on a phone) on its long side. */
  readonly small = computed(() => {
    const b = boxOf(this.ids(), this.target(), this.card(), 120), bw = b.x1 - b.x0, bh = b.y1 - b.y0;
    const side = this.phone() ? 118 : 210, tall = bh > bw, w = Math.round(tall ? (side * bw) / bh : side), h = Math.round(tall ? side : (side * bh) / bw);
    return { w, h, box: `${b.x0} ${b.y0} ${bw} ${bh}`, line: (2 * bw) / w, b };
  });

  /* ---------------- the camera ---------------- */

  /** What draws the lines. Null: this machine has no graphics card, and the template draws them as SVG. */
  readonly painter = signal<LinePainter | null | undefined>(undefined);
  private cam: Cam = { x: 0, y: 0, k: 1 };
  private flying = 0;
  private ready = false;
  /** The listener asked for the whole board: the view at rest then shows it, however small. */
  private wide = false;
  private wantHits = false;
  private readonly still = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  private readonly off: (() => void)[] = [];

  constructor() {
    // The cards move from one arrangement to the next, and the camera follows them. Also when the bundle moved.
    let was: Places | null = null;
    effect(() => {
      const to = this.target();
      untracked(() => {
        const from = this.moving() ?? was;
        was = to;
        if (!this.ready || !from || from === to) return;
        this.move(from, to);
      });
    });
    // A record comes into focus, or leaves it.
    let had: string | null = null;
    effect(() => {
      const id = this.selId();
      untracked(() => {
        const before = had;
        had = id;
        if (!this.ready || id === before) return;
        if (!id) { this.wide = false; this.hot.set(null); this.rest(true); return; }
        // On a phone the sheet covers the bottom: its height comes with its first render (`peek`).
        if (!this.phone() || this.peek() > 0) this.focus(id, true);
      });
    });
    effect(() => { const h = this.peek(); untracked(() => { if (this.ready && this.phone() && h > 0 && this.selId()) this.focus(this.selId()!, true); }); });
    // The window or the head changed size: the view at rest fits again. A record in focus keeps its view.
    effect(() => { this.size(); this.top(); untracked(() => { if (this.ready) { if (this.selId()) this.apply(this.cam); else this.rest(false); } }); });
    // The lines, on the graphics card.
    effect(() => { const p = this.painter(), segs = this.g().segs; if (p) untracked(() => this.zone.runOutsideAngular(() => p.set(segs))); });
    // The corner of the home screen keeps clear of the sheet.
    effect(() => {
      const open = !!this.selId(), phone = this.phone(), peek = this.peek(), root = document.documentElement.style;
      root.setProperty('--sheet', open && !phone ? `${SHEET}px` : '0px');
      root.setProperty('--sheet-b', open && phone ? `${peek}px` : '0px');
      document.documentElement.classList.toggle('sheet-up', open);
    });
    afterNextRender(() => {
      this.ready = true;
      const css = getComputedStyle(this.world().nativeElement), token = (name: string) => rgb(css.getPropertyValue(name));
      this.painter.set(LinePainter.on(this.ink().nativeElement, { alike: token('--cyan-deep'), apart: token('--ink'), off: token('--off'), paper: token('--paper') },
        this.still, () => this.painter.set(null)));
      this.listen();
      const id = this.selId();
      if (id) this.focus(id, false);
      else if (this.wantHits) this.showHits(false);
      else this.rest(false);
    });
  }

  ngOnDestroy(): void {
    this.flying++;
    clearTimeout(this.settle);
    this.painter()?.drop();
    for (const f of this.off) f();
    const root = document.documentElement;
    root.style.removeProperty('--sheet');
    root.style.removeProperty('--sheet-b');
    root.classList.remove('sheet-up');
  }

  /** The part of the window that the board has to itself: under the head and the ruler, beside or above the sheet. */
  private view(): BoardView {
    const top = this.top() + (this.years() ? RULER : 0), open = !!this.selId();
    if (this.phone()) return { w: innerWidth, top, h: Math.max(120, innerHeight - top - (open ? this.peek() + 10 : 58)) };
    return { w: Math.max(240, innerWidth - (open ? SHEET : 0)), top, h: Math.max(120, innerHeight - top - 52) };
  }

  /** Move the layer: one transform. The lines, the dot grid, the small map and the ruler follow. */
  private apply(c: Cam): void {
    this.cam = c;
    this.world().nativeElement.style.transform = `translate(${c.x}px, ${c.y}px) scale(${c.k})`;
    this.painter()?.draw(c);
    // The outlines and the titles keep their size on the screen: they read the zoom from `--k`. A new value restyles
    // and paints every card, so in motion they scale with the picture, and `--k` follows when the camera rests. A
    // long zoom writes it on the way too (`K_STEP`): the last step is then never a jump.
    clearTimeout(this.settle);
    if (Math.max(c.k / this.styled, this.styled / c.k) >= (this.painter() ? K_STEP : K_STEP_SVG)) this.style(c.k);
    else if (c.k !== this.styled) this.settle = setTimeout(() => this.style(this.cam.k), 140);
    let s = 60 * c.k;
    while (s < 22) s *= 2;
    while (s > 88) s /= 2;
    const ground = this.stage().nativeElement.style;
    ground.backgroundSize = `${s}px ${s}px`;
    ground.backgroundPosition = `${c.x}px ${c.y}px`;
    // The window on the small map: all that is not under the head.
    const win = this.win().nativeElement, top = this.top() + (this.years() ? RULER : 0);
    win.setAttribute('x', String(-c.x / c.k));
    win.setAttribute('y', String((top - c.y) / c.k));
    win.setAttribute('width', String(innerWidth / c.k));
    win.setAttribute('height', String(Math.max(0, innerHeight - top) / c.k));
    if (this.years()) {
      const ruler = this.ruler().nativeElement, cols = this.columns();
      ruler.classList.toggle('each', 212 * c.k >= 42);
      for (let i = 0; i < ruler.children.length && i < cols.length; i++) (ruler.children[i] as HTMLElement).style.transform = `translateX(${(c.x + cols[i].x * c.k).toFixed(1)}px)`;
    }
  }

  private styled = 0;
  private settle: ReturnType<typeof setTimeout> | undefined;
  private style(k: number): void {
    clearTimeout(this.settle);
    this.styled = k;
    const world = this.world().nativeElement;
    world.style.setProperty('--k', String(k));
    world.classList.toggle('farview', k < FAR);
  }

  /** Move the camera in one sweep. */
  private fly(to: Cam, ms = FLY_MS): void {
    const id = ++this.flying;
    if (this.still || !ms) { this.apply(to); return; }
    const from = { ...this.cam }, v = this.view(), t0 = performance.now();
    const step = (t: number): void => {
      if (id !== this.flying) return;
      const u = Math.min(1, (t - t0) / ms);
      this.apply(u < 1 ? flyStep(from, to, ease(u), v) : to);
      if (u < 1) requestAnimationFrame(step);
    };
    this.zone.runOutsideAngular(() => requestAnimationFrame(step));
  }

  private go(c: Cam, anim: boolean, ms = FLY_MS): void { if (anim) this.fly(c, ms); else { this.flying++; this.apply(c); } }

  /** The view at rest. */
  private rest(anim: boolean, at: Places = this.target(), ms = FLY_MS): void { this.go(restCam(this.ids(), at, this.card(), this.view(), this.wide), anim, ms); }

  /** Fly to a record and its neighbours. On a phone the neighbours may not fit: the record then stands in the middle. */
  private focus(id: string, anim: boolean, at: Places = this.target(), ms = FLY_MS): void {
    const kin = this.linesOf(id).map((l) => (l.a === id ? l.b : l.a));
    this.go(aim([id, ...kin], at, this.card(), this.view(), this.phone() ? 0.4 : 0, id), anim, ms);
  }

  /** The cards travel to their new places while the camera flies to its new view. */
  private move(from: Places, to: Places): void {
    const sel = this.selId();
    if (sel) this.focus(sel, true, to, MOVE_MS); else this.rest(true, to, MOVE_MS);
    if (this.still) { this.moving.set(null); return; }
    const t0 = performance.now();
    this.moving.set(from);
    const step = (t: number): void => {
      const u = Math.min(1, (t - t0) / MOVE_MS);
      // A new arrangement, or the end: the cards stand at their places.
      if (this.target() !== to) return;
      this.moving.set(u < 1 ? between(from, to, ease(u)) : null);
      if (u < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  /** The whole board, however small ("Whole board" on the home screen). */
  whole(): void { this.wide = true; if (this.selId()) this.sel.set(null); else this.rest(true); }

  /** Show the records the search found ("See them on the board"). */
  showHits(anim = true): void {
    if (!this.ready) { this.wantHits = true; return; }
    this.wantHits = false;
    const ids = this.ids().filter((id) => this.hits()?.has(id));
    if (ids.length) this.go(aim(ids, this.target(), this.card(), this.view(), 0.34), anim); else this.rest(anim);
  }

  /** The sheet: show the record in focus and one of its connections together. */
  both(other: string): void {
    const id = this.selId();
    if (id) this.fly(aim([id, other], this.target(), this.card(), this.view(), this.phone() ? 0.3 : 0));
  }

  /* ---------------- the hand: drag to move, wheel or two fingers to zoom, arrows to travel ---------------- */

  private moved = false;

  /** A click on a card puts the record in focus; the sheet opens the record. With ctrl, shift or cmd the link opens
   * the record as the browser does. */
  tap(e: MouseEvent, id: string): void {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    if (this.moved) return;
    if (this.selId() === id) this.focus(id, true); else this.sel.set(id);
  }

  key(e: KeyboardEvent): void {
    const t = e.target as HTMLElement | null;
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || (t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable))) return;
    if (e.key === 'Escape') {
      if (this.selId()) this.sel.set(null); else { this.clear.emit(); this.wide = false; this.rest(true); }
      return;
    }
    const dir = ({ ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] } as Record<string, [number, number]>)[e.key];
    if (!dir) return;
    e.preventDefault();
    const at = this.target(), sel = this.selId();
    // From the record in focus: to one of its neighbours. With none in focus: from the middle of the view, to any.
    const to = travel(sel ? at[sel] : midOf(this.cam, this.view()), dir, sel ? [...this.g().kin] : this.ids(), at);
    if (to) this.sel.set(to);
  }

  /** The native listeners. They run outside Angular: a camera move draws nothing through it. */
  private listen(): void {
    const stage = this.stage().nativeElement, mini = this.mini().nativeElement;
    const on = <K extends keyof HTMLElementEventMap>(el: HTMLElement | Window, name: K, fn: (e: HTMLElementEventMap[K]) => void, opts?: AddEventListenerOptions): void => {
      el.addEventListener(name, fn as EventListener, opts);
      this.off.push(() => el.removeEventListener(name, fn as EventListener, opts));
    };
    const touch = new Map<number, { x: number; y: number }>();
    let drag: { x: number; y: number; cx: number; cy: number } | null = null;
    let pinch: { d: number; k: number; wx: number; wy: number } | null = null;
    const two = (): { d: number; x: number; y: number } => { const [a, b] = [...touch.values()]; return { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }; };
    this.zone.runOutsideAngular(() => {
      on(stage, 'pointerdown', (e) => {
        touch.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (touch.size === 2) { const t = two(); pinch = { d: t.d, k: this.cam.k, wx: (t.x - this.cam.x) / this.cam.k, wy: (t.y - this.cam.y) / this.cam.k }; drag = null; this.moved = true; return; }
        drag = { x: e.clientX, y: e.clientY, cx: this.cam.x, cy: this.cam.y };
        this.moved = false;
      });
      on(window, 'pointermove', (e) => {
        if (touch.has(e.pointerId)) touch.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (pinch && touch.size === 2) {
          const t = two(), k = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, (pinch.k * t.d) / pinch.d));
          this.flying++;
          this.apply({ k, x: t.x - pinch.wx * k, y: t.y - pinch.wy * k });
          return;
        }
        if (!drag) return;
        const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
        if (!this.moved && Math.abs(dx) + Math.abs(dy) > 5) { this.moved = true; stage.classList.add('drag'); }
        if (this.moved) { this.flying++; this.apply({ ...this.cam, x: drag.cx + dx, y: drag.cy + dy }); }
      });
      const lift = (e: PointerEvent): void => {
        touch.delete(e.pointerId);
        if (touch.size < 2) pinch = null;
        drag = null;
        stage.classList.remove('drag');
        setTimeout(() => (this.moved = false), 0);      // the click that ends a drag must not choose a card
      };
      on(window, 'pointerup', lift);
      on(window, 'pointercancel', lift);
      on(stage, 'wheel', (e) => {
        e.preventDefault();
        this.flying++;
        this.apply(zoomAt(this.cam, this.cam.k * Math.exp(-e.deltaY * 0.0016), e.clientX, e.clientY));
      }, { passive: false });
      // The small map: a press or a drag on it moves the camera there.
      const to = (e: PointerEvent): void => {
        const r = mini.getBoundingClientRect(), b = this.small().b, v = this.view();
        const wx = b.x0 + ((e.clientX - r.left) / r.width) * (b.x1 - b.x0), wy = b.y0 + ((e.clientY - r.top) / r.height) * (b.y1 - b.y0);
        this.flying++;
        this.apply({ k: this.cam.k, x: v.w / 2 - wx * this.cam.k, y: v.top + v.h / 2 - wy * this.cam.k });
      };
      let held = false;
      on(mini, 'pointerdown', (e) => { held = true; mini.setPointerCapture(e.pointerId); to(e); });
      on(mini, 'pointermove', (e) => { if (held) to(e); });
      on(mini, 'pointerup', () => { held = false; });
      on(mini, 'pointercancel', () => { held = false; });
    });
  }
}
