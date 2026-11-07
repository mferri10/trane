// A thread's clips, in recording order: "Play the thread", then one card per clip. A card is a small record card: the
// year and the time span, then the album cover, the clip's label, the artist and the album, the track line and the
// play button; then the clip's line (what changed since the clip before), the user's "Listened" toggle for the clip (its `key`,
// trane-a76; on the left, clear of the floating Ask more) and "In the stops →", the block of the record's stop. The cover and the album title open the album page at its head (`#/album/<album>`); the track line
// opens the album page at the clip (`#/album/<album>/<track>?t=<start>`). The Threads tab and the thread pane both
// render it. Each clip is a clip on the one player, keys `thread:<id>:<i>`, so the playing card lights wherever it
// shows. "In the stops →" is `a[href][data-go]`: on the Threads tab the link navigates; on the page the click handler
// takes the `data-go` and scrolls to the block with the panes kept. The album links are plain links on every route.

import { Component, computed, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService, type PlayReq } from '../core/player.service';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { FmtPipe, MdComponent } from '../shared/md';
import { ListenedComponent } from '../shared/chips';
import { stopOf } from './pure';

@Component({
  selector: 'app-thread-clips',
  imports: [CoverDirective, IconComponent, FmtPipe, MdComponent, ListenedComponent],
  template: `@if (th(); as th) {
    <button type="button" class="both" (click)="from(0)">Play the thread</button>
    <ol class="thread">
      @for (m of clips(); track $index; let i = $index) {
        <li class="side tclip" [class.playing]="on(i)">
          <div class="lab"><span class="letter">{{ m.a.year || '' }}</span><span class="num muted">{{ m.c.start | fmt }}–{{ m.c.end | fmt }}</span></div>
          <div class="tclip-row">
            <a class="cover" [href]="'#/album/' + m.a.id" [attr.aria-label]="m.a.title + ', album page'"><img [appCover]="m.cover" [size]="coverSizes" alt="" loading="lazy"></a>
            <div class="what"><div class="who">{{ m.c.label || m.title }}</div>
              <div class="rec">@if (m.a.artist) {<span>{{ m.a.artist }} · </span>}<a class="album" [href]="'#/album/' + m.a.id">{{ m.a.title }}</a></div>
              <a class="src" [href]="'#/album/' + m.a.id + '/' + m.c.track + '?t=' + m.c.start">{{ m.title }}</a></div>
            <button type="button" class="tbtn play" [attr.aria-label]="'Play from clip ' + (i + 1)" (click)="toggle(i)"><app-icon [name]="on(i) ? 'pause' : 'play'"/></button>
          </div>
          <div class="tclip-bar"><i [style.width.%]="share(i) * 100"></i></div>
          @if (m.c.line) {<app-md class="tclip-line" [text]="m.c.line"/>}
          <div class="foot"><app-listened kind="clip" [id]="m.c.key"/>@if (m.stop) {<a class="stops" [href]="'#/stops/' + m.stop" [attr.data-go]="m.record">In the stops →</a>}</div>
        </li>
      }
    </ol>
  }`,
  styles: `
    :host { display: block; }
    .tclip-row { align-items: flex-start; }
    .cover { flex: none; display: block; width: 64px; height: 64px; border-radius: 3px; overflow: hidden; background: var(--rule); }
    .cover img { display: block; width: 100%; height: 100%; object-fit: cover; }
    .what { flex: 1; min-width: 0; }
    .side .who { line-height: 1.25; }
    .rec { margin-top: 2px; font-size: 14px; color: var(--muted); }
    .rec .album { color: inherit; font-style: italic; text-decoration: none; }
    .side .src { display: block; font-size: 14px; color: var(--ink); text-decoration: none; margin-top: 1px; }
    .cover:hover, .rec .album:hover, .side .src:hover { opacity: .8; }
    .rec .album:hover, .side .src:hover { text-decoration: underline; }
    @media (max-width: 680px) { .cover { width: 48px; height: 48px; } }
    .foot { display: flex; align-items: center; flex-wrap: wrap; gap: 16px; margin-top: 10px; }
    .stops { display: inline-block; color: var(--accent); text-decoration: none; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
  `,
})
export class ThreadClipsComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly id = input.required<string>();
  /** The cover's drawn width: 64 px, 48 px on a phone (the CSS below). */
  readonly coverSizes = '(max-width: 680px) 48px, 64px';

  readonly th = computed(() => (this.data.lib()?.threads || []).find((x) => x.id === this.id()) ?? null);
  readonly clips = computed(() => {
    const th = this.th(), lib = this.data.lib(), records = this.data.tl()?.records || [];
    if (!th || !lib) return [];
    return th.clips.map((c) => {
      const a = lib.albums.find((x) => x.id === c.album) || { id: c.album, title: c.album, artist: '', year: 0, tracks: [], record: null };
      const record = a.record || null;
      return { c, a, cover: record || a.id, title: a.tracks.find((t) => t.id === c.track)?.title || c.track, record, stop: record ? stopOf(records, record) : null };
    });
  });

  private clipOf(i: number): PlayReq {
    const { c } = this.clips()[i], th = this.th()!;
    return { album: c.album, track: c.track, clip: { key: `thread:${th.id}:${i}`, start: c.start, end: c.end, label: `${th.title} · ${c.label}` } };
  }
  readonly active = computed(() => {
    const k = this.player.clip()?.key, pre = `thread:${this.id()}:`;
    return k?.startsWith(pre) ? +k.slice(pre.length) : -1;
  });
  on(i: number): boolean { return this.active() === i && !this.player.paused(); }
  share(i: number): number {
    if (this.active() !== i) return 0;
    const { c } = this.clips()[i];
    return Math.min(1, Math.max(0, (this.player.time() - c.start) / (c.end - c.start)));
  }
  /** Play the thread from clip i on: a chain of the clips that follow. */
  from(i: number): void { void this.player.chain(this.clips().slice(i).map((_, j) => this.clipOf(i + j))); }
  toggle(i: number): void { this.active() === i ? this.player.toggle() : this.from(i); }
}
