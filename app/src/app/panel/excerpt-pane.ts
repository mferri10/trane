// An excerpt: one quote from the literature with its why line, its citation, its link out, and its moment when it has one.
// `ExcerptListComponent` is the one-line list that opens it: the why line, the short citation, the time.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { DataService } from '../core/data.service';
import { ChipsComponent } from '../shared/chips';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe, MdComponent } from '../shared/md';
import { shortCite } from '../shared/labels';
import { stopOf } from '../page/pure';
import { PanelService } from './panel.service';
import type { Excerpt } from '../core/types';

/** One line per excerpt; a tap opens the excerpt pane. Without `album`, each excerpt names its own. */
@Component({
  selector: 'app-excerpt-list',
  imports: [InlinePipe, FmtPipe],
  template: `@if (items().length) {
    @if (heading()) {<div class="h2">{{ heading() }}</div>}
    <ul class="xl">
      @for (e of items(); track e.id) {
        <li><button type="button" [attr.data-pane]="'excerpt:' + (album() || e.album) + ':' + e.id">
          <span class="why" [innerHTML]="e.why | inline"></span>
          <span class="meta muted">{{ short(e.cite) }}@if (!album() && e.albumTitle) { · {{ e.albumTitle }}}@if (e.t != null) { · <span class="num">{{ e.t | fmt }}</span>}</span>
        </button></li>
      }
    </ul>
  }`,
  styles: `
    .xl { list-style: none; margin: 0; padding: 0; }
    .xl li { border-bottom: 1px solid var(--rule); }
    .xl button { display: block; width: 100%; text-align: left; border: 0; background: none; padding: 10px 0; cursor: pointer; color: inherit; }
    .xl button:hover .why { color: var(--accent); }
    .why { display: block; font: 600 16px/1.3 "Newsreader", serif; }
    .meta { display: block; font-size: 13px; margin-top: 2px; }
  `,
})
export class ExcerptListComponent {
  readonly items = input<Excerpt[]>([]);
  readonly heading = input<string | null>('What was written');
  readonly album = input<string | null>(null);
  short = shortCite;
}

@Component({
  selector: 'app-excerpt-pane',
  imports: [MdComponent, InlinePipe, FmtPipe, IconComponent, ChipsComponent],
  template: `@if (v(); as v) {
    <div class="caps muted small">{{ v.a.artist }} · {{ v.a.title }} · {{ v.a.year }}</div>
    <p class="why" [innerHTML]="v.e.why | inline"></p>
    <blockquote><app-md [text]="'“' + v.e.quote + '”'"/></blockquote>
    <div class="cite"><span [innerHTML]="v.e.cite | inline"></span>@if (v.e.href) { · <a [href]="v.e.href" target="_blank" rel="noopener">Source ↗</a>}</div>
    @if (v.e.track) {
      <div class="moment">
        @if (v.e.t != null) {
          <button type="button" class="hear" [attr.data-play]="v.a.id + '/' + v.e.track + '/' + v.e.t"><app-icon name="play"/><span>Play at {{ v.e.t | fmt }}</span><small>{{ v.trackTitle }}</small></button>
        }
        @if (v.stop) {<a class="more" [href]="'#/stops/' + v.stop + '?open=' + v.record" [attr.data-go]="v.record">{{ v.trackTitle }} on the board →</a>}
        @else {<a class="more" [href]="'#/album/' + v.a.id + '/' + v.e.track + (v.e.t != null ? '?t=' + v.e.t : '')">{{ v.trackTitle }} ↗</a>}
      </div>
    }
    <app-chips [ids]="v.e.concepts"/>
  } @else if (load.error()) {<div class="loading">No such excerpt</div>} @else {<div class="loading caps">Loading…</div>}`,
  styles: `
    .small { font-size: 12px; }
    .why { font: 600 22px/1.25 "Newsreader", serif; margin: 6px 0 14px; }
    blockquote { margin: 0 0 12px; padding-left: 14px; border-left: 3px solid var(--accent); font-size: 18px; }
    .cite { color: var(--muted); font-size: 14px; }
    .cite a { color: var(--accent); }
    .moment { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 16px; margin-top: 16px; }
    .more { border: 0; background: none; padding: 6px 0; color: var(--accent); cursor: pointer; text-decoration: none; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
    app-chips { display: flex; margin-top: 16px; }
  `,
})
export class ExcerptPaneComponent {
  private readonly data = inject(DataService);
  private readonly panel = inject(PanelService);
  /** `<album>:<excerpt>`. */
  readonly id = input.required<string>();

  readonly load = resource({
    params: () => { const id = this.id(), i = id.indexOf(':'); return i > 0 ? { album: id.slice(0, i), excerpt: id.slice(i + 1) } : undefined; },
    loader: async ({ params: p }) => {
      const a = await this.data.album(p.album);
      const e = a.literature?.find((x) => x.id === p.excerpt);
      if (!e) throw new Error('no such excerpt');
      const record = this.data.lib()?.albums.find((x) => x.id === a.id)?.record || null;
      const stop = record ? stopOf((await this.data.timeline()).records, record) : null;
      return { a, e, record, stop, trackTitle: a.tracks.find((t) => t.id === e.track)?.title || e.track || '' };
    },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));

  constructor() {
    effect(() => { const v = this.v(); if (v) this.panel.setLabel({ kind: 'excerpt', id: this.id() }, shortCite(v.e.cite)); });
  }
}
