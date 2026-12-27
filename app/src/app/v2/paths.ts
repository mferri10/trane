// The paths at `#/v2/paths` and `#/v2/paths/<id>`, one page (trane-a99, trane-a111; docs/ux-map.md, "The paths"). Marco:
// "We need filters/visual separation between player-driven, stem-driven, concept-driven paths. And a better way of
// visualizing the years we hit."
// A path is a short chain of clips that follows one thing across records. The paths stand in groups by what they follow,
// one row each, on ONE line of years: the covers of a path stand at their years, with their numbers in the order of the
// path. The axis is fixed for the whole library; a busy year is wide and an empty one is next to nothing, so every cover
// stands at its true year (`yearLine`). On a narrow page there is no axis: a row shows its covers from the earliest to
// the latest, with the year under each.
// A click on a row opens the path under the line (`path.ts`). The page hosts the panel as the record page does.

import { Component, computed, effect, inject, input, resource, signal, untracked, viewChild } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { PlayerService } from '../core/player.service';
import { fmtDay } from '../page/pure';
import { PanelComponent } from '../panel/panel';
import { PanelService, parsePane } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { CoverDirective } from '../shared/cover';
import { DuoDirective } from './duo';
import { V2HeadComponent } from './head';
import { V2PathComponent } from './path';
import { PathsModeComponent } from './paths-mode';
import { lane, pathChange, pathGroups, pathRunKey, pathSpan, yearLine } from './path-pure';
import { V2DataService } from './v2-data.service';
import type { V2PathFile, V2PathLine, V2RecordLine } from './types';

