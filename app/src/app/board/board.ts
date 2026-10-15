// The board: one zoomable surface with the records in time order, the eras as bands and the threads as lines.
// Zoom is semantic: the scale picks one of four cell templates (cells.ts); the cells never grow. d3-zoom owns
// the gestures (wheel, drag, pinch); the URL carries the level, the focused node and the pane stack:
// `#/board?z=stop&at=kind-of-blue&p=text:1959`. Every tap is an entry; a pan or a pinch rewrites the entry.

import { Component, ElementRef, afterNextRender, computed, effect, inject, input, resource, signal, untracked, viewChild } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { ActivatedRoute, Router } from '@angular/router';
import { select } from 'd3-selection';
import 'd3-transition';
import { zoom, zoomIdentity, type ZoomBehavior } from 'd3-zoom';
import { DataService } from '../core/data.service';
import { PlayerService } from '../core/player.service';
import { DecadeCellComponent, RecordCellComponent, StopCellComponent, TrackCellComponent } from './cells';
import { TOP, UNIT, layout, nearest, threadLines, type Line, type Node } from './layout';
import { paneCrumbs } from '../panel/focus';
import { PanelComponent } from '../panel/panel';
import { PanelService, formatPanes, parsePane, parsePanes, type Pane } from '../panel/panel.service';
import { K, LEVELS, SCALE_EXTENT, atOf, centreOf, centreOn, fitScale, focusPoint, isLevel, levelOf, splitAt, type Level, type Transform } from './view';

interface Crumb { label: string; go?: string; pop?: number; on: boolean }

