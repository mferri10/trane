// The home of the new version at `#/v2` (trane-a98, trane-a109; docs/ux-map.md, "The home screen"). Marco:
// "Essentially, we have a map of records. We search for a record, the record gets found. We enter into it." And: "The
// landing page with graph should always be full bleed depending on the screen."
// The screen is the board, under a head that stays: the bar of the pages, the search box, the layers. Under the box
// stand the job lines of the user who may ingest. A switch in a corner picks the arrangement: Constellation, By year,
// or List (the plain list of the records, with the ✓ of a record the user marked). A wide window opens on the
// constellation; a phone opens on the list, and the board is one tap away (pre-brief q1 B).
// The text of the box, the layer, the arrangement and the record in focus are in the URL (`?q=`, `?layer=`, `?view=`,
// `?sel=`), so a step back from a record finds the screen as it was.
// The data is the v2 bundle: `records.json`, `map.json`, `search.json`. After an ingest the bundle moves under the
// app; the screen then loads its three files again, with no reload. A bundle with no places for the board (older than
// trane-a109) shows the list only.

import { Component, ElementRef, OnDestroy, afterNextRender, computed, effect, inject, input, resource, signal, untracked, viewChild } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { MarksService } from '../core/marks.service';
import { V2HeadComponent } from './head';
import { IngestService } from './ingest.service';
import { JobLineComponent } from './job-line';
import { V2MapComponent } from './map';
import { MAP_LAYERS, mapLines, searchRecords } from './pure';
import type { MapLayer } from './pure';
import { V2RecordsComponent } from './records';
import { V2SearchComponent } from './search';
import { V2DataService } from './v2-data.service';
import type { V2Map, V2RecordLine, V2Search } from './types';

const URL_WAIT_MS = 250;
/** Under this width the screen is a phone: the list first, the board turned, the sheet from the bottom. */
const PHONE = '(max-width: 720px)';
type View = 'board' | 'years' | 'list';

