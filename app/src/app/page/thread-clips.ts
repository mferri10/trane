// A thread's clips, in recording order: "Play the thread", then one card per clip with the year, the time span, the
// play button, the record and track line (a link to the track page), the clip's line (what changed since the clip
// before) and "In the stops →", the block of the record's stop. The Threads tab and the thread pane both render it.
// Each clip is a clip on the one player, keys `thread:<id>:<i>`, so the playing card lights wherever it shows.
// "In the stops →" is `a[href][data-go]`: on the Threads tab the link navigates; on the page the click handler takes
// the `data-go` and scrolls to the block with the panes kept.

import { Component, computed, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService, type PlayReq } from '../core/player.service';
import { IconComponent } from '../shared/icon';
import { FmtPipe, MdComponent } from '../shared/md';
import { stopOf } from './pure';

@Component({
  selector: 'app-thread-clips',
  imports: [IconComponent, FmtPipe, MdComponent],
  template: `@if (th(); as th) {
    <button type="button" class="both" (click)="from(0)">Play the thread</button>
    <ol class="thread">
      @for (m of clips(); track $index; let i = $index) {
        <li class="side tclip" [class.playing]="on(i)">
          <div class="lab"><span class="letter">{{ m.a.year || '' }}</span><span class="num muted">{{ m.c.start | fmt }}–{{ m.c.end | fmt }}</span></div>
          <div class="tclip-row">
            <button type="button" class="tbtn play" [attr.aria-label]="'Play from clip ' + (i + 1)" (click)="toggle(i)"><app-icon [name]="on(i) ? 'pause' : 'play'"/></button>
            <div class="what"><div class="who">{{ m.c.label || m.title }}</div>
              <a class="src" [href]="'#/album/' + m.a.id + '/' + m.c.track + '?t=' + m.c.start">{{ m.a.artist }} · {{ m.a.title }} · {{ m.title }}</a></div>
          </div>
          <div class="tclip-bar"><i [style.width.%]="share(i) * 100"></i></div>
          @if (m.c.line) {<app-md class="tclip-line" [text]="m.c.line"/>}
          @if (m.stop) {<a class="stops" [href]="'#/stops/' + m.stop" [attr.data-go]="m.record">In the stops →</a>}
        </li>
      }
    </ol>
  }`,
  styles: `
    :host { display: block; }
    .what { min-width: 0; }
    .side .src { display: block; font-size: 14px; color: var(--muted); text-decoration: none; }
    .stops { display: inline-block; margin-top: 10px; color: var(--accent); text-decoration: none; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
  `,
})
export class ThreadClipsComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly id = input.required<string>();

  readonly th = computed(() => (this.data.lib()?.threads || []).find((x) => x.id === this.id()) ?? null);
  readonly clips = computed(() => {
    const th = this.th(), lib = this.data.lib(), records = this.data.tl()?.records || [];
    if (!th || !lib) return [];
    return th.clips.map((c) => {
      const a = lib.albums.find((x) => x.id === c.album) || { id: c.album, title: c.album, artist: '', year: 0, tracks: [], record: null };
      const record = a.record || null;
      return { c, a, title: a.tracks.find((t) => t.id === c.track)?.title || c.track, record, stop: record ? stopOf(records, record) : null };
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
