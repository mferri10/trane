// The list of the paths at `#/v2/paths` (trane-a99; docs/ux-map.md, "The paths"). A path is a short chain of clips
// that follows one thing across records: one player, one term, one measure, one tune. Code finds the chains; a model
// names each one and writes its intro. One row per path: what it follows, its title, the first sentence of its intro,
// the covers of its records in order, the number of clips and the years, and the day it changed when a track entered
// after it was made. The path that changed last stands first: the order is a date, never a recommendation.

import { Component, computed, effect, inject, resource, signal } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { fmtDay } from '../page/pure';
import { CoverDirective } from '../shared/cover';
import { V2HeadComponent } from './head';
import { firstSentence, pathChange, pathKind, pathSpan } from './path-pure';
import { V2DataService } from './v2-data.service';
import type { V2PathLine } from './types';

@Component({
  selector: 'app-v2-paths',
  imports: [CoverDirective, V2HeadComponent],
  template: `
    <div class="page">
      <app-v2-head here="paths"/>
      <h1>Paths</h1>
      <p class="lead">A path follows one thing across records, in a few clips of about 30 seconds: one player, one term, one measure of the sound, one tune. A new record can add a clip to a path, and new paths appear.</p>
      @if (rows(); as rows) {
        @if (!rows.length) {<p class="none muted">No path yet.</p>}
        <ul class="plist">
          @for (p of rows; track p.id) {
            <li><a class="prow" [href]="'#/v2/paths/' + p.id">
              <span class="kind">{{ p.kind }}@if (p.name) { · {{ p.name }}}</span>
              <b>{{ p.title }}</b>
              <span class="intro">{{ p.first }}</span>
              <span class="covers" aria-hidden="true">@for (r of p.records; track $index) {<img [appCover]="r" [size]="40" alt="" loading="lazy">}</span>
              <span class="meta"><span class="num">{{ p.span }}</span>@if (p.changed) {<span class="chg"> · changed on {{ p.changed }}</span>}</span>
            </a></li>
          }
        </ul>
      } @else if (load.error()) {
        <div class="loading">The paths did not load</div>
      } @else {
        <div class="loading caps">Loading…</div>
      }
    </div>
  `,
  styles: `
    :host { display: block; }
    .page { max-width: 960px; margin: 0 auto; padding: 20px 28px 72px; box-sizing: border-box; }
    h1 { font: 600 clamp(34px, 9vw, 60px)/.95 "Oswald", sans-serif; text-transform: uppercase; margin: 24px 0 8px; }
    .lead { max-width: 62ch; font-size: 18px; color: var(--muted); margin: 0 0 18px; }
    .plist { list-style: none; margin: 0; padding: 0; max-width: 760px; }
    .prow { display: grid; gap: 4px; padding: 16px 0; border-bottom: 1px solid var(--rule); text-decoration: none; }
    .kind, .meta { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--muted); }
    .prow b { font: 600 24px/1.1 "Oswald", sans-serif; text-transform: uppercase; }
    .prow:hover b { color: var(--accent); }
    .intro { font-size: 16.5px; line-height: 1.35; }
    .covers { display: flex; gap: 4px; margin: 6px 0 2px; flex-wrap: wrap; }
    .covers img { width: 40px; height: 40px; border-radius: 2px; object-fit: cover; background: var(--rule); display: block; }
    .chg { color: var(--accent); }
    .loading, .none { padding: 60px 0; color: var(--muted); }
    @media (max-width: 679px) { .page { padding: 16px 16px 64px; } .prow b { font-size: 20px; } .covers img { width: 32px; height: 32px; } }
  `,
})
export class V2PathsComponent {
  private readonly v2 = inject(V2DataService);
  /** The records give the covers; the paths file may be absent in an older bundle. */
  readonly load = resource({
    params: () => this.v2.epoch(),
    loader: async () => { const [paths] = await Promise.all([this.v2.paths(), this.v2.records()]); return paths; },
  });
  private readonly last = signal<V2PathLine[] | null>(null);
  readonly rows = computed(() => this.last()?.map((p) => {
    const c = pathChange(p);
    return { id: p.id, kind: pathKind(p.kind), name: p.kind === 'measure' ? '' : p.name, title: p.title, first: firstSentence(p.intro), records: p.records, span: pathSpan(p),
             changed: c?.grew ? fmtDay(c.day) : '' };
  }) ?? null);

  constructor() {
    inject(Title).setTitle('Paths · Trane');
    effect(() => { if (this.load.hasValue()) this.last.set(this.load.value()); });
  }
}
