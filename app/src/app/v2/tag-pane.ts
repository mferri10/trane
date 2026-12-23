// The tag pane (`p=tag:<type>:<slug>`, trane-a97). Marco: "when i am listening to something, i will see stuff like
// `hard bop`, `vamp`, `thelonious monk`, and i will click and a panel will appear with the text."
// It shows the portrait of a person with its author and licence (trane-a112), the name and the type, "Hear it" when a clip exists, the text (a written panel, else a legacy text), what the books
// say about it (trane-a107), what a person wrote, the records and the tracks that carry the tag, and the sources. A tag with no text shows its facts only.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { PanelService } from '../panel/panel.service';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe, MdComponent } from '../shared/md';
import { ClaimsComponent } from './claims';
import { FootComponent } from './foot';
import { PortraitDirective } from './portrait';
import { recordOf, slugOf } from './pure';
import { V2DataService } from './v2-data.service';
import type { TagType, V2Target } from './types';

const TYPE: Record<TagType, string> = { person: 'Person', label: 'Label', place: 'Place', era: 'Era', style: 'Style', term: 'Term', tune: 'Tune', event: 'Event' };

@Component({
  selector: 'app-tag-pane',
  imports: [IconComponent, FmtPipe, InlinePipe, MdComponent, FootComponent, ClaimsComponent, PortraitDirective],
  template: `@if (page(); as d) {
    @if (d.portrait; as f) {
      <figure>
        <img [appPortrait]="f" [size]="190" alt="{{ d.tag.name }}">
        <figcaption>Photograph: <a [href]="f.page" target="_blank" rel="noopener">{{ f.author || 'Wikimedia Commons' }}</a>@if (f.licence) { · @if (f.licence_url) {<a [href]="f.licence_url" target="_blank" rel="noopener">{{ f.licence }}</a>} @else {{{ f.licence }}}}</figcaption>
      </figure>
    }
    <div class="caps muted small">{{ type(d.tag.type) }}@if (span(); as s) { · <span class="num">{{ s }}</span>}</div>
    <h2>{{ d.tag.name }}</h2>
    @if (d.tag.short) {<p class="short" [innerHTML]="d.tag.short | inline"></p>}
    @if (d.hear; as h) {<button type="button" class="hear" (click)="hear()"><app-icon [name]="hearing() ? 'pause' : 'play'"/><span>Hear it</span><small>{{ h.label }}</small></button>}
    @if (d.panel?.body || d.tag.body; as body) {<app-md class="body" [text]="body" [skip]="skip()"/>}
    @if (d.panel) {<app-foot [of]="d.panel"/>}
    <app-claims [tag]="id()" [of]="d.claims"/>
    @if (d.works.length) {
      <div class="h2">Wrote</div>
      <div class="chips">@for (w of works(); track w.mbid) {
        @if (w.tag) {<button type="button" class="chip" [attr.data-pane]="'tag:' + w.tag">{{ w.title }}</button>} @else {<span class="chip plain">{{ w.title }}</span>}
      }</div>
    }
    @if (d.records.length) {
      <div class="h2">On these records</div>
      <ul class="recs">
        @for (r of d.records; track r.id) {
          <li>
            <a class="rec" [href]="'#/v2/record/' + r.id">{{ r.title }}</a>{{ ' ' }}<span class="muted">{{ r.artist }} · <span class="num">{{ r.year }}</span></span>
            @if (r.named; as n) {<div class="named muted">Named so by {{ n.sources }} {{ n.sources === 1 ? 'source' : 'sources' }}@if (n.artist) {, the artist among them}@if (n.dissent) {; {{ n.dissent }} {{ n.dissent === 1 ? 'refuses' : 'refuse' }} the name}</div>}
            @if (tracks(r.targets).length) {
              <ul class="trks">@for (x of tracks(r.targets); track $index) {
                <li><a [href]="'#/v2/record/' + r.id + '/' + slug(x.track!)">{{ x.track_title }}</a>@if (x.start !== null) {{{ ' ' }}<button type="button" class="at-play" (click)="playAt(x)"><span class="at-t num">{{ x.start | fmt }}</span></button>}</li>
              }</ul>
            }
          </li>
        }
      </ul>
    } @else {<p class="muted">No record carries this tag yet.</p>}
    @if (cites().length) {
      <details class="srcs"><summary>Sources <span class="num">{{ cites().length }}</span></summary>
        <ul>@for (c of cites(); track c.cite) {<li><span [innerHTML]="c.cite | inline"></span>@if (c.href) {{{ ' ' }}<a [href]="c.href" target="_blank" rel="noopener">↗</a>}</li>}</ul>
      </details>
    }
  } @else if (load.error()) {<div class="loading">No such tag</div>} @else {<div class="loading caps">Loading…</div>}`,
  styles: `
    .small { font-size: 12px; }
    figure { margin: 0 0 14px; }
    figure img { display: block; width: 190px; aspect-ratio: 4 / 5; box-shadow: 0 0 0 2px var(--ink), 7px 7px 0 0 var(--cyan); margin: 2px 0 14px 2px; }
    figcaption { font-size: 13px; line-height: 1.3; color: var(--muted); overflow-wrap: anywhere; } figcaption a { color: inherit; text-decoration-color: var(--faint); text-underline-offset: 2px; }
    h2 { font: 600 30px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 2px 0 6px; }
    .short { font-style: italic; color: var(--muted); font-size: 18px; margin: 0 0 14px; }
    .hear { margin: 0 0 16px; }
    .body { margin-top: 4px; }
    .h2 { margin-top: 28px; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; }
    .chip.plain { cursor: default; color: var(--muted); }
    .recs { list-style: none; margin: 0; padding: 0; }
    .recs > li { padding: 10px 0; border-bottom: 1px solid var(--rule); }
    .rec { font: 600 18px "Newsreader", serif; color: var(--accent); text-decoration: none; }
    .named { font-size: 14px; }
    .trks { list-style: none; margin: 4px 0 0; padding: 0; display: flex; flex-wrap: wrap; gap: 2px 14px; font-size: 15px; }
    .trks a { color: var(--ink); text-decoration-color: var(--faint); text-underline-offset: 3px; }
    .srcs { margin-top: 28px; font-size: 14.5px; color: var(--muted); }
    .srcs summary { cursor: pointer; font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; }
    .srcs ul { margin: 8px 0 0; padding-left: 1.1em; }
    .srcs li { margin-bottom: 4px; }
    .srcs a { color: var(--accent); text-decoration: none; }
  `,
})
export class TagPaneComponent {
  private readonly v2 = inject(V2DataService);
  private readonly panel = inject(PanelService);
  private readonly player = inject(PlayerService);
  /** `<type>:<slug>`. */
  readonly id = input.required<string>();

