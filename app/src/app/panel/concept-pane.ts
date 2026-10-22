// The concept pane: the definition, "hear it", every moment that names it, its threads and pairings, its excerpts.
// A second tap on a glossary term opens it in the pane; `#/concept/<id>` redirects here.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { DataService } from '../core/data.service';
import { HearComponent } from '../shared/chips';
import { FmtPipe, GlossPipe, InlinePipe, MdComponent } from '../shared/md';
import { ExcerptListComponent } from './excerpt-pane';
import { PanelService } from './panel.service';
import { stopOf } from '../page/pure';
import type { UseNote } from '../core/types';

@Component({
  selector: 'app-concept-pane',
  imports: [HearComponent, FmtPipe, GlossPipe, InlinePipe, MdComponent, ExcerptListComponent],
  template: `@if (c(); as c) {
    <div class="caps muted small">{{ c.tier === 'term' ? 'Term' : 'Concept' }}</div>
    <h2>{{ c.name }}</h2>
    @if (c.short) {<p class="short" [innerHTML]="c.short | inline"></p>}
    <app-hear [concept]="c"/>
    @if (c.body) {<app-md [text]="c.body" [skip]="c.id"/>}
    @if (c.listen) {<div class="box"><div class="caps">Listen for</div><div [innerHTML]="c.listen | gloss:c.id"></div></div>}
    @if (c.later) {<div class="box"><div class="caps">Where it goes next</div><div [innerHTML]="c.later | gloss:c.id"></div></div>}
    @if (threads().length) {
      <div class="h2">Threads</div>
      <ul class="tl-links">@for (t of threads(); track t.id) {<li><button type="button" class="link" [attr.data-pane]="'thread:' + t.id">{{ t.title }}</button> <span class="muted">{{ t.clips.length }} clips</span></li>}</ul>
    }
    @if (pairings().length) {
      <div class="h2">Pairings</div>
      <ul class="tl-links">@for (p of pairings(); track p.id) {<li><button type="button" class="link" [attr.data-pane]="'pair:' + p.id">{{ p.title }}</button> <span class="muted num">{{ p.years || '' }}</span></li>}</ul>
    }
    @if (byAlbum().length) {
      <div class="h2">In the music</div>
      @for (g of byAlbum(); track g.album) {
        <div class="uses">
          @if (recordOf(g.album); as r) {<a class="uses-album link" [href]="'#/stops/' + r.stop + '?open=' + r.rec" [attr.data-go]="r.rec">{{ g.head.albumTitle }}</a>} @else {<b class="uses-album">{{ g.head.albumTitle }}</b>}
          <span class="muted"> {{ g.head.artist }} · {{ g.head.year || '' }}</span>
          <ul>@for (n of g.notes; track n.id) {
            <li><button type="button" class="at-play" [attr.data-play]="n.album + '/' + n.track + '/' + n.t">{{ n.title }}<span class="at-t num">{{ n.t | fmt }}</span></button>
              <a class="at-open" [href]="'#/album/' + n.album + '/' + n.track + '?t=' + n.t" [attr.aria-label]="'Open ' + n.trackTitle + ' at ' + (n.t | fmt)">{{ n.trackTitle }} ↗</a></li>
          }</ul>
        </div>
      }
    }
    <app-excerpt-list [items]="page()?.excerpts || []"/>
  } @else if (data.lib()) {<div class="loading">No such concept</div>} @else {<div class="loading caps">Loading…</div>}`,
  styles: `
    .small { font-size: 12px; }
    h2 { font: 600 30px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 2px 0 6px; }
    .short { font-style: italic; color: var(--muted); font-size: 18px; margin: 0 0 14px; }
    :host ::ng-deep .hear { margin: 0 0 16px; }
    .box { border-top: 1px solid var(--rule); padding-top: 12px; margin-top: 16px; }
    .box .caps { font-size: 12px; color: var(--accent); margin-bottom: 4px; }
    .link { border: 0; background: none; padding: 0; cursor: pointer; font: 600 17px "Newsreader", serif; color: var(--accent); text-align: left; text-decoration: none; }
    .uses { margin: 14px 0 8px; }
    .uses-album { font: 600 18px "Newsreader", serif; }
    .uses ul { list-style: none; margin: 6px 0 0; padding: 0; }
    .uses li { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; padding: 10px 0; border-bottom: 1px solid var(--rule); }
    .uses .at-play { text-align: left; }
    .uses .at-open { color: var(--muted); font-size: 14px; text-decoration: none; }
    .h2 { margin-top: 32px; }
  `,
})
export class ConceptPaneComponent {
  readonly data = inject(DataService);
  private readonly panel = inject(PanelService);
  readonly id = input.required<string>();

  readonly c = computed(() => this.data.concept(this.id()));
  readonly load = resource({ params: () => this.id(), loader: ({ params: id }) => this.data.conceptUses(id).catch(() => null) });
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : undefined));
  readonly threads = computed(() => (this.data.lib()?.threads || []).filter((t) => t.concept === this.id()));
  readonly pairings = computed(() => (this.data.lib()?.pairings || []).filter((p) => p.concept === this.id()));
  readonly byAlbum = computed(() => {
    const out: { album: string; head: UseNote; notes: UseNote[] }[] = [];
    for (const n of this.page()?.notes || []) {
      const last = out[out.length - 1];
      if (last?.album === n.album) last.notes.push(n);
      else out.push({ album: n.album, head: n, notes: [n] });
    }
    return out;
  });

  /** The record of an album and its stop: the page link of an album line. Null when the album is not on the page. */
  recordOf(album: string): { rec: string; stop: string } | null {
    const rec = this.data.lib()?.albums.find((a) => a.id === album)?.record || null;
    const stop = rec ? stopOf(this.data.tl()?.records || [], rec) : null;
    return rec && stop ? { rec, stop } : null;
  }

  constructor() {
    effect(() => { const c = this.c(); if (c) this.panel.setLabel({ kind: 'concept', id: this.id() }, c.name); });
  }
}