@Component({
  selector: 'app-v2-paths',
  imports: [CoverDirective, DuoDirective, PanelComponent, PathsModeComponent, V2HeadComponent, V2PathComponent],
  template: `
    <div class="page">
      <app-v2-head here="paths"/>
      <div class="wide">
        <div class="headline">
          <h1>Paths</h1>
          <app-paths-mode here="paths"/>
          <p>One thing followed across records, in clips of about 30 seconds or in whole tracks. Each row is a path; each cover stands at the year it was recorded.</p>
          @if (groups().length > 1) {
            <div class="pills" role="group" aria-label="What a path follows">
              <button type="button" class="pill" [attr.aria-pressed]="!only()" (click)="filter(null)">All<i>{{ count() }}</i></button>
              @for (g of groups(); track g.kind) {<button type="button" class="pill" [attr.aria-pressed]="only() === g.kind" (click)="filter(g.kind)">{{ g.pill }}<i>{{ g.rows.length }}</i></button>}
            </div>
          }
        </div>
        @if (data(); as d) {
          @if (!d.paths.length) {<p class="none muted">No path yet.</p>} @else {
            <div class="chart" [style.--total]="line().total">
              <div class="axis" aria-hidden="true"><span></span><div class="ticks">@for (c of line().cols; track c.year) {<span [class.bare]="!c.hit" [style.left.%]="c.x">{{ c.hit ? c.year : '’' + ('' + c.year).slice(2) }}</span>}</div></div>
              <div class="rulers" aria-hidden="true">@for (c of line().cols; track c.year) {<i [style.left.%]="c.x"></i>}</div>
              @for (g of groups(); track g.kind) {
                @if (!only() || only() === g.kind) {
                  <section [attr.aria-label]="g.name">
                    <div class="kind"><h2 class="plate ink">{{ g.name }}</h2><span>{{ g.what }}</span></div>
                    @for (p of g.rows; track p.id) {
                      <a class="row" [class.on]="p.id === id()" [href]="'#/v2/paths/' + p.id + (only() ? '?kind=' + only() : '')" [attr.aria-current]="p.id === id() ? 'true' : null" (click)="again($event, p.id)">
                        <span class="l"><b>{{ p.title }}</b><span class="num">{{ p.span }}@if (p.changed) {<em> · changed on {{ p.changed }}</em>}</span></span>
                        <span class="lane" aria-hidden="true">
                          <i class="run" [style.left.%]="p.lane[0]?.x ?? 0" [style.width.%]="(p.lane.at(-1)?.x ?? 0) - (p.lane[0]?.x ?? 0)"></i>
                          @for (s of p.lane; track s.i) {
                            <span class="cov" [class.now]="now()?.id === p.id && now()?.at === s.i" [style.left.%]="s.x" [title]="s.title">
                              <span [appDuo]="p.id === id()"><img [appCover]="s.record" [size]="52" alt="" loading="lazy"></span><em class="num">{{ s.i + 1 }}</em><small class="num">{{ s.year }}</small>
                            </span>
                          }
                        </span>
                      </a>
                    }
                  </section>
                }
              }
            </div>
            @if (id(); as id) {<app-v2-path [id]="id" (ready)="opened($event)"/>}
          }
        } @else if (load.error()) {
          <p class="none muted">The paths did not load</p>
        } @else {
          <p class="none muted caps">Loading…</p>
        }
      </div>
    </div>
    <app-panel/>
  `,
  styles: `
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "page panel"; align-items: start; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    .page { grid-area: page; min-width: 0; padding-bottom: 90px; container: paths / inline-size; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    app-v2-head { padding: 16px 28px 12px; }
    .wide { max-width: 1640px; margin: 0 auto; padding: 0 28px; }
    .headline { display: flex; align-items: end; flex-wrap: wrap; gap: 14px 30px; margin: 28px 0 20px; }
    h1 { font: 600 92px/.95 "Oswald", sans-serif; letter-spacing: -.01em; text-transform: uppercase; margin: 0; }
    .headline p { margin: 0 0 6px; max-width: 48ch; flex: 1 1 340px; font-size: 17px; line-height: 1.4; color: var(--muted); }
    .pills { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 8px auto; }
    .none { padding: 60px 0; text-align: center; }

    /* The line: the names on the left, the years on the right. --cv is the size of a cover: the room that the line has
       for one, between 34 and 52 px. */
    .chart { --names: 330px; position: relative; border-top: 2px solid var(--ink); }
    .axis { position: sticky; top: var(--bar-h, 0px); z-index: 5; display: grid; grid-template-columns: var(--names) minmax(0, 1fr); background: var(--paper); border-bottom: 1px solid var(--ink); }
    .ticks { position: relative; height: 34px; }
    .ticks span { position: absolute; bottom: 5px; transform: translateX(-50%); font: 500 15px "Oswald", sans-serif; letter-spacing: .04em; }
    .ticks .bare { font-size: 12.5px; color: var(--muted); bottom: 6px; }
    .rulers { position: absolute; left: var(--names); right: 0; top: 0; bottom: 0; pointer-events: none; } .rulers i { position: absolute; top: 34px; bottom: 0; border-left: 1px solid var(--rule); }
    .kind { position: relative; display: flex; align-items: center; flex-wrap: wrap; gap: 4px 12px; padding: 24px 0 8px; }
    .kind h2 { margin: 0; font-size: 14px; } .kind > span { font-size: 15.5px; color: var(--muted); background: var(--paper); padding-right: 8px; }
    .row { position: relative; display: grid; grid-template-columns: var(--names) minmax(0, 1fr); align-items: center; min-height: 76px; border-top: 1px solid var(--rule); color: inherit; text-decoration: none; }
    .l { padding: 9px 18px 8px 14px; }
    .l b { display: block; font: 600 18px/1.12 "Oswald", sans-serif; text-transform: uppercase; }
    .l > span { display: block; margin-top: 4px; font: 500 12px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
    .l em { font-style: normal; color: var(--accent); }
    .lane { position: relative; display: block; height: 76px; container-type: inline-size; }
    .run { position: absolute; top: 50%; margin-top: -1.5px; border-top: 3px solid var(--ink); }
    .cov { --cv: clamp(34px, calc(54 / var(--total) * 100cqi - 2px), 52px); position: absolute; top: 50%; width: var(--cv); height: var(--cv); margin: calc(var(--cv) / -2) 0 0 calc(var(--cv) / -2); box-shadow: 0 0 0 1.5px var(--ink); transition: transform .15s; }
    .cov .duo { width: 100%; height: 100%; }
    .cov em { position: absolute; left: -1.5px; top: -1.5px; padding: 2px 4px 1px; font: 500 11.5px/1 "Oswald", sans-serif; background: var(--ink); color: var(--paper); }
    .cov.now em { background: var(--cyan); color: var(--on-cyan); box-shadow: 0 0 0 1.5px var(--ink); }
    .cov small { display: none; }
    .row.on { background: color-mix(in srgb, var(--cyan) 18%, var(--paper)); box-shadow: inset 5px 0 0 0 var(--ink); }
    @media (hover: hover) {
      .row:hover { background: color-mix(in srgb, var(--cyan) 18%, var(--paper)); }
      .row:hover .duo { background: #fff; } .row:hover .duo img { filter: none; }
      .cov:hover { transform: scale(1.7); z-index: 3; }
    }
    @media (prefers-reduced-motion: reduce) { .cov { transition: none; } }

    @container paths (max-width: 1399px) { .chart { --names: 270px; } .l b { font-size: 16.5px; } .ticks .bare { display: none; } .ticks span { font-size: 14px; } }
    /* No room for the axis: the covers in a row, the year under each. */
    @container paths (max-width: 1049px) {
      .axis, .rulers, .run { display: none; }
      .row { display: block; padding: 12px 0 14px; } .row.on { box-shadow: -10px 0 0 0 color-mix(in srgb, var(--cyan) 18%, var(--paper)), 10px 0 0 0 color-mix(in srgb, var(--cyan) 18%, var(--paper)), -14px 0 0 0 var(--ink); }
      .l { padding: 0; display: block; } .l b { font-size: 19px; }
      .lane { display: flex; flex-wrap: wrap; gap: 10px 8px; height: auto; margin-top: 10px; padding: 1.5px; }
      .cov { --cv: 54px; position: relative; left: auto !important; top: auto; margin: 0 0 18px; }
      .cov small { display: block; position: absolute; top: 100%; left: 0; right: 0; margin-top: 4px; text-align: center; font: 500 12.5px/1 "Oswald", sans-serif; letter-spacing: .04em; color: var(--ink); }
      .cov:hover { transform: none; }
    }
    @container paths (max-width: 719px) {
      app-v2-head { padding: 12px 16px 10px; }
      .wide { padding: 0 16px; } .headline { margin: 20px 0 16px; } h1 { font-size: 60px; }
      .headline p { font-size: 16px; } .pills { margin: 4px 0 0; }
    }
  `,
  host: { '(click)': 'onClick($event)', '(document:keydown)': 'onKey($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class V2PathsComponent {
  private readonly v2 = inject(V2DataService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  readonly panel = inject(PanelService);
  readonly player = inject(PlayerService);

  /** The URL: the open path, the filter, the pane stack. */
  readonly id = input<string>();
  readonly kind = input<string>();
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  /** The paths file may be absent in an older bundle. The records give the covers and the years. */
  readonly load = resource({
    params: () => this.v2.epoch(),
    loader: async () => { const [paths, records] = await Promise.all([this.v2.paths(), this.v2.records()]); return { paths, records: new Map<string, V2RecordLine>(records.map((r) => [r.id, r])) }; },
  });
  /** The last list stays in sight while a new bundle loads. */
  readonly data = signal<{ paths: V2PathLine[]; records: Map<string, V2RecordLine> } | null>(null);

  private years(p: V2PathLine): (number | null)[] { return p.records.map((r) => this.data()?.records.get(r)?.year ?? null); }
  readonly line = computed(() => { const d = this.data(); return yearLine(d ? [...d.records.values()].map((r) => r.year) : [], (d?.paths ?? []).map((p) => this.years(p))); });
  readonly groups = computed(() => {
    const d = this.data(), line = this.line();
    return pathGroups(d?.paths ?? []).map(({ paths, ...g }) => ({
      ...g,
      rows: paths.map((p) => {
        const c = pathChange(p);
        return { id: p.id, title: p.title, span: pathSpan(p), changed: c?.grew ? fmtDay(c.day) : '',
                 lane: lane(line, this.years(p)).map((s) => ({ ...s, record: p.records[s.i], title: `${d?.records.get(p.records[s.i])?.title ?? ''} · ${s.year}` })) };
      }),
    }));
  });
  readonly count = computed(() => this.data()?.paths.length ?? 0);
  /** The kind that the filter keeps; a kind with no path is no filter. */
  readonly only = computed(() => this.groups().find((g) => g.kind === this.kind())?.kind ?? null);

  /** The path that the player runs, and its step: its cover is marked on the line. */
  readonly now = computed(() => {
    const r = this.player.run(), p = r && this.data()?.paths.find((x) => pathRunKey(x.id) === r.key);
    return r && p ? { id: p.id, at: p.tracks.indexOf(`${r.items[r.at].album}/${r.items[r.at].track}`) } : null;
  });

  private readonly deck = viewChild(V2PathComponent);
  /** False until the page showed its first state: a link to a path lands on it at once, a later click glides. */
  private entered = false;

  constructor() {
    effect(() => { if (this.load.hasValue()) this.data.set(this.load.value()); });
    effect(() => {
      const id = this.id();
      untracked(() => { if (!id) { this.title.setTitle('Paths · Trane'); if (!this.entered) window.scrollTo({ top: 0, behavior: 'instant' }); this.entered = true; } });
    });
  }

  /** A path stands on the page under the line. */
  opened(v: V2PathFile): void {
    this.title.setTitle(`${v.path.title} · Paths · Trane`);
    const smooth = this.entered;
    this.entered = true;
    requestAnimationFrame(() => this.deck()?.land(smooth));
  }

  /** A click on the row of the open path goes to it again; the URL does not move. */
  again(e: MouseEvent, id: string): void {
    if (id !== this.id() || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    this.deck()?.land(true);
  }

  filter(kind: string | null): void { void this.router.navigate([], { queryParams: { kind }, queryParamsHandling: 'merge', replaceUrl: true }); }

  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-pane],[data-pop]');
    if (!el) return;
    const pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'];
    if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }

  /** Space plays or pauses the player while it runs the open path. */
  onKey(e: KeyboardEvent): void {
    if (e.code !== 'Space' || e.target !== document.body || !this.id()) return;
    if (this.player.run()?.key !== pathRunKey(this.id()!)) return;
    e.preventDefault();
    this.player.toggle();
  }
}