@Component({
  selector: 'app-v2-home',
  imports: [JobLineComponent, V2HeadComponent, V2MapComponent, V2RecordsComponent, V2SearchComponent],
  template: `
    <header class="top" #top>
      <app-v2-head here="board"/>
      @if (data(); as d) {
        <div class="row2">
          <app-v2-search [q]="text()" (qChange)="type($event)" [records]="d.records" [found]="found()" [board]="onBoard()" (go)="focus($event)" (show)="showHits()"/>
          @if (onBoard()) {
            <div class="pills" role="group" aria-label="The layers of the connections">
              @for (l of layers(); track l.id) {<button type="button" class="pill" [attr.aria-pressed]="lay() === l.id" (click)="set({ layer: l.id === 'all' ? null : l.id })">{{ l.name }}<i>{{ l.n }}</i></button>}
            </div>
          }
        </div>
        @if (marks.library() && ingest.requests().length) {
          <div class="jobs">@for (r of ingest.requests(); track r.id) {<app-job-line [r]="r"/>}</div>
        }
      }
    </header>
    @if (data(); as d) {
      @if (onBoard() && d.map) {
        <app-v2-map [map]="d.map" [records]="d.records" [layer]="lay()" [hits]="hits()" [years]="now() === 'years'" [phone]="phone()" [top]="inset().bottom"
                    [sel]="sel() ?? null" (selChange)="set({ sel: $event })" (clear)="type('')"/>
      } @else {
        <main class="list" [style.padding-top.px]="inset().height + 18"><app-v2-records [list]="d.records" [hits]="hits()"/></main>
      }
      @if (hasBoard()) {
        <div class="mode" role="group" aria-label="The arrangement of the records">
          <button type="button" class="pill" [attr.aria-pressed]="now() === 'board'" (click)="show('board')">Constellation</button>
          <button type="button" class="pill" [attr.aria-pressed]="now() === 'years'" (click)="show('years')">By year</button>
          <button type="button" class="pill" [attr.aria-pressed]="now() === 'list'" (click)="show('list')">List</button>
          @if (onBoard()) {<button type="button" class="pill whole" (click)="board()?.whole()">Whole board</button>}
        </div>
      }
    } @else if (load.error()) {<div class="loading wait">The records of the new version are not here yet.</div>} @else {<div class="loading wait caps">Loading…</div>}
  `,
  styles: `
    :host { display: block; }
    /* the head: solid, with the search and the layers */
    .top { position: fixed; left: 0; right: 0; top: var(--bar-h, 0px); z-index: 40; background: var(--paper); border-bottom: 2px solid var(--ink); padding-bottom: 14px; }
    app-v2-head { padding: 16px 28px 0; border-bottom: 0; }
    .row2 { display: flex; gap: 22px; align-items: center; margin: 14px 28px 0; }
    app-v2-search { flex: 1; max-width: 760px; min-width: 0; }
    .pills { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    .jobs { margin: 14px 28px 0; max-width: 760px; }
    .jobs app-job-line:last-child { margin-bottom: 0; }
    .list { padding: 0 28px 96px; }
    .wait { padding-top: 220px; }
    /* the switch of the arrangement, in the corner; it keeps clear of the sheet */
    .mode { position: fixed; right: calc(24px + var(--sheet, 0px)); bottom: 18px; z-index: 20; display: flex; gap: 8px; transition: right .45s cubic-bezier(.22, .8, .24, 1); }
    .mode .pill { cursor: pointer; }
    @media (max-width: 720px) {
      .top { padding-bottom: 10px; }
      app-v2-head { padding: 10px 14px 0; }
      .row2 { display: block; margin: 10px 14px 0; }
      app-v2-search { max-width: none; }
      .pills { flex-wrap: nowrap; overflow-x: auto; margin: 12px -14px 0; padding: 0 14px; scrollbar-width: none; }
      .pills::-webkit-scrollbar { display: none; }
      .pills .pill { flex: none; }
      .jobs { margin: 10px 14px 0; }
      .list { padding: 0 14px 84px; }
      .mode { right: 12px; left: 12px; bottom: 12px; gap: 6px; justify-content: flex-end; }
      .mode .pill { padding: 7px 9px 6px; font-size: 11px; letter-spacing: .1em; }
      :host-context(.sheet-up) .mode { display: none; }
    }
    @media (prefers-reduced-motion: reduce) { .mode { transition: none; } }
  `,
})
export class V2HomeComponent implements OnDestroy {
  private readonly v2 = inject(V2DataService);
  private readonly router = inject(Router);
  readonly marks = inject(MarksService);
  readonly ingest = inject(IngestService);
  /** `?q=`, `?layer=`, `?view=`, `?sel=`. */
  readonly q = input<string>();
  readonly layer = input<string>();
  readonly view = input<string>();
  readonly sel = input<string>();

  private readonly top = viewChild.required<ElementRef<HTMLElement>>('top');
  readonly board = viewChild(V2MapComponent);

  /** An older bundle has no map or no search file: the list and the search by title still work. */
  readonly load = resource({
    params: () => this.v2.epoch(),
    loader: async () => {
      const [records, map, index] = await Promise.all([this.v2.records(), this.v2.map().catch(() => null), this.v2.searchIndex().catch(() => null)]);
      return { records, map, index };
    },
  });
  /** The last files read: the screen keeps them while a new bundle loads, so the board does not blink. */
  private readonly last = signal<{ records: V2RecordLine[]; map: V2Map | null; index: V2Search | null } | null>(null);
  readonly data = this.last.asReadonly();

  /** The text of the box. The URL follows it a moment later; a text that comes from the URL (a link, a step back)
   * is taken unless it is the one this screen wrote. */
  readonly text = signal('');
  private wrote: string | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;

  readonly found = computed(() => { const d = this.data(); return d ? searchRecords(this.text(), d.records, d.index) : []; });
  readonly hits = computed(() => (this.text().trim() ? new Set(this.found().map((f) => f.id)) : null));
  readonly lay = computed<MapLayer>(() => (MAP_LAYERS.find((l) => l[0] === this.layer())?.[0] ?? 'all'));
  /** The pills of the layers, each with the number of lines the board draws on it. */
  readonly layers = computed(() => { const lines = this.data()?.map?.lines ?? []; return MAP_LAYERS.map(([id, name]) => ({ id, name, n: mapLines(lines, id).length })); });

