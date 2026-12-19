// One path at `#/v2/paths/<id>` (trane-a99; docs/ux-map.md, "The paths"). Top to bottom: what the path follows (a
// chip that opens the tag pane when the subject is a tag: a player, a term), the title, the number of clips with
// their years, the day the path was made or last changed, the intro with its sources at the foot, then the clips in
// order (`path-clips.ts`), played through the one player. The page hosts the panel as the record page does.
// A path changes only when a track of a new record enters it; the page says when, and marks the clip that is new.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { PlayerService } from '../core/player.service';
import { fmtDay } from '../page/pure';
import { PanelComponent } from '../panel/panel';
import { PanelService, parsePane } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { MdComponent } from '../shared/md';
import { FootComponent } from './foot';
import { V2HeadComponent } from './head';
import { V2PathClipsComponent } from './path-clips';
import { pathChange, pathKind, pathSpan } from './path-pure';
import { V2DataService } from './v2-data.service';

@Component({
  selector: 'app-v2-path',
  imports: [FootComponent, MdComponent, PanelComponent, V2HeadComponent, V2PathClipsComponent],
  template: `
    <div class="page">
      <app-v2-head here="path"/>
      @if (v(); as v) {
        <header class="phead">
          <a class="back" href="#/v2/paths">← Paths</a>
          <div class="kind">{{ kind() }}@if (v.path.name && v.path.kind !== 'measure') {
            @if (v.path.tag) { · <button type="button" class="chip" [attr.data-pane]="'tag:' + v.path.tag">{{ v.path.name }}</button>} @else { · {{ v.path.name }}}
          }</div>
          <h1>{{ v.path.title }}</h1>
          <div class="meta"><span class="num">{{ span() }}</span>@if (change(); as c) {<span [class.chg]="c.grew"> · {{ c.text }}</span>}</div>
        </header>
        @if (v.intro; as intro) {
          <section class="intro" aria-label="What the path follows"><app-md [text]="intro.body"/><app-foot [of]="intro"/></section>
        }
        <app-v2-path-clips [of]="v"/>
      } @else if (load.error()) {
        <div class="loading">No such path. <a href="#/v2/paths">The paths →</a></div>
      } @else {
        <div class="loading caps">Loading…</div>
      }
    </div>
    <app-panel/>
  `,
  styles: `
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "page panel"; align-items: start; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    .page { grid-area: page; max-width: 760px; margin: 0 auto; padding: 20px 28px 72px; min-width: 0; box-sizing: border-box; width: 100%; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    .phead { padding: 18px 0 4px; }
    .back { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--accent); text-decoration: none; }
    .kind, .meta { font: 500 13px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--muted); }
    .kind { margin-top: 16px; display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
    h1 { font: 600 clamp(30px, 8vw, 52px)/.98 "Oswald", sans-serif; text-transform: uppercase; margin: 6px 0 10px; }
    .chg { color: var(--accent); }
    .intro { max-width: 62ch; margin: 14px 0 22px; font-size: 18px; }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }
    .loading a { color: var(--accent); text-decoration: none; }
    @media (max-width: 679px) {
      :host, :host(.panel-open) { grid-template-columns: minmax(0, 1fr) 0; }
      .page { padding: 16px 16px 64px; }
    }
  `,
  host: { '(click)': 'onClick($event)', '(document:keydown)': 'onKey($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class V2PathComponent {
  private readonly v2 = inject(V2DataService);
  private readonly title = inject(Title);
  readonly panel = inject(PanelService);
  readonly player = inject(PlayerService);

  /** The URL: the path and the pane stack. */
  readonly id = input.required<string>();
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  /** The records give the covers of the clips. A new bundle (an ingest ended) loads the path again. */
  readonly load = resource({
    params: () => ({ id: this.id(), epoch: this.v2.epoch() }),
    loader: async ({ params }) => { const [path] = await Promise.all([this.v2.path(params.id), this.v2.records()]); return path; },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly kind = computed(() => pathKind(this.v()?.path.kind ?? ''));
  readonly span = computed(() => {
    const v = this.v();
    if (!v) return '';
    const years = v.steps.map((s) => s.year).filter((y): y is number => !!y);
    return pathSpan({ steps: v.steps.length, from: years.length ? Math.min(...years) : null, to: years.length ? Math.max(...years) : null });
  });
  /** When the path was made, or when it last changed and how many clips came in. */
  readonly change = computed(() => {
    const v = this.v(), c = v ? pathChange(v.path, v.steps) : null;
    if (!c) return null;
    const text = c.grew ? `changed on ${fmtDay(c.day)}${c.fresh ? `: ${c.fresh} new clip${c.fresh === 1 ? '' : 's'}` : ''}` : `made on ${fmtDay(c.day)}`;
    return { grew: c.grew, text };
  });

  constructor() {
    effect(() => { const v = this.v(); this.title.setTitle(v ? `${v.path.title} · Paths · Trane` : 'Paths · Trane'); });
  }

  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-pane],[data-pop]');
    if (!el) return;
    const pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'];
    if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }

  /** Space plays or pauses the player while it holds a clip of this path. */
  onKey(e: KeyboardEvent): void {
    if (e.code !== 'Space' || e.target !== document.body) return;
    if (!this.player.clip()?.key.startsWith(`path:${this.id()}:`)) return;
    e.preventDefault();
    this.player.toggle();
  }
}
