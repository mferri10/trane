// The unfold of a record card (docs/ux-map.md, "The unfold"): the album's text, its tracks and its sources, from
// `record/<album>.json`, loaded on the first unfold and cached by the data service. Top to bottom: `recorded`, the
// blurb as a lede, the intro whole (q1 B: no record text pane; the longest intro is about 200 words), the personnel
// when the card did not show it (a small card), the tracks with a play button each, then "What was written" as a
// closed `<details>` with the count (q2 B: a record carries up to 118 excerpts). Nothing the album page showed is lost.

import { Component, computed, inject, input, resource } from '@angular/core';
import { DataService } from '../core/data.service';
import { TracksComponent, WrittenComponent } from '../shared/chips';
import { MdComponent } from '../shared/md';
import type { Trace } from '../core/types';

@Component({
  selector: 'app-record-fold',
  imports: [TracksComponent, WrittenComponent, MdComponent],
  template: `@if (a(); as a) {
    @if (a.recorded) {<div class="rec muted">{{ a.recorded }}</div>}
    @if (a.blurb) {<p class="blurb">{{ a.blurb }}</p>}
    @if (a.intro) {<app-md class="intro" [text]="a.intro"/>}
    @if (personnel() && a.personnel?.length) {<ul class="personnel">@for (p of a.personnel; track $index) {<li>{{ p }}</li>}</ul>}
    <h4 class="caps">Tracks</h4>
    <app-tracks [album]="a" [heard]="heard()" [play]="true"/>
    @if (a.literature?.length) {
      <details class="refs written-fold"><summary class="caps">What was written · {{ a.literature!.length }}</summary>
        <app-written [items]="a.literature!" [album]="a" heading=""/>
      </details>
    }
  } @else if (load.error()) {<div class="loading">Something went wrong</div>} @else {<div class="loading caps">Loading…</div>}`,
  styles: `
    :host { display: block; margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--rule); }
    .rec { font-size: 13px; }
    .blurb { font-style: italic; margin: 8px 0 0; }
    .intro { margin-top: 10px; }
    .personnel { margin: 12px 0 0; }
    h4 { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; color: var(--accent); margin: 18px 0 2px; }
    .refs { margin-top: 18px; color: inherit; font-size: inherit; }
    .refs summary { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; color: var(--accent); }
    .loading { padding: 16px 0; color: var(--muted); }
  `,
})
export class RecordFoldComponent {
  private readonly data = inject(DataService);
  readonly album = input.required<string>();
  readonly heard = input<Trace | null>(null);
  /** Show the album's personnel: the small card has none of its own. */
  readonly personnel = input(false);
  readonly load = resource({ params: () => this.album(), loader: ({ params: id }) => this.data.album(id) });
  readonly a = computed(() => (this.load.hasValue() ? this.load.value() : null));
}
