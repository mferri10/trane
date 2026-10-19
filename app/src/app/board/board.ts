// The board: one surface with every record laid out as a node and every relation as a line, like a design board.
// Twelve stop clusters in recording order read like a page; the threads stand on a shelf and draw as curves when
// they are on; a focused classic shows its returns; an action on a record branches its tracks or its sources out as
// child nodes, and the neighbours move aside (d3-transition on the layout). Zoom is geometric: d3-zoom owns the
// gestures (wheel, drag, pinch), the surface is one `translate(x, y) scale(k)`, and a node shows more when it is
// large on screen. The URL carries the focus, the scale, the open branches, the threads on and the pane stack:
// `#/board?at=kind-of-blue&k=2.1&open=kind-of-blue:tracks&on=the-vamp&p=stop:kind-of-blue`. Every tap is an entry;
// a pan or a pinch rewrites the entry.

import { Component, ElementRef, afterNextRender, computed, effect, inject, input, resource, signal, untracked, viewChild } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { ActivatedRoute, Router } from '@angular/router';
import { select } from 'd3-selection';
import 'd3-transition';
import { zoom, zoomIdentity, type ZoomBehavior } from 'd3-zoom';
import { DataService } from '../core/data.service';
import { PlayerService } from '../core/player.service';
import type { Album, Thread } from '../core/types';
import { paneCrumbs, shortCite } from '../panel/focus';
import { PanelComponent } from '../panel/panel';
import { PanelService, formatPanes, parsePane, parsePanes, type Pane } from '../panel/panel.service';
import { UNIT, centre, crossPills, edgePath, fitBox, layout, nearest, returnPath, threadLines, type Action, type Branch, type Layout, type Line, type Node } from './layout';
import { IntroNodeComponent, PairingNodeComponent, RecordNodeComponent, SourceNodeComponent, ThreadNodeComponent, TrackNodeComponent } from './nodes';
import { FIT_MAX, SCALE_EXTENT, atOf, centreOf, centreOn, fitTransform, fmtK, formatOpen, isAction, parseView, splitAt, toggleOpen, type Transform } from './view';

interface Crumb { label: string; go?: string; pop?: number; on: boolean }
const LEVEL_PREFIX = /^(decade|stop|record|track):/;
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