  private readonly media = typeof matchMedia === 'function' ? matchMedia(PHONE) : null;
  readonly phone = signal(!!this.media?.matches);
  private readonly onMedia = (): void => this.phone.set(!!this.media?.matches);
  /** The bundle has the places of the board. */
  readonly hasBoard = computed(() => !!this.data()?.map?.places);
  /** The arrangement that shows. With none in the URL: the constellation, or the list on a phone. */
  readonly now = computed<View>(() => {
    if (!this.hasBoard()) return 'list';
    const v = this.view();
    return v === 'list' || v === 'years' || v === 'board' ? v : this.phone() ? 'list' : 'board';
  });
  readonly onBoard = computed(() => this.now() !== 'list');

  /** Where the head ends: its height (the list starts under it) and its lower edge in the window (the board's). */
  readonly inset = signal({ height: 132, bottom: 132 });
  private readonly observer = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => this.measure()) : null;
  private wantHits = false;

  constructor() {
    inject(Title).setTitle('Board · Trane');
    effect(() => {
      const q = this.q() ?? '';
      untracked(() => { if (q !== this.wrote && q !== this.text()) this.text.set(q); this.wrote = null; });
    });
    effect(() => { if (this.load.hasValue()) this.last.set(this.load.value()); });
    // The job lines belong to the user who may ingest.
    effect(() => { if (this.marks.library()) this.ingest.load(); });
    // "See them on the board" from the list: the board is there one render later.
    effect(() => { const b = this.board(); untracked(() => { if (b && this.wantHits) { this.wantHits = false; b.showHits(); } }); });
    this.media?.addEventListener('change', this.onMedia);
    afterNextRender(() => {
      this.measure();
      this.observer?.observe(this.top().nativeElement);
      // The player bar stands over the head when a track is loaded: the head then starts lower.
      const bar = document.querySelector('app-player-bar');
      if (bar) this.observer?.observe(bar);
    });
  }

  ngOnDestroy(): void {
    this.observer?.disconnect();
    this.media?.removeEventListener('change', this.onMedia);
    if (this.timer) clearTimeout(this.timer);
  }

  private measure(): void {
    const r = this.top().nativeElement.getBoundingClientRect(), now = { height: Math.round(r.height), bottom: Math.round(r.bottom) };
    if (now.height !== this.inset().height || now.bottom !== this.inset().bottom) this.inset.set(now);
  }

  type(v: string): void {
    this.text.set(v);
    if (this.timer) clearTimeout(this.timer);
    // A new text drops the record in focus: the board shows what the text finds.
    this.timer = setTimeout(() => { this.wrote = v; this.set({ q: v.trim() ? v : null, ...(v.trim() && this.sel() ? { sel: null } : {}) }); }, URL_WAIT_MS);
  }

  set(queryParams: Record<string, string | null>): void {
    void this.router.navigate([], { queryParams, queryParamsHandling: 'merge', replaceUrl: true });
  }

  /** The arrangement of the switch. The one a screen opens on needs no word in the URL. */
  show(v: View): void {
    const plain = this.phone() ? 'list' : 'board';
    this.set({ view: v === plain ? null : v, ...(v === 'list' ? { sel: null } : {}) });
  }

  /** Put a record in focus on the board (the first row on Enter, or "On the board" of a row). */
  focus(id: string): void {
    this.set({ sel: id, ...(this.onBoard() ? {} : { view: this.phone() ? 'board' : null }) });
  }

  /** "See them on the board": the records the text found, on the board. */
  showHits(): void {
    const b = this.board();
    if (this.onBoard() && b) { if (this.sel()) this.set({ sel: null }); b.showHits(); return; }
    this.wantHits = true;
    this.set({ view: this.phone() ? 'board' : null, sel: null });
  }
}
