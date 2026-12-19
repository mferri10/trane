// The clips of one path, in order (trane-a99): "Play the path", then one card per clip. The card is the clip card of
// the legacy Threads tab (`page/thread-clips.ts`): the same classes of `styles.css` (`.side.tclip`, `.tclip-row`,
// `.tclip-bar`, `.both`) and the same parts: the year and the time span, the cover, the track, the artist and the
// record, the play button, the line, the user's "Listened" toggle. What differs: the track and the record belong to
// the new version (`v2: true` on the player; the links open the record page), the line is the line of the writer, and
// under it stands the reason that code has for the clip. Each clip is a clip on the one player, key
// `path:<path>:<track>`, so the playing card lights. The mark of a clip is `<path>/<track>`: it names no place in the
// path, so it stays when the path changes around it.

import { Component, computed, inject, input } from '@angular/core';
import { PlayerService, type PlayReq } from '../core/player.service';
import { ListenedComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { FmtPipe, MdComponent } from '../shared/md';
import { pathClipKey, pathMark } from './path-pure';
import type { V2PathFile } from './types';

@Component({
  selector: 'app-v2-path-clips',
  imports: [CoverDirective, FmtPipe, IconComponent, ListenedComponent, MdComponent],
  template: `
    <button type="button" class="both" (click)="from(0)">Play the path</button>
    <ol class="thread">
      @for (s of of().steps; track s.track; let i = $index) {
        <li class="side tclip" [class.playing]="on(i)" [class.fresh]="s.new">
          <div class="lab"><span class="letter">{{ s.year || '' }}</span><span class="num muted">{{ s.start | fmt }}–{{ s.end | fmt }}</span></div>
          <div class="tclip-row">
            <a class="cover" [href]="'#/v2/record/' + s.record" [attr.aria-label]="s.record_title + ', the record'"><img [appCover]="s.record" [size]="coverSizes" alt="" loading="lazy"></a>
            <div class="what"><div class="who">{{ s.title }}</div>
              <div class="rec"><span>{{ s.artist }} · </span><a class="album" [href]="'#/v2/record/' + s.record">{{ s.record_title }}</a></div>
              <a class="src" [href]="'#/v2/record/' + s.record + '/' + s.slug">The whole track →</a></div>
            <button type="button" class="tbtn play" [attr.aria-label]="'Play from clip ' + (i + 1)" (click)="toggle(i)"><app-icon [name]="on(i) ? 'pause' : 'play'"/></button>
          </div>
          <div class="tclip-bar"><i [style.width.%]="share(i) * 100"></i></div>
          @if (s.line) {<app-md class="tclip-line" [text]="s.line"/>}
          @if (s.why) {<div class="why">{{ s.why }}</div>}
          <div class="foot"><app-listened kind="path" [id]="mark(s.track)"/>@if (s.new) {<span class="new">New in this path</span>}</div>
        </li>
      }
    </ol>
  `,
  styles: `
    :host { display: block; }
    .tclip-row { align-items: flex-start; }
    .cover { flex: none; display: block; width: 64px; height: 64px; border-radius: 3px; overflow: hidden; background: var(--rule); }
    .cover img { display: block; width: 100%; height: 100%; object-fit: cover; }
    .what { flex: 1; min-width: 0; }
    .side .who { line-height: 1.25; }
    .rec { margin-top: 2px; font-size: 14px; color: var(--muted); }
    .rec .album { color: inherit; font-style: italic; text-decoration: none; }
    .side .src { display: block; font-size: 14px; color: var(--accent); text-decoration: none; margin-top: 2px; }
    .cover:hover, .rec .album:hover, .side .src:hover { opacity: .8; }
    .rec .album:hover, .side .src:hover { text-decoration: underline; }
    .why { margin-top: 8px; font-size: 14px; line-height: 1.35; color: var(--muted); }
    .side.fresh { border-style: dashed; }
    .foot { display: flex; align-items: center; flex-wrap: wrap; gap: 16px; margin-top: 10px; }
    .new { font: 500 11px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--accent); }
    @media (max-width: 680px) { .cover { width: 48px; height: 48px; } }
  `,
})
export class V2PathClipsComponent {
  readonly player = inject(PlayerService);
  readonly of = input.required<V2PathFile>();
  /** The cover's drawn width: 64 px, 48 px on a phone (the CSS above). */
  readonly coverSizes = '(max-width: 680px) 48px, 64px';

  private readonly keys = computed(() => this.of().steps.map((s) => pathClipKey(this.of().path.id, s.track)));
  readonly active = computed(() => { const k = this.player.clip()?.key; return k ? this.keys().indexOf(k) : -1; });

  mark(track: string): string { return pathMark(this.of().path.id, track); }

  private clipOf(i: number): PlayReq {
    const s = this.of().steps[i];
    return { album: s.record, track: s.slug, v2: true, clip: { key: this.keys()[i], start: s.start, end: s.end, label: `${this.of().path.title} · ${s.title}` } };
  }
  on(i: number): boolean { return this.active() === i && !this.player.paused(); }
  share(i: number): number {
    if (this.active() !== i) return 0;
    const s = this.of().steps[i];
    return Math.min(1, Math.max(0, (this.player.time() - s.start) / (s.end - s.start)));
  }
  /** Play the path from clip i on: a chain of the clips that follow. */
  from(i: number): void { void this.player.chain(this.of().steps.slice(i).map((_, j) => this.clipOf(i + j))); }
  toggle(i: number): void { this.active() === i ? this.player.toggle() : this.from(i); }
}
