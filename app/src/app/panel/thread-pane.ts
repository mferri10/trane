// A thread as a pane: one concept across the albums, clip after clip, in recording order. The board draws the same
// thread as a line; its knots play the same clips with the same keys. `#/thread/<id>` redirects here.

import { Component, computed, effect, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService, type PlayReq } from '../core/player.service';
import { ChipsComponent } from '../shared/chips';
import { IconComponent } from '../shared/icon';
import { FmtPipe, MdComponent } from '../shared/md';
import { atOf } from '../board/view';
import { PanelService } from './panel.service';

@Component({
  selector: 'app-thread-pane',
  imports: [ChipsComponent, IconComponent, FmtPipe, MdComponent],
  template: `@if (th(); as th) {
    <div class="pair-head"><div class="years">Thread · {{ clips().length }} clips</div><h2>{{ th.title }}</h2>
      @if (th.intro) {<app-md [text]="th.intro"/>}</div>
    <button type="button" class="both" id="all" (click)="from(0)">Play the thread</button>
    <ol class="thread">
      @for (m of clips(); track $index; let i = $index) {
        <li class="side tclip" [class.playing]="on(i)">
          <div class="lab"><span class="letter">{{ m.a.year || '' }}</span><span class="num muted">{{ m.c.start | fmt }}–{{ m.c.end | fmt }}</span></div>
          <div class="tclip-row">
            <button type="button" class="tbtn play" [attr.aria-label]="'Play from clip ' + (i + 1)" (click)="toggle(i)"><app-icon [name]="on(i) ? 'pause' : 'play'"/></button>
            <div><div class="who">{{ m.c.label || m.title }}</div>
              @if (m.record) {<button type="button" class="src" [attr.data-go]="'track:' + atOf(m.record, m.c.track)">{{ m.a.artist }} · {{ m.a.title }} · {{ m.title }} →</button>}
              @else {<a class="src" [href]="'#/album/' + m.a.id + '/' + m.c.track + '?t=' + m.c.start">{{ m.a.artist }} · {{ m.a.title }} · {{ m.title }} →</a>}</div>
          </div>
          <div class="tclip-bar"><i [style.width.%]="share(i) * 100"></i></div>
          <app-md class="tclip-line" [text]="m.c.line"/>
        </li>
      }
    </ol>
    <app-chips [ids]="[th.concept]" style="margin:16px 0 0"/>
  } @else if (data.lib()) {<div class="loading">No such thread</div>}`,
  styles: `
    .pair-head { padding: 0 0 6px; }
    .pair-head h2 { font: 600 30px/1 "Oswald", sans-serif; text-transform: uppercase; margin: 4px 0 10px; }
    .side .src { border: 0; background: none; padding: 0; cursor: pointer; text-align: left; font-size: 14px; color: var(--muted); }
  `,
})
export class ThreadPaneComponent {
  readonly data = inject(DataService);
  private readonly panel = inject(PanelService);
  readonly player = inject(PlayerService);
  readonly id = input.required<string>();
  readonly atOf = atOf;

  readonly th = computed(() => (this.data.lib()?.threads || []).find((x) => x.id === this.id()) ?? null);
  readonly clips = computed(() => {
    const th = this.th(), lib = this.data.lib();
    if (!th || !lib) return [];
    return th.clips.map((c) => {
      const a = lib.albums.find((x) => x.id === c.album) || { id: c.album, title: c.album, artist: '', year: 0, tracks: [], record: null };
      return { c, a, title: a.tracks.find((t) => t.id === c.track)?.title || c.track, record: a.record || null };
    });
  });

  // Each clip is a clip on the one player, with the board's keys. Play on a card plays the thread from that clip on.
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
  from(i: number): void { void this.player.chain(this.clips().slice(i).map((_, j) => this.clipOf(i + j))); }
  toggle(i: number): void { this.active() === i ? this.player.toggle() : this.from(i); }

  constructor() {
    effect(() => { const th = this.th(); if (th) this.panel.setLabel({ kind: 'thread', id: this.id() }, th.title); });
  }
}