@Component({
  selector: 'app-board',
  imports: [DecadeCellComponent, StopCellComponent, RecordCellComponent, TrackCellComponent, PanelComponent],
  template: `
    <div class="focus-line">
      <div class="crumbs">@for (c of crumbs(); track c.go) {@if (!$first) {<span class="sep">·</span>}<button type="button" [class.on]="c.on" [attr.data-go]="c.go" [attr.data-pop]="c.pop">{{ c.label }}</button>}</div>
      <div class="levels">@for (l of LEVELS; track l) {<button type="button" [attr.aria-pressed]="level() === l" [attr.data-go]="l + ':' + atFor(l)">{{ l }}</button>}</div>
    </div>
    <div class="board" #board (wheel)="onWheel($event)">
      @if (L(); as L) {
        <div class="surface" [style.transform]="surface()" [style.width.px]="L.width * UNIT" [style.height.px]="L.height * UNIT">
          @for (b of L.bands; track b.era.id) {
            <div class="band" [class.empty]="b.empty" [class.on]="focusEra() === b.era.id" [style.left.px]="b.x * UNIT" [style.width.px]="b.w * UNIT" [style.top.px]="TOP * UNIT" [style.height.px]="L.height * UNIT" [attr.data-pane]="'text:' + b.era.id">
              <span class="band-label" [style.transform]="counter()" [style.max-width.px]="b.w * UNIT * k() - 12"><b>{{ b.era.title }}</b>@if (!b.empty) {<span class="short"> · {{ b.era.short }}</span>}</span>
            </div>
          }
          @for (n of L.nodes; track n.id) {
            <div class="cell" [class.focus]="n.id === focusId()" [class.avant]="n.r?.role === 'avant'" [class.also]="n.r?.role === 'also'" [class.intro]="n.kind === 'intro'"
              [style.left.px]="n.x * UNIT" [style.top.px]="n.y * UNIT" [style.width.px]="n.w * UNIT" [style.height.px]="n.h * UNIT" [attr.data-go]="goOf(n)" [attr.data-pane]="paneOf(n)">
              <div class="in" [style.left.px]="(n.w * UNIT - inW(n) / kc()) / 2" [style.width.px]="inW(n)" [style.height.px]="n.h * UNIT * kc()" [style.transform]="'scale(' + 1 / kc() + ')'">
                @switch (cellOf(n)) {
                  @case ('decade') {<app-cell-decade [n]="n" [heard]="heard()"/>}
                  @case ('stop') {<app-cell-stop [n]="n" [heard]="heard()"/>}
                  @case ('record') {<app-cell-record [n]="n" [heard]="heard()" [focused]="n.id === focusId()"/>}
                  @case ('track') {<app-cell-track [n]="n" [track]="trackOf(n)!" [heard]="heard()"/>}
                }
              </div>
            </div>
          }
          <svg class="over" [attr.viewBox]="0 + ' ' + TOP * UNIT + ' ' + L.width * UNIT + ' ' + L.height * UNIT" [style.top.px]="TOP * UNIT" [style.width.px]="L.width * UNIT" [style.height.px]="L.height * UNIT">
            @for (t of L.ticks; track t.year) {
              <line class="tick" [attr.x1]="t.x * UNIT" [attr.x2]="t.x * UNIT" [attr.y1]="(TOP + 0.42) * UNIT" [attr.y2]="(TOP + (t.label ? 0.56 : 0.5)) * UNIT" [attr.stroke-width]="1 / k()"/>
              @if (t.label) {<text class="tick-label" [attr.x]="t.x * UNIT" [attr.y]="(TOP + 0.39) * UNIT" [attr.font-size]="10 / k()" text-anchor="middle">{{ t.year }}</text>}
            }
            @for (l of lines(); track l.thread.id) {
              <path class="thread" [attr.d]="pathOf(l)" [attr.stroke-width]="2 / k()"/>
              @for (p of l.points; track p.i) {
                <circle class="knot" [class.on]="playingClip(l, p.i)" [class.tap]="level() !== 'decade'" [attr.cx]="p.x * UNIT" [attr.cy]="(p.y - 0.05) * UNIT" [attr.r]="(level() === 'decade' ? 4 : 7) / k()" [attr.stroke-width]="2 / k()" (click)="playThread(l, p.i, $event)">
                  <title>{{ l.thread.title }} · {{ l.thread.clips[p.i].label }}</title></circle>
              }
            }
          </svg>
        </div>
      } @else if (load.error(); as err) {
        <div class="loading">Something went wrong: {{ err }}</div>
      } @else {
        <div class="loading caps">Loading…</div>
      }
    </div>
    <app-panel/>
  `,
  styles: `
    :host { display: grid; grid-template-rows: auto minmax(0, 1fr); grid-template-columns: minmax(0, 1fr) 0; height: calc(100dvh - var(--bar-h, 0px)); overflow: hidden; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    .focus-line { grid-column: 1 / -1; }
    .focus-line { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 8px 12px; border-bottom: 1px solid var(--rule); background: var(--surface); min-height: 44px; min-width: 0; }
    .crumbs { display: flex; align-items: center; gap: 6px; flex: 1; min-width: 0; overflow: hidden; white-space: nowrap; }
    .crumbs button { border: 0; background: none; padding: 6px 2px; cursor: pointer; font: 500 13px "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .crumbs button:last-child { flex-shrink: 0; }
    .crumbs button.on { color: var(--ink); }
    .crumbs .sep { color: var(--faint); }
    .levels { display: flex; gap: 4px; flex: none; }
    .levels button { border: 1px solid var(--rule); background: none; border-radius: 999px; padding: 4px 10px; min-height: 30px; cursor: pointer; font: 500 11px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
    .levels button[aria-pressed="true"] { background: var(--ink); color: var(--bg); border-color: var(--ink); }
    .board { position: relative; overflow: hidden; touch-action: none; cursor: grab; background: var(--bg); user-select: none; -webkit-user-select: none; }
    .board:active { cursor: grabbing; }
    .surface { position: absolute; left: 0; top: 0; transform-origin: 0 0; will-change: transform; }
    .band { position: absolute; border-left: 1px solid var(--rule); background: color-mix(in srgb, var(--rule) 22%, transparent); cursor: pointer; }
    .band.on { background: color-mix(in srgb, var(--accent) 7%, transparent); }
    .band.empty { background: color-mix(in srgb, var(--rule) 40%, transparent); }
    .band:nth-child(even) { background: color-mix(in srgb, var(--rule) 10%, transparent); }
    .band-label { position: absolute; left: 6px; top: 6px; transform-origin: 0 0; font: 400 12px "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .band-label b { font-weight: 600; color: var(--ink); }
    .cell { position: absolute; cursor: pointer; }
    .in { position: absolute; left: 0; top: 0; transform-origin: 0 0; overflow: hidden; border-radius: 6px; background: var(--surface); border: 1px solid var(--rule); box-shadow: var(--shadow); }
    .cell.avant .in { border-left: 3px solid var(--accent); }
    .cell.also .in { opacity: .88; }
    .cell.intro .in { background: var(--ink); color: var(--bg); border-color: var(--ink); }
    .cell.focus .in { outline: 2px solid var(--accent); outline-offset: 1px; }
    .over { position: absolute; left: 0; overflow: visible; pointer-events: none; }
    .tick { stroke: var(--faint); }
    .tick-label { fill: var(--muted); font-family: "Oswald", sans-serif; }
    .thread { fill: none; stroke: var(--accent); stroke-linejoin: round; opacity: .55; }
    .knot { fill: var(--bg); stroke: var(--accent); }
    .knot.tap { pointer-events: all; cursor: pointer; }
    .knot.on { fill: var(--accent); }
    app-panel { grid-row: 2; grid-column: 2; }
    @media (max-width: 679px) {
      :host, :host(.panel-open) { grid-template-columns: minmax(0, 1fr) 0; }
      .levels button { padding: 4px 7px; }
      /* A phone shows the last two segments only: the one before and the one on. */
      .crumbs > :nth-last-child(n+4) { display: none; }
    }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }
  `,
  host: { '(click)': 'onClick($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class BoardComponent {
  private readonly data = inject(DataService);
  private readonly player = inject(PlayerService);
  readonly panel = inject(PanelService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly title = inject(Title);
  readonly LEVELS = LEVELS;
  readonly UNIT = UNIT;
  readonly TOP = TOP;

  /** The URL: the level, the focused node (`<record>`, `<record>/<track>`, `<era>` or `intro`), the pane stack. */
  readonly z = input<string>();
  readonly at = input<string>();
  readonly p = input<string>();

  private readonly boardEl = viewChild.required<ElementRef<HTMLElement>>('board');

  // The timeline and the trace load together; the trace is the heard marks.
  readonly load = resource({ loader: async () => { const [T, heard] = await Promise.all([this.data.timeline(), this.data.trace()]); return { T, heard }; } });
  readonly L = computed(() => (this.load.hasValue() ? layout(this.load.value().T) : null));
  readonly heard = computed(() => (this.load.hasValue() ? this.load.value().heard : null));
  readonly lines = computed<Line[]>(() => { const L = this.L(); return L ? threadLines(this.data.lib()?.threads || [], L) : []; });

  /** The zoom transform, as d3 reports it. */
  readonly t = signal<Transform>({ x: 0, y: 0, k: 1 });
  readonly k = computed(() => this.t().k);
  readonly level = computed(() => levelOf(this.k()));
  readonly kc = computed(() => K[this.level()]);
  readonly surface = computed(() => { const { x, y, k } = this.t(); return `translate(${x}px, ${y}px) scale(${k})`; });
  /** Keeps a label at its authored size at any scale. */
  readonly counter = computed(() => `scale(${1 / this.k()})`);
  readonly vw = signal(0);
  readonly vh = signal(0);
  /** True once the board is measured. A later resize keeps the transform as it is. */
  private readonly measured = computed(() => this.vw() > 0 && this.vh() > 0);
  /** True once the board is measured and d3-zoom is attached. */
  private readonly ready = signal(false);

  /** The focused node and track, from the URL. */
  readonly focusId = computed(() => { const { record } = splitAt(this.at() || null); const L = this.L(); return record && L?.byId.has(record) ? record : null; });
  readonly focusTrack = computed(() => splitAt(this.at() || null).track);
  readonly focusEra = computed(() => {
    const at = this.at() || null, L = this.L();
    if (!L) return null;
    if (at && L.bands.some((b) => b.era.id === at)) return at;
    const n = this.focusId() ? L.byId.get(this.focusId()!) : null, y = n?.r?.year;
    return y != null ? L.bands.find((b) => y >= b.era.from && (b.era.to == null || y <= b.era.to))?.era.id ?? null : null;
  });

  /** The focus line: the era, the year, the record, the track. Each segment is a tap target. */
  readonly crumbs = computed<Crumb[]>(() => {
    const L = this.L(), id = this.focusId(), n = id ? L?.byId.get(id) : null, era = this.focusEra(), z = this.level();
    const out: Crumb[] = [];
    if (era) { const e = L!.bands.find((b) => b.era.id === era)!.era; out.push({ label: e.title, go: `decade:${era}`, on: !n && z === 'decade' }); }
    if (!n) { if (!era) out.push({ label: 'Trane', go: 'decade:intro', on: true }); }
    else if (n.kind === 'intro') out.push({ label: 'Start here', go: `stop:intro`, on: true });
    else {
      const r = n.r!;
      if (String(r.year) !== out[0]?.label) out.push({ label: String(r.year), go: `decade:${r.id}`, on: z === 'decade' });
      out.push({ label: r.title, go: `${z === 'decade' ? 'stop' : z === 'track' ? 'record' : z}:${r.id}`, on: z === 'stop' || z === 'record' });
      const tr = this.trackOf(n);
      if (z === 'track' && tr) out.push({ label: this.data.lib()?.albums.find((a) => a.id === r.album)?.tracks.find((t) => t.id === tr)?.title || tr, go: `track:${atOf(r.id, tr)}`, on: true });
    }
    // Then the panel: one segment per pane; a tap pops the stack back to it.
    const panes = paneCrumbs(this.panel.stack(), this.panel.labels(), id);
    if (panes.length) for (const c of out) c.on = false;
    return [...out, ...panes.map((c) => ({ label: c.label, pop: c.i, on: c.on }))];
  });

  private zoomB!: ZoomBehavior<HTMLElement, unknown>;
  /** The view this board wrote to the URL itself, so the URL effect does not animate back to it. */
  private written: string | null = null;
  /** The pane stack `go()` wrote with the view, so the pane effect does not write it again (two navigations in one tick race). */
  private writtenP: string | null = null;
  private settled: ReturnType<typeof setTimeout> | null = null;
  private first = true;
  /** Animations in flight: an interrupted one ends too, and that end must not settle a half-way view. */
  private moving = 0;
  /** Whether the panel was open at the last check; null before the first. */
  private wasOpen: boolean | null = null;

  constructor() {
    afterNextRender(() => {
      const el = this.boardEl().nativeElement;
      const ro = new ResizeObserver(() => { this.vw.set(el.clientWidth); this.vh.set(el.clientHeight); });
      ro.observe(el);
      this.vw.set(el.clientWidth); this.vh.set(el.clientHeight);
      this.zoomB = zoom<HTMLElement, unknown>()
        .scaleExtent(SCALE_EXTENT)
        // A strip, a roll or a form panel keeps its own pointer; a plain wheel pans (below), only ctrl + wheel zooms.
        .filter((e: Event & { ctrlKey?: boolean; button?: number }) => !(e.target as HTMLElement).closest('.nozoom') && (e.type !== 'wheel' || !!e.ctrlKey) && !e.button)
        .on('zoom', (e) => this.t.set({ x: e.transform.x, y: e.transform.y, k: e.transform.k }))
        .on('end', () => this.settle());
      select(el).call(this.zoomB).on('dblclick.zoom', null);
      this.ready.set(true);
    });
    // The URL names the view: go there. Animated after the first time; skipped when the board wrote the URL itself.
    // A later resize keeps the transform as it is.
    effect(() => {
      const L = this.L(), z = this.z(), at = this.at(), ready = this.ready();
      if (!L || !ready || !this.measured()) return;
      untracked(() => {
        const key = `${z}|${at}`;
        if (this.written === key) { this.written = null; return; }
        this.goTo(isLevel(z) ? z : 'decade', at || null, !this.first);
        this.first = false;
      });
    });
    // The pane stack and the `p` query stay in step, both ways.
    effect(() => {
      const p = this.p() || '';
      untracked(() => { this.writtenP = null; if (formatPanes(this.panel.stack()) !== p) this.panel.stack.set(parsePanes(p.split(',').filter(Boolean))); });
    });
    effect(() => {
      const s = formatPanes(this.panel.stack());
      untracked(() => { if ((this.p() || '') !== s && s !== this.writtenP) void this.router.navigate([], { relativeTo: this.route, queryParams: { p: s || null }, queryParamsHandling: 'merge' }); });
    });
    // The panel opens or closes: on a desktop the board column changes width, so the focus is re-centred in it;
    // on a phone the sheet covers the lower half, so the board shifts up by a quarter while it is open.
    effect(() => {
      const open = this.panel.isOpen(), ready = this.ready();
      untracked(() => {
        if (!ready || !this.measured() || open === this.wasOpen) return;
        const was = this.wasOpen;
        this.wasOpen = open;
        if (was === null) return;
        if (this.panel.narrow()) { const dy = (this.vh() / 4) * (open ? -1 : 1) / this.k(); select(this.boardEl().nativeElement).transition().duration(300).call(this.zoomB.translateBy, 0, dy); }
        else requestAnimationFrame(() => { const z = this.z(), at = this.at(); if (at) this.goTo(isLevel(z) ? z : 'decade', at, true); });
      });
    });
    effect(() => {
      const c = this.crumbs();
      this.title.setTitle(c.length && c[c.length - 1].label !== 'Trane' ? `${c[c.length - 1].label} · Trane` : 'Trane');
    });
  }

  /* ---------------- cells ---------------- */

  /** Which template a node shows at the current level: at the track level only the focused record shows its track. */
  cellOf(n: Node): Level {
    const z = this.level();
    if (n.kind === 'intro') return z === 'decade' ? 'decade' : 'stop';
    if (z === 'track') return n.id === this.focusId() && this.trackOf(n) ? 'track' : 'record';
    return z;
  }

  /** The authored width of a cell's content: its box at the level's scale, or the viewport on a phone. */
  inW(n: Node): number { return Math.min(n.w * UNIT * this.kc(), this.vw() - 24); }

  /** The track a record's cell shows at the track level: the one in the URL when it is this record's, else the featured track, else the first. */
  trackOf(n: Node): string | null {
    const r = n.r;
    if (!r?.album) return null;
    if (this.focusId() === n.id && this.focusTrack()) return this.focusTrack();
    return r.featured || this.data.lib()?.albums.find((a) => a.id === r.album)?.tracks[0]?.id || null;
  }

  /** The tap on a cell: one level in at the decade, the record at the stop, the track at the record. */
  goOf(n: Node): string | null {
    const z = this.level();
    if (n.kind === 'intro') return null;
    if (z === 'decade') return `stop:${n.id}`;
    if (z === 'stop') return n.row === 0 ? null : `record:${n.id}`;
    if (z === 'record') { const t = this.trackOf(n); return t ? `track:${atOf(n.id, t)}` : null; }
    return null;
  }

  /** The pane a cell opens: the intro's text at any level, the stop at the stop level. */
  paneOf(n: Node): string | null {
    if (n.kind === 'intro') return 'text:intro';
    return this.level() === 'stop' && n.row === 0 ? `stop:${n.id}` : null;
  }

  /** The `at` for a level pill: the record, or the track at the track level. */
  atFor(l: Level): string {
    const id = this.focusId();
    if (!id) return this.at() || 'intro';
    const n = this.L()!.byId.get(id)!;
    return l === 'track' ? atOf(id, this.trackOf(n)) : id;
  }

  /* ---------------- threads ---------------- */

  pathOf(l: Line): string { return l.points.map((p, i) => `${i ? 'L' : 'M'}${p.x * UNIT} ${(p.y - 0.05) * UNIT}`).join(''); }

  private clipKey(l: Line, i: number): string { return `thread:${l.thread.id}:${i}`; }
  playingClip(l: Line, i: number): boolean { return this.player.clip()?.key === this.clipKey(l, i) && !this.player.paused(); }

  /** A tap on a thread's knot plays the thread from that clip on, as the thread page does. Not at the decade level. */
  playThread(l: Line, i: number, e: Event): void {
    e.stopPropagation();
    if (this.level() === 'decade') return;
    if (this.player.clip()?.key === this.clipKey(l, i)) { this.player.toggle(); return; }
    void this.player.chain(l.thread.clips.slice(i).map((c, j) => ({ album: c.album, track: c.track, clip: { key: this.clipKey(l, i + j), start: c.start, end: c.end, label: `${l.thread.title} · ${c.label}` } })));
  }

  /* ---------------- taps ---------------- */

  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-go],[data-pane],[data-pop],a,button,.nozoom');
    if (!el || el.tagName === 'A' || el.classList.contains('nozoom')) return;
    const go = el.dataset['go'], pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'];
    // A return in the stop pane carries both: it refocuses the board and pushes the earlier stop's pane, in one entry.
    if (go) { const i = go.indexOf(':'); this.go(go.slice(0, i) as Level, go.slice(i + 1), pane ? [...this.panel.stack(), pane] : undefined); }
    else if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }

  /** Focus a node at a level: an entry in the history, and the move. With `panes`, the stack goes in the same entry. */
  go(z: Level, at: string, panes?: Pane[]): void {
    this.written = `${z}|${at}`;
    if (panes) { this.panel.stack.set(panes); this.writtenP = formatPanes(panes); }
    void this.router.navigate([], { relativeTo: this.route, queryParams: { z, at, ...(panes ? { p: formatPanes(panes) || null } : {}) }, queryParamsHandling: 'merge' });
    this.goTo(z, at, true);
  }

  /** Move the view to a node at a level. With no node, fit the whole board. */
  private goTo(z: Level, at: string | null, animate: boolean): void {
    const L = this.L()!, vw = this.vw(), vh = this.vh();
    const { record } = splitAt(at);
    const n = record ? L.byId.get(record) : null, band = at ? L.bands.find((b) => b.era.id === at) : null;
    let target: Transform;
    if (n) { const p = focusPoint(n, z, vh / (UNIT * K[z])); target = centreOn(p.x, p.y, K[z], vw, vh); }
    else if (band) target = centreOn(band.x + band.w / 2, L.height / 2 + TOP, Math.min(K[z], fitScale(band.w + 1, L.height, vw, vh, 0.6)), vw, vh);
    else { const k = fitScale(L.width, L.height, vw, vh); target = centreOn(L.width / 2, L.height / 2 + TOP, k, vw, vh); }
    const sel = select(this.boardEl().nativeElement), tr = zoomIdentity.translate(target.x, target.y).scale(target.k);
    if (animate) { this.moving++; sel.transition().duration(500).on('end interrupt', () => this.moving--).call(this.zoomB.transform, tr); }
    else this.zoomB.transform(sel, tr);
  }

  /** After a gesture: the level and the node under the centre go to the URL, in place of the current entry. */
  private settle(): void {
    if (this.settled) clearTimeout(this.settled);
    this.settled = setTimeout(() => {
      const L = this.L();
      if (!L || this.moving) return;
      const z = this.level(), c = centreOf(this.t(), this.vw(), this.vh());
      // An era stays the focus while its band holds the centre at the decade level.
      const band = z === 'decade' && this.z() === 'decade' ? L.bands.find((b) => b.era.id === this.at()) : null;
      if (band && c.x >= band.x && c.x <= band.x + band.w) return;
      const n = nearest(L, c.x, c.y, z === 'decade' || z === 'stop');
      if (!n) return;
      const at = z === 'track' && n.id === this.focusId() && this.focusTrack() ? atOf(n.id, this.focusTrack()) : z === 'track' ? atOf(n.id, this.trackOf(n)) : n.id;
      if (z === this.z() && at === this.at()) return;
      this.written = `${z}|${at}`;
      void this.router.navigate([], { relativeTo: this.route, queryParams: { z, at }, queryParamsHandling: 'merge', replaceUrl: true });
    }, 150);
  }

  /** A plain wheel pans, as on a design board; ctrl + wheel (a trackpad pinch) zooms through d3. */
  onWheel(e: WheelEvent): void {
    if (e.ctrlKey || !this.zoomB) return;
    e.preventDefault();
    const k = this.k(), m = e.deltaMode === 1 ? 16 : 1;
    this.zoomB.translateBy(select(this.boardEl().nativeElement), (-e.deltaX * m) / k, (-e.deltaY * m) / k);
  }
}
