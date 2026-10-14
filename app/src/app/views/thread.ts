// A thread: one concept across the albums, clip after clip, in recording order.

import { Component, computed, effect, inject, input } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { DataService } from '../core/data.service';
import { PlayerService, type PlayReq } from '../core/player.service';
import { ChipsComponent } from '../shared/chips';
import { IconComponent } from '../shared/icon';
import { FmtPipe, MdComponent } from '../shared/md';

@Component({
  selector: 'app-thread',
  imports: [ChipsComponent, IconComponent, FmtPipe, MdComponent],
  template: `@if (th(); as th) {
    <div class="wrap">
      <div class="topbar"><a class="back" href="#/">← Trane</a></div>
      <div class="pair-head"><div class="years">Thread · {{ clips().length }} clips</div><h1>{{ th.title }}</h1>
        @if (th.intro) {<app-md [text]="th.intro"/>}</div>
      <button type="button" class="both" id="all" (click)="from(0)">Play the thread</button>
      <ol class="thread">
        @for (m of clips(); track $index; let i = $index) {
          <li class="side tclip" [class.playing]="on(i)">
            <div class="lab"><span class="letter">{{ m.a.year || '' }}</span><span class="num muted">{{ m.c.start | fmt }}–{{ m.c.end | fmt }}</span></div>
            <div class="tclip-row">
              <button type="button" class="tbtn play" [attr.aria-label]="'Play from clip ' + (i + 1)" (click)="toggle(i)"><app-icon [name]="on(i) ? 'pause' : 'play'"/></button>
              <div><div class="who">{{ m.c.label || m.title }}</div>
                <a class="src" [href]="'#/album/' + m.a.id + '/' + m.c.track + '?t=' + m.c.start">{{ m.a.artist }} · {{ m.a.title }} · {{ m.title }} →</a></div>
            </div>
            <div class="tclip-bar"><i [style.width.%]="share(i) * 100"></i></div>
            <app-md class="tclip-line" [text]="m.c.line"/>
          </li>
        }
      </ol>
      <app-chips [ids]="[th.concept]" style="margin:16px 0 64px"/>
    </div>
  }`,
})
export class ThreadComponent {
  private readonly data = inject(DataService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  readonly player = inject(PlayerService);
  readonly id = input.required<string>();

  readonly th = computed(() => (this.data.lib()?.threads || []).find((x) => x.id === this.id()) ?? null);
  readonly clips = computed(() => {
    const th = this.th(), lib = this.data.lib();
    if (!th || !lib) return [];
    return th.clips.map((c) => {
      const a = lib.albums.find((x) => x.id === c.album) || { id: c.album, title: c.album, artist: '', year: 0, tracks: [] };
      return { c, a, title: a.tracks.find((t) => t.id === c.track)?.title || c.track };
    });
  });

  // Each clip is a clip on the one player. Play on a card plays the thread from that clip on.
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
    effect(() => { const th = this.th(); if (th) this.title.setTitle(`${th.title} · Trane`); });
    effect(() => { if (this.data.lib() && !this.th()) void this.router.navigateByUrl('/'); });
  }
}