@Component({
  selector: 'app-board',
  imports: [RecordNodeComponent, PairingNodeComponent, ThreadNodeComponent, IntroNodeComponent, TrackNodeComponent, SourceNodeComponent, PanelComponent],
  template: `
    <div class="focus-line">
      <div class="crumbs">@for (c of crumbs(); track $index) {@if (!$first) {<span class="sep">·</span>}<button type="button" [class.on]="c.on" [attr.data-go]="c.go" [attr.data-pop]="c.pop">{{ c.label }}</button>}</div>
      <button type="button" class="fit" data-fit title="Fit the whole board">Fit</button>
    </div>
    <div class="board" #board (wheel)="onWheel($event)">
      @if (S(); as S) {
        <div class="surface" [style.transform]="surface()" [style.width.px]="S.width * UNIT" [style.height.px]="S.height * UNIT">
          <svg class="under" [attr.viewBox]="'0 0 ' + S.width * UNIT + ' ' + S.height * UNIT" [style.width.px]="S.width * UNIT" [style.height.px]="S.height * UNIT">
            @for (b of S.bands; track b.era.id + ':' + $index) {
              @if (!b.empty) {<rect class="band" [class.on]="focusEra() === b.era.id" [attr.x]="b.x * UNIT" [attr.y]="b.y * UNIT" [attr.width]="b.w * UNIT" [attr.height]="b.h * UNIT" rx="10"/>}
              <text class="era-label" [class.empty]="b.empty" [attr.x]="(b.x + 0.2) * UNIT" [attr.y]="(b.y + 0.3) * UNIT" [attr.data-pane]="'text:' + b.era.id">{{ b.label }}@if (b.empty) { · no stop yet}</text>
            }
            @for (e of edges(); track e.key) {<path [class]="'edge ' + e.kind" [attr.d]="e.d"/>}
          </svg>
          @for (n of S.nodes; track n.id) {
            <div [class]="'node ' + n.kind" [class.focus]="n.id === focusId()" [class.avant]="n.r?.role === 'avant' && n.kind === 'record'" [class.small]="n.small" [class.on]="n.kind === 'thread' && isOn(n.thread!.id)"
              [attr.data-id]="n.id" [attr.data-go]="goOf(n)" [attr.data-pane]="paneOf(n)" [attr.data-thread]="n.thread?.id"
              [style.left.px]="n.x * UNIT" [style.top.px]="n.y * UNIT" [style.width.px]="n.w * UNIT" [style.height.px]="n.h * UNIT" [style.opacity]="n.o ?? 1">
              @switch (n.kind) {
                @case ('record') {<app-node-record [n]="n" [heard]="heard()" [focused]="n.id === focusId()" [px]="n.w * UNIT * k()"/>}
                @case ('pairing') {<app-node-pairing [n]="n"/>}
                @case ('thread') {<app-node-thread [n]="n" [on]="isOn(n.thread!.id)"/>}
                @case ('intro') {<app-node-intro [span]="span()"/>}
                @case ('track') {<app-node-track [n]="n" [heard]="heard()" [px]="n.w * UNIT * k()"/>}
                @case ('source') {<app-node-source [n]="n"/>}
              }
            </div>
          }
          @if (focusRecord(); as n) {
            <div class="acts" [attr.data-node]="n.id" [style.left.px]="n.x * UNIT" [style.top.px]="(n.y + n.h + 0.02) * UNIT">
              @if (n.r?.album) {<button type="button" data-act="tracks" [class.on]="isOpen(n.id, 'tracks')">Tracks</button>}
              <button type="button" [attr.data-pane]="'stop:' + n.stop">The stop</button>
              <button type="button" data-act="theory">Theory</button>
              @if (n.r?.album) {<button type="button" data-act="sources" [class.on]="isOpen(n.id, 'sources')">Sources</button>}
              @if (threadsOf(n).length) {<button type="button" data-act="threads" [class.on]="threadsOn(n)">Threads</button>}
            </div>
          }
          <svg class="over" [attr.viewBox]="'0 0 ' + S.width * UNIT + ' ' + S.height * UNIT" [style.width.px]="S.width * UNIT" [style.height.px]="S.height * UNIT">
            @for (p of pills(); track p.pairing.id) {
              <g class="pill" [attr.data-pane]="'pair:' + p.pairing.id" [attr.transform]="'translate(' + p.x * UNIT + ',' + p.y * UNIT + ')'">
                <rect x="-24" y="-11" width="48" height="22" rx="11"/><text text-anchor="middle" dominant-baseline="middle">+ Q</text><title>{{ p.pairing.title }}</title></g>
            }
            @for (r of returns(); track r.to) {
              <path class="return" [attr.d]="r.d"/>
              <circle class="return-mark" [attr.cx]="r.x * UNIT" [attr.cy]="r.y * UNIT" [attr.r]="4 / k()"><title>Heard before: {{ r.title }}</title></circle>
            }
            @for (l of lines(); track l.thread.id) {
              <path class="thread" [attr.d]="l.d"/>
              @for (p of l.points; track p.i) {
                <circle class="knot" [class.on]="playingClip(l, p.i)" [attr.cx]="p.x * UNIT" [attr.cy]="p.y * UNIT" [attr.r]="7 / k()" (click)="playThread(l, p.i, $event)">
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
    .focus-line { grid-column: 1 / -1; display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 8px 12px; border-bottom: 1px solid var(--rule); background: var(--surface); min-height: 44px; min-width: 0; }
    .crumbs { display: flex; align-items: center; gap: 6px; flex: 1; min-width: 0; overflow: hidden; white-space: nowrap; }
    .crumbs button { border: 0; background: none; padding: 6px 2px; cursor: pointer; font: 500 13px "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .crumbs button:last-child { flex-shrink: 0; }
    .crumbs button.on { color: var(--ink); }
    .crumbs .sep { color: var(--faint); }
    .fit { border: 1px solid var(--rule); background: none; border-radius: 999px; padding: 4px 10px; min-height: 30px; cursor: pointer; font: 500 11px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); flex: none; }
    .board { position: relative; overflow: hidden; touch-action: none; cursor: grab; background: var(--bg); user-select: none; -webkit-user-select: none; }
    .board:active { cursor: grabbing; }
    .surface { position: absolute; left: 0; top: 0; transform-origin: 0 0; will-change: transform; }
    .under, .over { position: absolute; left: 0; top: 0; overflow: visible; pointer-events: none; }
    .band { fill: color-mix(in srgb, var(--rule) 26%, transparent); }
    .band.on { fill: color-mix(in srgb, var(--accent) 8%, transparent); }
    .era-label { fill: var(--muted); font: 500 12px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; pointer-events: all; cursor: pointer; }
    .era-label.empty { fill: var(--faint); }
    .edge { fill: none; stroke: var(--faint); vector-effect: non-scaling-stroke; stroke-width: 1.5px; }
    .edge.spine { stroke-width: 2px; }
    .edge.cross { stroke-dasharray: 4 4; }
    .edge.branch { stroke: var(--accent); opacity: .6; }
    .node { position: absolute; cursor: pointer; border-radius: 6px; background: var(--surface); border: 1px solid var(--rule); box-shadow: var(--shadow); overflow: hidden; }
    .node.avant { border-left: 3px solid var(--accent); }
    .node.small { opacity: .92; }
    .node.intro { background: var(--ink); border-color: var(--ink); box-shadow: none; }
    .node.pairing { background: color-mix(in srgb, var(--surface) 70%, var(--bg)); }
    .node.thread.on { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 8%, var(--surface)); }
    .node.track, .node.source { border-color: color-mix(in srgb, var(--accent) 40%, var(--rule)); }
    .node.focus { outline: 2px solid var(--accent); outline-offset: 1px; }
    .acts { position: absolute; display: flex; gap: 4px; height: 18px; }
    .acts button { border: 1px solid var(--rule); background: var(--surface); border-radius: 999px; padding: 0 7px; cursor: pointer; font: 500 9px/16px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); white-space: nowrap; }
    .acts button.on { background: var(--accent); color: var(--accent-ink); border-color: var(--accent); }
    .pill { pointer-events: all; cursor: pointer; }
    .pill rect { fill: var(--surface); stroke: var(--rule); vector-effect: non-scaling-stroke; }
    .pill text { fill: var(--ink); font: 500 11px "Oswald", sans-serif; letter-spacing: .06em; }
    .return { fill: none; stroke: #b0471c; stroke-dasharray: 2 5; vector-effect: non-scaling-stroke; stroke-width: 1.8px; opacity: .9; }
    .return-mark { fill: #b0471c; }
    .thread { fill: none; stroke: var(--accent); stroke-linejoin: round; vector-effect: non-scaling-stroke; stroke-width: 2.5px; opacity: .6; }
    .knot { fill: var(--surface); stroke: var(--accent); vector-effect: non-scaling-stroke; stroke-width: 2.5px; pointer-events: all; cursor: pointer; }
    .knot.on { fill: var(--accent); }
    app-panel { grid-row: 2; grid-column: 2; }
    @media (max-width: 679px) {
      :host, :host(.panel-open) { grid-template-columns: minmax(0, 1fr) 0; }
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
  readonly UNIT = UNIT;

  /** The URL: the focused node, the scale, the open branches, the threads on, the pane stack. */
  readonly at = input<string>();
  readonly kq = input<string | undefined>(undefined, { alias: 'k' });
  readonly open = input<string>();
  readonly on = input<string>();
  readonly p = input<string>();

  private readonly boardEl = viewChild.required<ElementRef<HTMLElement>>('board');

  // The timeline and the trace load together; the trace is the heard marks.
  readonly load = resource({ loader: async () => { const [T, heard] = await Promise.all([this.data.timeline(), this.data.trace()]); return { T, heard }; } });
  readonly heard = computed(() => (this.load.hasValue() ? this.load.value().heard : null));
  readonly threads = computed<Thread[]>(() => this.data.lib()?.threads || []);
  readonly view = computed(() => parseView({ at: this.at(), k: this.kq(), open: this.open(), on: this.on() }));

  /** The albums loaded for a sources branch, by album id. */
  private readonly albums = signal<Map<string, Album>>(new Map());
  /** The open branches with their children: the tracks from the library, the sources from the album's literature. */
  readonly branches = computed<Branch[]>(() => {
    const T = this.load.hasValue() ? this.load.value().T : null, lib = this.data.lib();
    if (!T || !lib) return [];
    return this.view().open.map((o) => {
      const r = T.records.find((x) => x.id === o.node), album = r?.album;
      if (!album) return { ...o, items: [] };
      if (o.action === 'tracks') return { ...o, items: (lib.albums.find((a) => a.id === album)?.tracks || []).map((t, i) => ({ id: atOf(o.node, t.id), label: t.title, sub: String(i + 1), track: t.id })) };
      const lit = this.albums().get(album)?.literature || [], groups = new Map<string, typeof lit>();
      for (const e of lit) { const c = shortCite(e.cite) || e.cite; groups.set(c, [...(groups.get(c) || []), e]); }
      return { ...o, items: [...groups].map(([label, es], i) => ({ id: `src:${o.node}:${i}`, label, sub: `${es.length} excerpt${es.length === 1 ? '' : 's'}`, pane: `excerpt:${album}:${es[0].id}` })) };
    });
  });
  /** The layout the board moves to. */
  readonly L = computed(() => (this.load.hasValue() ? layout(this.load.value().T, this.branches(), this.data.lib() || {}) : null));
  /** The layout as drawn: the target, or the way there while a branch opens or folds. */
  readonly S = signal<Layout | null>(null);

  /** The zoom transform, as d3 reports it. */
  readonly t = signal<Transform>({ x: 0, y: 0, k: 1 });
  readonly k = computed(() => this.t().k);
  readonly surface = computed(() => { const { x, y, k } = this.t(); return `translate(${x}px, ${y}px) scale(${k})`; });
  readonly vw = signal(0);
  readonly vh = signal(0);
  private readonly measured = computed(() => this.vw() > 0 && this.vh() > 0);
  private readonly ready = signal(false);

  /** The focused node, from the URL. */
  readonly focusId = computed(() => { const at = this.at() || null, L = this.L(); return at && L?.byId.has(at) ? at : null; });
  readonly focusNode = computed(() => { const id = this.focusId(); return id ? this.S()?.byId.get(id) ?? null : null; });
  readonly focusRecord = computed(() => { const n = this.focusNode(); return n?.kind === 'record' ? n : null; });
  readonly focusStop = computed(() => this.focusNode()?.stop ?? null);
  readonly focusEra = computed(() => {
    const at = this.at() || null, L = this.L();
    if (!L) return null;
    if (at && L.bands.some((b) => b.era.id === at)) return at;
    const y = this.focusNode()?.r?.year;
    return y != null ? L.bands.find((b) => y >= b.era.from && (b.era.to == null || y <= b.era.to))?.era.id ?? null : null;
  });
  readonly span = computed(() => { const T = this.load.hasValue() ? this.load.value().T : null, ys = T?.records.filter((r) => r.role === 'classic').map((r) => r.year) || []; return ys.length ? `${Math.min(...ys)} → ${Math.max(...ys)}` : ''; });

  /** The lines of the layout as drawn: the spines, the further answers, the branches, the cross questions. */
  readonly edges = computed(() => { const S = this.S(); return S ? S.edges.map((e) => ({ key: `${e.kind}:${e.from}:${e.to}`, kind: e.kind, d: edgePath(e, S.byId) })) : []; });
  readonly pills = computed(() => { const S = this.S(); return S ? S.edges.filter((e) => e.kind === 'cross').flatMap((e) => crossPills(e, S.byId)) : []; });
  /** The threads on, as curves through their records. */
  readonly lines = computed<Line[]>(() => { const S = this.S(), on = this.view().on; return S ? threadLines(this.threads().filter((t) => on.includes(t.id)), S) : []; });
  /** The focused stop's returns: `stop/<id>.json` loads on focus. */
  private readonly stop = resource({ params: () => this.focusStop() || undefined, loader: ({ params: id }) => this.data.stop(id) });
  readonly returns = computed(() => {
    const S = this.S(), id = this.focusStop(), st = this.stop.hasValue() ? this.stop.value() : null;
    if (!S || !id || !st || st.id !== id) return [];
    const from = S.byId.get(id);
    if (!from) return [];
    const seen = new Set<string>();
    return (st.classic.returns || []).map((x) => (typeof x === 'string' ? x : x.id)).flatMap((to) => {
      const n = S.byId.get(to);
      if (!n || seen.has(to)) return [];
      seen.add(to);
      return [{ to, d: returnPath(from, n), x: n.x + n.w - 0.2, y: n.y + n.h, title: n.r?.title || to }];
    });
  });

  /** The focus line: the era, the record, the track or the thread. Each segment is a tap target. */
  readonly crumbs = computed<Crumb[]>(() => {
    const L = this.L(), n = this.focusNode(), era = this.focusEra(), id = this.focusId();
    const out: Crumb[] = [];
    if (era) { const e = L!.bands.find((b) => b.era.id === era)!.era; out.push({ label: e.title, go: era, on: !n }); }
    if (!n) { if (!era) out.push({ label: 'Trane', go: 'intro', on: true }); }
    else if (n.kind === 'intro') out.push({ label: 'Start here', go: 'intro', on: true });
    else if (n.kind === 'thread') out.push({ label: n.thread!.title, go: n.id, on: true });
    else if (n.r) {
      out.push({ label: n.r.title, go: n.r.id, on: n.kind === 'record' || n.kind === 'pairing' });
      if (n.kind === 'track' || n.kind === 'source') out.push({ label: n.item!.label, go: n.kind === 'track' ? n.id : undefined, on: true });
    }
    const panes = paneCrumbs(this.panel.stack(), this.panel.labels(), splitAt(id).record);
    if (panes.length) for (const c of out) c.on = false;
    return [...out, ...panes.map((c) => ({ label: c.label, pop: c.i, on: c.on }))];
  });

  private zoomB!: ZoomBehavior<HTMLElement, unknown>;
  /** The view this board wrote to the URL itself, so the URL effect does not move to it again. */
  private written: string | null = null;
  private lastKey: string | null = null;
  private writtenP: string | null = null;
  private settled: ReturnType<typeof setTimeout> | null = null;
  private first = true;
  /** Zoom animations in flight: an interrupted one ends too, and that end must not settle a half-way view. */
  private moving = 0;
  /** True since the last gesture (drag, pinch, wheel): only a gesture settles into the URL, never a move the board made. */
  private gesture = false;
  private wasOpen: boolean | null = null;

  constructor() {
    afterNextRender(() => {
      const el = this.boardEl().nativeElement;
      const ro = new ResizeObserver(() => { this.vw.set(el.clientWidth); this.vh.set(el.clientHeight); });
      ro.observe(el);
      this.vw.set(el.clientWidth); this.vh.set(el.clientHeight);
      this.zoomB = zoom<HTMLElement, unknown>()
        .scaleExtent(SCALE_EXTENT)
        // A strip keeps its own pointer; a plain wheel pans (below), only ctrl + wheel zooms.
        .filter((e: Event & { ctrlKey?: boolean; button?: number }) => !(e.target as HTMLElement).closest('.nozoom') && (e.type !== 'wheel' || !!e.ctrlKey) && !e.button)
        .on('zoom', (e) => { if (e.sourceEvent) this.gesture = true; this.t.set({ x: e.transform.x, y: e.transform.y, k: e.transform.k }); })
        .on('end', () => this.settle());
      select(el).call(this.zoomB).on('dblclick.zoom', null);
      this.ready.set(true);
    });
    // The layout changes (a branch opens or folds, a sources branch gets its children): the nodes move there over
    // 400 ms, a new child grows out of its parent. The first layout shows at once.
    effect(() => {
      const L = this.L();
      if (!L) return;
      untracked(() => {
        const from = this.S();
        if (!from || !this.ready()) { this.S.set(L); return; }
        const bandsFrom = new Map(from.bands.map((b, i) => [`${b.era.id}:${i}`, b]));
        const tween = (t: number) => {
          const nodes = L.nodes.map((n) => {
            const f = from.byId.get(n.id);
            if (f) return { ...n, x: lerp(f.x, n.x, t), y: lerp(f.y, n.y, t), w: lerp(f.w, n.w, t), h: lerp(f.h, n.h, t) };
            const p = n.parent ? from.byId.get(n.parent) : null;
            return p ? { ...n, x: lerp(p.x, n.x, t), y: lerp(p.y, n.y, t), o: t } : { ...n, o: t };
          });
          const bands = L.bands.map((b, i) => { const f = bandsFrom.get(`${b.era.id}:${i}`); return f ? { ...b, x: lerp(f.x, b.x, t), y: lerp(f.y, b.y, t), w: lerp(f.w, b.w, t), h: lerp(f.h, b.h, t) } : b; });
          this.S.set({ ...L, nodes, byId: new Map(nodes.map((n) => [n.id, n])), bands, width: lerp(from.width, L.width, t), height: lerp(from.height, L.height, t) });
        };
        select(this.boardEl().nativeElement).transition('reflow').duration(400).tween('layout', () => tween).on('end', () => this.S.set(L));
      });
    });
    // A sources branch needs the album's literature.
    effect(() => {
      const T = this.load.hasValue() ? this.load.value().T : null, open = this.view().open;
      if (!T) return;
      untracked(() => {
        for (const o of open) {
          const album = o.action === 'sources' ? T.records.find((r) => r.id === o.node)?.album : null;
          if (album && !this.albums().has(album)) void this.data.album(album).then((a) => this.albums.update((m) => new Map(m).set(album, a))).catch(() => null);
        }
      });
    });
    // The URL names the view: go there. Animated after the first time; skipped when the board wrote the URL itself.
    // The layout changes under a fit (a branch opened): fit again. A later resize keeps the transform as it is.
    effect(() => {
      const L = this.L(), at = this.at(), k = this.kq(), ready = this.ready();
      this.open(); this.on();
      if (!L || !ready || !this.measured()) return;
      untracked(() => {
        const key = this.keyOf(at, k, this.open(), this.on());
        if (this.written === key) { this.written = null; this.lastKey = key; return; }
        if (this.lastKey === key && k) return;
        this.lastKey = key;
        this.goTo(at || null, k ? Number(k) : null, !this.first);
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
        else requestAnimationFrame(() => { const at = this.at(), k = this.kq(); if (at) this.goTo(at, k ? Number(k) : null, true); });
      });
    });
    effect(() => {
      const c = this.crumbs();
      this.title.setTitle(c.length && c[c.length - 1].label !== 'Trane' ? `${c[c.length - 1].label} · Trane` : 'Trane');
    });
  }

  /* ---------------- nodes ---------------- */

  /** The tap on a node: a record or a track focuses itself, a pairing its classic. */
  goOf(n: Node): string | null {
    if (n.kind === 'record' || n.kind === 'track') return n.id;
    if (n.kind === 'pairing') return n.stop;
    return null;
  }
  /** The pane a node opens: the intro's text, a source's first excerpt. */
  paneOf(n: Node): string | null { return n.kind === 'intro' ? 'text:intro' : n.kind === 'source' ? n.item?.pane ?? null : null; }

  isOn(thread: string): boolean { return this.view().on.includes(thread); }
  isOpen(node: string, action: Action): boolean { return this.view().open.some((o) => o.node === node && o.action === action); }
  threadsOf(n: Node): Thread[] { const a = n.r?.album; return a ? this.threads().filter((t) => t.clips.some((c) => c.album === a)) : []; }
  threadsOn(n: Node): boolean { const ts = this.threadsOf(n); return ts.length > 0 && ts.every((t) => this.isOn(t.id)); }

  /* ---------------- threads ---------------- */

  private clipKey(l: Line, i: number): string { return `thread:${l.thread.id}:${i}`; }
  playingClip(l: Line, i: number): boolean { return this.player.clip()?.key === this.clipKey(l, i) && !this.player.paused(); }

  /** A tap on a thread's knot plays the thread from that clip on, as the thread pane does. */
  playThread(l: Line, i: number, e: Event): void {
    e.stopPropagation();
    if (this.player.clip()?.key === this.clipKey(l, i)) { this.player.toggle(); return; }
    void this.player.chain(l.thread.clips.slice(i).map((c, j) => ({ album: c.album, track: c.track, clip: { key: this.clipKey(l, i + j), start: c.start, end: c.end, label: `${l.thread.title} · ${c.label}` } })));
  }

  /* ---------------- taps ---------------- */

  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-act],[data-thread],[data-go],[data-pane],[data-pop],[data-fit],a,button,.nozoom');
    if (!el || el.tagName === 'A' || el.classList.contains('nozoom')) return;
    if (el.hasAttribute('data-fit')) { this.navigate({ at: null, k: null }, true); this.goTo(null, null, true); return; }
    const act = el.dataset['act'], thread = el.dataset['thread'], go = el.dataset['go']?.replace(LEVEL_PREFIX, ''), pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'];
    if (act) this.doAct(el.closest<HTMLElement>('[data-node]')!.dataset['node']!, act);
    else if (thread) this.toggleThread(thread);
    // A return in the stop pane carries both: it refocuses the board and pushes the earlier stop's pane, in one entry.
    else if (go) this.go(go, pane ? [...this.panel.stack(), pane] : undefined);
    else if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }

  /** An action on the focused record: a branch opens or folds, the theory opens over the stop, the threads switch on. */
  private doAct(node: string, act: string): void {
    const v = this.view(), n = this.L()?.byId.get(node);
    if (!n) return;
    if (isAction(act)) { this.navigate({ at: node, k: null, open: formatOpen(toggleOpen(v.open, node, act)) }, false); return; }
    if (act === 'theory') {
      const stop = n.stop!, rest = this.panel.stack().filter((x) => !((x.kind === 'stop' || x.kind === 'theory') && x.id === stop));
      this.panel.stack.set([...rest, { kind: 'stop', id: stop }, { kind: 'theory', id: stop }]);
      return;
    }
    if (act === 'threads') {
      const ts = this.threadsOf(n).map((t) => t.id), all = ts.every((t) => v.on.includes(t));
      const on = all ? v.on.filter((t) => !ts.includes(t)) : [...v.on, ...ts.filter((t) => !v.on.includes(t))];
      this.navigate({ on: on.length ? on.join(',') : null }, true);
    }
  }

  /** A tap on the shelf draws the thread and fits it, or folds it in place. */
  private toggleThread(id: string): void {
    const v = this.view(), on = v.on.includes(id) ? v.on.filter((t) => t !== id) : [...v.on, id];
    if (v.on.includes(id)) this.navigate({ on: on.length ? on.join(',') : null }, true);
    else this.navigate({ at: `thread:${id}`, k: null, on: on.join(',') }, false);
  }

  private keyOf(at: string | null | undefined, k: string | null | undefined, open: string | null | undefined, on: string | null | undefined): string {
    return [at || '', k || '', open || '', on || ''].join('|');
  }

  /** Write a view to the URL as an entry. `still`: the board does not move for it (the URL effect skips it). */
  private navigate(q: Partial<Record<'at' | 'k' | 'open' | 'on' | 'p', string | null>>, still: boolean, replace = false): void {
    const next = { at: this.at() ?? null, k: this.kq() ?? null, open: this.open() ?? null, on: this.on() ?? null, ...q };
    if (still) this.written = this.keyOf(next.at, next.k, next.open, next.on);
    void this.router.navigate([], { relativeTo: this.route, queryParams: q, queryParamsHandling: 'merge', replaceUrl: replace });
  }

  /** Focus a node: an entry in the history, and the move to fit it. With `panes`, the stack goes in the same entry. */
  go(at: string, panes?: Pane[]): void {
    if (panes) { this.panel.stack.set(panes); this.writtenP = formatPanes(panes); }
    this.navigate({ at, k: null, ...(panes ? { p: formatPanes(panes) || null } : {}) }, true);
    this.goTo(at, null, true);
  }

  /** Move the view: a node at a scale, or fitted with its cluster and branches; with no node, the whole board. */
  private goTo(at: string | null, k: number | null, animate: boolean): void {
    const L = this.L()!, vw = this.vw(), vh = this.vh();
    const n = at ? L.byId.get(at) : null, box = at ? fitBox(L, at, this.threads()) : null;
    let target: Transform;
    if (box && k) { const c = centre(n ?? box); target = centreOn(c.x, c.y, k, vw, vh); }
    else if (box) target = fitTransform(box, vw, vh, 0.25, n?.kind === 'track' || n?.kind === 'source' ? FIT_MAX : n?.kind === 'intro' ? 1 : 3);
    else target = fitTransform({ x: 0, y: 0, w: L.width, h: L.height }, vw, vh, 0, 1);
    const sel = select(this.boardEl().nativeElement), tr = zoomIdentity.translate(target.x, target.y).scale(target.k);
    this.gesture = false;
    if (animate) { this.moving++; sel.transition().duration(500).on('end interrupt', () => this.moving--).call(this.zoomB.transform, tr); }
    else this.zoomB.transform(sel, tr);
  }

  /** After a gesture: the node under the centre and the scale go to the URL, in place of the current entry. */
  private settle(): void {
    if (this.settled) clearTimeout(this.settled);
    this.settled = setTimeout(() => {
      const L = this.L();
      if (!L || this.moving || !this.gesture) return;
      const c = centreOf(this.t(), this.vw(), this.vh()), n = nearest(L, c.x, c.y), k = fmtK(this.k());
      if (!n || (n.id === this.at() && k === this.kq())) return;
      this.navigate({ at: n.id, k }, true, true);
    }, 150);
  }

  /** A plain wheel pans, as on a design board; ctrl + wheel (a trackpad pinch) zooms through d3. */
  onWheel(e: WheelEvent): void {
    if (e.ctrlKey || !this.zoomB) return;
    e.preventDefault();
    this.gesture = true;
    const k = this.k(), m = e.deltaMode === 1 ? 16 : 1;
    this.zoomB.translateBy(select(this.boardEl().nativeElement), (-e.deltaX * m) / k, (-e.deltaY * m) / k);
  }
}
