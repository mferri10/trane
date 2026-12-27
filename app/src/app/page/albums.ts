// The Albums tab at `#/albums?p=<panes>` (docs/ux-map.md, "The Albums tab"; trane-a71). A short head (the brand, the
// tab bar, one line), then every record in true recording order (`albumOrder`: each album's first session), one row each: the cover, the year, the artist, the title
// with the listened ✓, the stop it belongs to and the user's "Listened" toggle (trane-a76). An era header stands where an era begins, as on the page; a tap
// opens the era in the pane. The cover and the title open the album page; the stop line opens the stop block. A
// record without an album page has no link and says why. The rail and the panel dock beside it as on the page.
// All of it comes from `timeline.json`: no fetch per album. Ask more's subject is the top pane with one; the bare list
// has none.

import { Component, DestroyRef, computed, inject, input, resource } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { DataService } from '../core/data.service';
import { MarksService } from '../core/marks.service';
import type { TimelineRecord } from '../core/types';
import { PanelComponent } from '../panel/panel';
import { PanelService, parsePane } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { CoverDirective } from '../shared/cover';
import { DoneComponent, ListenedComponent } from '../shared/chips';
import { ProgressComponent } from '../shared/progress';
import { albumItems } from './pure';
import { RailComponent } from './rail';
import { TabsComponent } from './tabs';

/** How a record stands to its stop, said before the stop's title. */
const ROLE: Record<TimelineRecord['role'], string> = { classic: 'The stop', avant: 'The cousin in', also: 'Also in' };

