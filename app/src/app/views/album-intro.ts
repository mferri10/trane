// The album page's Intro tab (docs/ux-map.md, "The album page"; trane-a72). The album's blurb, its intro and its
// personnel; then the record's own story, which left the stop (trane-a73): the history, "At the time" (`reception`),
// "Why it matters" (`importance`), "Find more" (`links`) and the sources. "Also hear" is gone (op2) and the stop's
// essay stays out (Marco: repetition). An album can be the cousin of one stop and the answer to another: these are
// the record's own fields (`about`, from `record/<id>.json`), never a stop's. An empty field hides its section.

import { Component, input } from '@angular/core';
import { InlinePipe, MdComponent } from '../shared/md';
import type { Album } from '../core/types';

@Component({
  selector: 'app-album-intro',
  imports: [InlinePipe, MdComponent],
  template: `@if (a(); as a) {
    @if (a.blurb) {<p class="blurb">{{ a.blurb }}</p>}
    @if (a.intro) {<app-md class="intro" [text]="a.intro"/>}
    @if (a.personnel?.length) {<ul class="personnel">@for (p of a.personnel; track $index) {<li>{{ p }}</li>}</ul>}
    @if (a.about; as r) {
      @if (r.history) {<h4 class="caps">The record</h4><app-md class="history" [text]="r.history"/>}
      @if (r.reception) {<h4 class="caps">At the time</h4><app-md class="reception" [text]="r.reception"/>}
      @if (r.importance) {<h4 class="caps">Why it matters</h4><app-md class="importance" [text]="r.importance"/>}
      @if (r.links.length) {
        <details class="more"><summary class="caps">Find more</summary>
          <ul class="links">@for (l of r.links; track $index) {<li><a [href]="l.url" target="_blank" rel="noopener">{{ l.label || l.url }} ↗</a>@if (l.kind) {<span class="muted"> · {{ l.kind }}</span>}</li>}</ul>
        </details>
      }
      @if (r.sources.length) {
        <details class="refs"><summary class="caps">Sources</summary>
          <ol>@for (s of r.sources; track $index) {<li><span [innerHTML]="s.cite | inline"></span>@if (s.href) { · <a [href]="s.href" target="_blank" rel="noopener">Source ↗</a>}</li>}</ol>
        </details>
      }
    }
  }`,
  styles: `
    :host { display: grid; gap: 12px; max-width: 66ch; }
    .blurb { font-style: italic; font-size: 19px; margin: 0; }
    .personnel { margin: 0; }
    h4 { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; color: var(--accent); margin: 18px 0 -4px; }
    .more, .refs { margin-top: 18px; }
    .more summary, .refs summary { cursor: pointer; font: 600 14px "Oswald", sans-serif; letter-spacing: .16em; border-bottom: 2px solid var(--ink); padding-bottom: 6px; margin-bottom: 6px; }
    .links { list-style: none; margin: 0; padding: 0; }
    .links li { padding: 4px 0; }
    .links a { color: var(--accent); }
    .refs ol { font-size: 14px; color: var(--muted); padding-left: 22px; }
    @media (max-width: 679px) { .blurb { font-size: 17px; } }
  `,
})
export class AlbumIntroComponent {
  readonly a = input.required<Album>();
}
