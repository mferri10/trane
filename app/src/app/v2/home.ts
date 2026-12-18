// The home of the new version at `#/v2` (trane-a98; docs/ux-map.md, "The home screen"). Marco: "Essentially, we have
// a map of records. We search for a record, the record gets found. We enter into it." One search box over the map of
// the records (pre-brief q1 A); a switch shows the plain list in its place. Under the box stand the job lines of the
// user who may ingest. The text of the box, the layer and the view are in the URL (`?q=`, `?layer=`, `?view=list`),
// so a step back from a record finds the screen as it was.
// The data is the v2 bundle: `records.json`, `map.json`, `search.json`. After an ingest the bundle moves under the
// app; the screen then loads its three files again, with no reload.

import { Component, computed, effect, inject, input, resource, signal, untracked } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { MarksService } from '../core/marks.service';
import { V2HeadComponent } from './head';
import { IngestService } from './ingest.service';
import { JobLineComponent } from './job-line';
import { V2MapComponent } from './map';
import { MAP_LAYERS, searchRecords } from './pure';
import type { MapLayer } from './pure';
import { V2RecordsComponent } from './records';
import { V2SearchComponent } from './search';
import { V2DataService } from './v2-data.service';
import type { V2Map, V2RecordLine, V2Search } from './types';

const URL_WAIT_MS = 250;

@Component({
  selector: 'app-v2-home',
  imports: [JobLineComponent, V2HeadComponent, V2MapComponent, V2RecordsComponent, V2SearchComponent],
  template: `
    <app-v2-head here="records"/>
    @if (data(); as d) {
      <app-v2-search [q]="text()" (qChange)="type($event)" [records]="d.records" [found]="found()" (go)="open($event)"/>
      @if (marks.library()) {
        @for (r of ingest.requests(); track r.id) {<app-job-line [r]="r"/>}
      }
      <div class="bar">
        @if (d.map && !asList()) {
          @for (l of layers; track l[0]) {<button type="button" class="pill" [attr.aria-pressed]="lay() === l[0]" (click)="set({ layer: l[0] === 'all' ? null : l[0] })">{{ l[1] }}</button>}
        }
        @if (d.map) {
          <span class="view">
            <button type="button" class="pill" [attr.aria-pressed]="!asList()" (click)="set({ view: null })">Map</button>
            <button type="button" class="pill" [attr.aria-pressed]="asList()" (click)="set({ view: 'list' })">List</button>
          </span>
        }
      </div>
      @if (d.map && !asList()) {
        <p class="legend" aria-label="What a line means">
          <span class="al"><i></i>Alike</span><span class="op"><i></i>Apart</span><span class="bo"><i></i>Alike and apart</span><span class="sl"><i></i>One leader</span>
        </p>
        <app-v2-map [points]="d.map.points" [lines]="d.map.lines" [records]="d.records" [layer]="lay()" [hits]="hits()"/>
      } @else {
        <app-v2-records [list]="d.records"/>
      }
    } @else if (load.error()) {<div class="loading">The records of the new version are not here yet.</div>} @else {<div class="loading caps">Loading…</div>}
  `,
  styles: `
    :host { display: block; max-width: 1100px; margin: 0 auto; padding: 20px 20px 64px; }
    .bar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 0 0 8px; }
    .bar .pill { min-height: 34px; padding: 5px 12px; }
    .view { margin-left: auto; display: flex; gap: 6px; }
    .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; font: 400 11px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); margin: 0 0 6px; }
    .legend i { display: inline-block; width: 22px; height: 0; border-top: 2.5px solid; vertical-align: middle; margin-right: 6px; }
    .legend .al i { border-color: var(--alike); } .legend .op i { border-color: var(--apart); }
    .legend .bo i { border-top: 2.5px solid var(--alike); border-bottom: 2.5px solid var(--apart); height: 3px; }
    .legend .sl i { border-color: var(--faint); border-top-width: 1.5px; }
    @media (max-width: 679px) { :host { padding: 16px 16px 48px; } }
  `,
})
export class V2HomeComponent {
  private readonly v2 = inject(V2DataService);
  private readonly router = inject(Router);
  readonly marks = inject(MarksService);
  readonly ingest = inject(IngestService);
  /** `?q=`, `?layer=`, `?view=`. */
  readonly q = input<string>();
  readonly layer = input<string>();
  readonly view = input<string>();

  readonly layers = MAP_LAYERS;
  /** An older bundle has no map or no search file: the list and the search by title still work. */
  readonly load = resource({
    params: () => this.v2.epoch(),
    loader: async () => {
      const [records, map, index] = await Promise.all([this.v2.records(), this.v2.map().catch(() => null), this.v2.searchIndex().catch(() => null)]);
      return { records, map, index };
    },
  });
  /** The last files read: the screen keeps them while a new bundle loads, so the map does not blink. */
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
  readonly asList = computed(() => this.view() === 'list');

  constructor() {
    inject(Title).setTitle('Records · Trane');
    effect(() => {
      const q = this.q() ?? '';
      untracked(() => { if (q !== this.wrote && q !== this.text()) this.text.set(q); this.wrote = null; });
    });
    effect(() => { if (this.load.hasValue()) this.last.set(this.load.value()); });
    // The job lines belong to the user who may ingest.
    effect(() => { if (this.marks.library()) this.ingest.load(); });
  }

  type(v: string): void {
    this.text.set(v);
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => { this.wrote = v; this.set({ q: v.trim() ? v : null }); }, URL_WAIT_MS);
  }

  set(queryParams: Record<string, string | null>): void {
    void this.router.navigate([], { queryParams, queryParamsHandling: 'merge', replaceUrl: true });
  }

  open(id: string): void { void this.router.navigate(['/v2/record', id]); }
}
