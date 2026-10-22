// The "What was written" pane (the theory pane until trane-a64; the id `theory:<stop>` and the names stay, so old URLs
// work): the classic's essay on both records with its sources, then a link per album to its VERBATIM band on the
// album page (op4 A: the excerpt lists moved there in trane-a64).

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { DataService } from '../core/data.service';
import { InlinePipe, MdComponent } from '../shared/md';
import { PanelService } from './panel.service';
import type { Album } from '../core/types';

@Component({
  selector: 'app-theory-pane',
  imports: [MdComponent, InlinePipe],
  template: `@if (v(); as v) {
    <div class="caps muted small">What was written · {{ v.s.classic.title }}@if (v.s.cousin) { and {{ v.s.cousin.title }}}</div>
    <h2>The essay</h2>
    @if (v.s.classic.essay) {
      <app-md class="essay" [text]="v.s.classic.essay"/>
      @if (refs().length) {
        <details class="refs" open><summary class="caps">Sources</summary>
          <ol>@for (s of refs(); track $index) {<li><span [innerHTML]="s.cite | inline"></span>@if (s.href) { · <a [href]="s.href" target="_blank" rel="noopener">Source ↗</a>}</li>}</ol>
        </details>
      }
    } @else {<p class="muted">No essay for this stop yet.</p>}
    @if (verbatim().length) {
      <ul class="tl-links verbatim">@for (a of verbatim(); track a.id) {<li><a class="link" [href]="'#/album/' + a.id">VERBATIM on the album page →</a> <span class="muted">{{ a.title }} · {{ a.literature!.length }} excerpts</span></li>}</ul>
    }
  } @else if (load.error(); as err) {<div class="loading">Something went wrong: {{ err }}</div>} @else {<div class="loading caps">Loading…</div>}`,
  styles: `
    .small { font-size: 12px; }
    h2 { font: 600 30px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 2px 0 14px; }
    .essay { font-size: 17px; }
    .verbatim { margin-top: 24px; }
    .verbatim a { color: var(--accent); }
  `,
})
export class TheoryPaneComponent {
  private readonly data = inject(DataService);
  private readonly panel = inject(PanelService);
  readonly id = input.required<string>();

  readonly load = resource({
    params: () => this.id(),
    loader: async ({ params: id }) => {
      const s = await this.data.stop(id);
      const ids = [s.classic, s.cousin, ...s.others].map((r) => r?.album).filter((x): x is string => !!x);
      const albums = (await Promise.all(ids.map((a) => this.data.album(a).catch(() => null)))).filter((a): a is Album => !!a);
      return { s, albums };
    },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly verbatim = computed(() => (this.v()?.albums || []).filter((a) => a.literature?.length));
  readonly refs = computed(() => { const v = this.v(); return v ? v.s.classic.essay_refs.map((i) => v.s.sources[i]).filter(Boolean) : []; });

  constructor() {
    effect(() => { if (this.v()) this.panel.setLabel({ kind: 'theory', id: this.id() }, 'What was written'); });
  }
}
