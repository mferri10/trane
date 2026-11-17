// The album page's Intro tab (docs/ux-map.md, "The album page"; trane-a72). The album's blurb, its intro and its
// personnel; then the record's own story, which left the stop (trane-a73): the history, "At the time" (`reception`),
// "Why it matters" (`importance`), "Find more" (`links`) and the sources. "Also hear" is gone (op2) and the stop's
// essay stays out (Marco: repetition). An album can be the cousin of one stop and the answer to another: these are
// the record's own fields (`about`, from `record/<id>.json`), never a stop's. An empty field hides its section.
// One fixed line about the markers follows the personnel, the same for every album (trane-a78): the text lives here,
// not in the album YAML, and `trane.check` refuses it in an `intro`.
// It ends with the track list (pre-brief q2 A): each line plays or pauses its track where it was left, and its title
// opens the track's tab.

import { Component, inject, input, output } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { key } from '../core/util';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe, MdComponent } from '../shared/md';
import type { Album, Track } from '../core/types';

/** The markers note: one line, every album (trane-a78). */
export const MARKERS_NOTE = 'The marker timings come from audio analysis, not from an ear. Use Edit to nudge any that are off.';

@Component({
  selector: 'app-album-intro',
  imports: [FmtPipe, IconComponent, InlinePipe, MdComponent],
  template: `@if (a(); as a) {
    @if (a.blurb) {<p class="blurb">{{ a.blurb }}</p>}
    @if (a.intro) {<app-md class="intro" [text]="a.intro"/>}
    @if (a.personnel?.length) {<ul class="personnel">@for (p of a.personnel; track $index) {<li>{{ p }}</li>}</ul>}
    @if (a.tracks.length) {<p class="markers muted">{{ markers }}</p>}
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
    @if (a.tracks.length) {
      <h4 class="caps">The tracks</h4>
      <ol class="tracks">
        @for (t of a.tracks; track t.id; let i = $index) {
          <li [class.playing]="player.loaded() === key(a.id, t.id)" [attr.data-track]="t.id">
            <button type="button" class="tbtn play sm" [attr.aria-label]="on(t) ? 'Pause' : 'Play ' + t.title" (click)="toggle(t)"><app-icon [name]="on(t) ? 'pause' : 'play'"/></button>
            <span class="n num">{{ i + 1 }}</span>
            <a class="tt" [href]="'#/album/' + a.id + '/' + t.id" (click)="pick($event, t.id)">{{ t.title }}</a>
            @if (t.duration) {<span class="d num muted">{{ t.duration | fmt }}</span>}
          </li>
        }
      </ol>
    }
  }`,
  styles: `
    :host { display: grid; gap: 12px; max-width: 66ch; }
    .blurb { font-style: italic; font-size: 19px; margin: 0; }
    .personnel { margin: 0; }
    .markers { margin: 0; font-size: 14px; }
    h4 { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; color: var(--accent); margin: 18px 0 -4px; }
    .more, .refs { margin-top: 18px; }
    .more summary, .refs summary { cursor: pointer; font: 600 14px "Oswald", sans-serif; letter-spacing: .16em; border-bottom: 2px solid var(--ink); padding-bottom: 6px; margin-bottom: 6px; }
    .links { list-style: none; margin: 0; padding: 0; }
    .links li { padding: 4px 0; }
    .links a { color: var(--accent); }
    .refs ol { font-size: 14px; color: var(--muted); padding-left: 22px; }
    .tracks { list-style: none; margin: 0; padding: 0; }
    .tracks li { display: flex; align-items: center; gap: 10px; padding: 6px 0; border-bottom: 1px solid var(--rule); }
    .tracks .tbtn { flex: none; }
    .tracks .n { color: var(--faint); min-width: 1.4em; text-align: right; }
    .tracks li.playing .n { color: var(--accent); }
    .tracks .tt { flex: 0 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ink); text-decoration: none; font-size: 17px; }
    .tracks .tt:hover { color: var(--accent); }
    .tracks .d { margin-left: auto; font-size: 14px; }
    @media (max-width: 679px) { .blurb { font-size: 17px; } }
  `,
})
export class AlbumIntroComponent {
  readonly player = inject(PlayerService);
  readonly key = key;
  readonly markers = MARKERS_NOTE;
  readonly a = input.required<Album>();
  /** A track's title: the page opens its tab (a replaced entry, as the strip does). */
  readonly open = output<string>();

  on(t: Track): boolean { return this.player.loaded() === key(this.a().id, t.id) && !this.player.paused(); }

  /** Play from where the track was left (its saved position), or pause it. */
  toggle(t: Track): void {
    const a = this.a();
    if (this.on(t)) this.player.pause();
    else if (this.player.loaded() === key(a.id, t.id)) void this.player.play();
    else void this.player.play({ album: a.id, track: t.id, at: this.player.savedPos(a.id, t.id) });
  }

  pick(e: MouseEvent, id: string): void {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    this.open.emit(id);
  }
}