  readonly load = resource({ params: () => this.id(), loader: ({ params: id }) => this.v2.tag(id) });
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly type = (t: TagType): string => TYPE[t] || 'Tag';
  readonly slug = slugOf;

  readonly span = computed(() => { const t = this.page()?.tag; return t?.from ? `${t.from}–${t.to ?? ''}` : null; });
  /** A legacy text never underlines its own term. */
  readonly skip = computed(() => { const t = this.page()?.tag; return t?.type === 'term' ? t.id.slice(5) : null; });
  /** One line per work: a person who is its composer and its lyricist wrote it once. */
  readonly works = computed(() => { const seen = new Set<string>(); return (this.page()?.works || []).filter((w) => !seen.has(w.mbid) && !!seen.add(w.mbid)); });
  /** The sources behind the tag, each once. */
  readonly cites = computed(() => {
    const out = new Map<string, { cite: string; href: string }>();
    for (const q of this.page()?.quotes || []) { const k = q.cite.replace(/,\s*(pp?\.|Chapter|ch\.).*$/i, ''); if (!out.has(k)) out.set(k, { cite: k, href: q.href }); }
    return [...out.values()];
  });

  /** The tracks of one record that carry the tag, each once; a moment keeps its time. */
  tracks(targets: V2Target[]): V2Target[] {
    const seen = new Map<string, V2Target>();
    for (const x of targets) {
      if (!x.track || x.dissent) continue;
      const had = seen.get(x.track);
      if (!had || (had.start === null && x.start !== null)) seen.set(x.track, x);
    }
    return [...seen.values()];
  }

  private readonly key = computed(() => `tag:${this.id()}`);
  readonly hearing = computed(() => this.player.clip()?.key === this.key() && !this.player.paused());

  hear(): void {
    const h = this.page()?.hear;
    if (!h) return;
    if (this.player.clip()?.key === this.key()) { this.player.toggle(); return; }
    void this.player.play({ album: h.record, track: slugOf(h.track), v2: true, clip: { key: this.key(), start: h.start, end: h.end, label: h.label || this.page()!.tag.name } });
  }

  playAt(x: V2Target): void {
    if (x.track && x.start !== null) void this.player.play({ album: recordOf(x.track), track: slugOf(x.track), at: x.start, v2: true });
  }

  constructor() {
    effect(() => { const d = this.page(); if (d) this.panel.setLabel({ kind: 'tag', id: this.id() }, d.tag.name); });
  }
}