@Component({
  selector: 'app-albums',
  imports: [CoverDirective, DoneComponent, ListenedComponent, PanelComponent, ProgressComponent, RailComponent, TabsComponent],
  template: `
    <app-rail tab="albums"/>
    <div class="page">
      @if (v(); as v) {
        <header class="head">
          <a class="brand" href="#/" aria-label="Trane: the new version">Tra<span>ne</span></a>
          <app-tabs tab="albums"/>
          <p class="lead">Every record, in the order it was made. Each one has its own page: the history, the reception, every track whole.</p>
          <app-progress tab="albums"/>
        </header>
        <ol class="list">
          @for (it of items(); track it.kind === 'era' ? 'era:' + it.era.id : it.r.id) {
            @if (it.kind === 'era') {
              <li class="era-row"><button type="button" class="era" [class.empty]="it.empty" [attr.data-pane]="'text:' + it.era.id">
                <span class="num">{{ it.era.from }}@if (it.era.to !== it.era.from) {–{{ it.era.to ?? '' }}}</span> <span class="t">{{ it.era.title }}</span><span class="cta">Read →</span>
              </button></li>
            } @else {
              <li class="album-row" [attr.data-id]="it.r.id" [class.off]="!it.r.album">
                @if (it.r.album) {<a class="cover" [href]="'#/album/' + it.r.album" tabindex="-1" aria-hidden="true"><img [appCover]="it.r.id" [size]="size" alt="" loading="lazy"></a>}
                @else {<span class="cover"><img [appCover]="it.r.id" [size]="size" alt="" loading="lazy"></span>}
                <div class="text">
                  <div class="by"><span class="num">{{ it.r.year }}</span> · {{ it.r.artist }}</div>
                  <h2>@if (it.r.album) {<a class="title" [href]="'#/album/' + it.r.album">{{ it.r.title }}</a>} @else {{{ it.r.title }}}<app-done [on]="marks.has('album', it.r.album)"/></h2>
                  @if (stops().get(it.r.id); as s) {<a class="stop" [href]="'#/stops/' + s.id">{{ role[it.r.role] }}{{ it.r.role === 'classic' ? '' : ' ' + s.title }} →</a>}
                  @if (it.r.album) {<div class="mark"><app-listened kind="album" [id]="it.r.album"/></div>}
                  @if (!it.r.album) {<p class="why muted">{{ it.r.state === 'not_owned' ? 'Not on the drive.' : 'On the drive. No album page yet.' }}</p>}
                </div>
              </li>
            }
          }
        </ol>
      } @else if (load.error(); as err) {
        <div class="loading">Something went wrong: {{ err }}</div>
      } @else {
        <div class="loading caps">Loading…</div>
      }
    </div>
    <app-panel/>
  `,
  styles: `
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "rail panel" "page panel"; grid-template-rows: auto minmax(0, 1fr); align-items: start; --rail-h: 44px; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    @media (min-width: 900px) {
      :host { grid-template-columns: 168px minmax(0, 1fr) 0; grid-template-areas: "rail page panel"; grid-template-rows: minmax(0, 1fr); --rail-h: 0px; }
      :host(.panel-open) { grid-template-columns: 168px minmax(0, 1fr) var(--panel-w, 33%); }
    }
    app-rail { grid-area: rail; }
    .page { grid-area: page; display: grid; gap: 18px; max-width: 900px; margin: 0 auto; padding: 20px 28px 120px; min-width: 0; box-sizing: border-box; width: 100%; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    .head { display: grid; gap: 14px; padding: 8px 0 6px; }
    .brand { font: 600 44px/1 "Oswald", sans-serif; text-transform: uppercase; text-decoration: none; }
    .brand span { color: var(--accent); }
    .lead { font-size: 19px; line-height: 1.4; max-width: 60ch; margin: 0; }
    .list { list-style: none; margin: 0; padding: 0; display: grid; gap: 0; }
    .era { position: sticky; top: calc(var(--bar-h, 0px) + var(--rail-h, 0px)); z-index: 3; display: flex; align-items: baseline; gap: 10px; width: 100%; text-align: left; border: 0; border-bottom: 1px solid var(--rule); background: var(--bg); padding: 14px 0 8px; margin-top: 18px; cursor: pointer; font: 500 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--ink); }
    .era-row { display: contents; }
    .era .num { color: var(--muted); flex: none; }
    .era .t { flex: 1; min-width: 0; }
    .era .cta { flex: none; color: var(--accent); font-size: 12px; }
    .era:hover .cta { text-decoration: underline; }
    .era.empty { color: var(--muted); }
    .album-row { display: flex; gap: 16px; align-items: center; padding: 12px 0; border-bottom: 1px solid var(--rule); }
    .cover { flex: none; display: block; width: 64px; height: 64px; }
    .cover img { width: 64px; height: 64px; border-radius: 3px; object-fit: cover; background: var(--rule); display: block; }
    .text { min-width: 0; flex: 1; display: grid; gap: 2px; }
    .by { font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
    h2 { font: 600 21px/1.15 "Oswald", sans-serif; text-transform: uppercase; margin: 0; }
    h2 a { color: inherit; text-decoration: none; }
    h2 a:hover { color: var(--accent); }
    .mark { justify-self: start; margin-top: 4px; }
    .stop { justify-self: start; font-size: 14px; color: var(--accent); text-decoration: none; }
    .stop:hover { text-decoration: underline; }
    .why { margin: 0; font-size: 14px; }
    .album-row.off h2 { color: var(--muted); }
    @media (max-width: 679px) {
      :host, :host(.panel-open) { grid-template-columns: minmax(0, 1fr) 0; }
      .page { padding: 16px 16px 120px; gap: 14px; }
      .brand { font-size: 36px; }
      .lead { font-size: 17px; }
      .album-row { gap: 12px; padding: 10px 0; }
      .cover, .cover img { width: 48px; height: 48px; }
      h2 { font-size: 18px; }
    }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }
  `,
  host: { '(click)': 'onClick($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class AlbumsComponent {
  private readonly data = inject(DataService);
  readonly marks = inject(MarksService);
  readonly panel = inject(PanelService);

  /** The pane stack. */
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  readonly load = resource({ loader: () => this.data.timeline() });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly items = computed(() => { const T = this.v(); return T ? albumItems(T.records, T.eras) : []; });
  /** Record id → its stop (the classic's id and title). */
  readonly stops = computed(() => {
    const recs = this.v()?.records || [], m = new Map<string, { id: string; title: string }>();
    for (const c of recs) if (c.role === 'classic') for (const id of [c.id, c.cousin, ...c.others]) if (id) m.set(id, { id: c.id, title: c.title });
    return m;
  });
  readonly role = ROLE;
  /** The cover's drawn width: 64 px, 48 on a phone. */
  readonly size = '(max-width: 679px) 48px, 64px';

  constructor() {
    const title = inject(Title);
    title.setTitle('Albums · Trane');
    // RouteService keeps this tab's scroll (a pane written to the URL must not move the list): the entry starts at the top.
    window.scrollTo({ top: 0, behavior: 'instant' });
    inject(DestroyRef).onDestroy(() => title.setTitle('Trane'));
  }

  /** The pane links: an era header, anything with `data-pane` or `data-pop`. */
  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-pane],[data-pop]');
    if (!el) return;
    const pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'];
    if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }
}
