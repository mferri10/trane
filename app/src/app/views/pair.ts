// A pairing: two clips that answer one question, each a card with its strip, on the one player.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { DataService } from '../core/data.service';
import { PlayerService, type PlayReq } from '../core/player.service';
import { ChipsComponent } from '../shared/chips';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe, MdComponent } from '../shared/md';
import { ListeningStripComponent, type Seek } from '../shared/strip';
import type { Album, Analysis, ClipSrc, Track } from '../core/types';

interface Side { s: ClipSrc; a: Album; t: Track; an: Analysis }

@Component({
  selector: 'app-pair',
  imports: [ChipsComponent, IconComponent, FmtPipe, InlinePipe, MdComponent, ListeningStripComponent],
  template: `@if (p(); as p) { @if (page(); as sides) {
    <div class="wrap">
      <div class="topbar"><a class="back" href="#/">← Trane</a></div>
      <div class="pair-head"><div class="years">{{ p.years }}</div><h1>{{ p.title }}</h1><p class="question" [innerHTML]="p.question | inline"></p></div>
      <div class="sides">
        @for (m of sides; track $index; let i = $index) {
          <div class="side" [class.playing]="on(i)">
            <div class="lab"><span class="letter">{{ 'AB'[i] }}</span><span class="num muted">{{ m.s.start | fmt }}–{{ m.s.end | fmt }}</span></div>
            <div class="who">{{ m.s.label }}</div>
            <a class="src" [href]="'#/album/' + m.a.id + '/' + m.t.id">{{ m.a.artist }} · {{ m.a.title }} ({{ m.a.year }}) →</a>
            <app-strip [an]="m.an" [sections]="m.t.sections" [notes]="m.t.notes" [range]="[m.s.start, m.s.end]" [withTempo]="false" [now]="nowOf(i)" (seek)="onSeek(i, $event)"/>
            <div class="stat"><div><div class="v">{{ avg(m) }}</div><div class="k">avg steadiness / 100</div></div>
              <button type="button" class="tbtn play" [attr.aria-label]="'Play ' + 'AB'[i]" (click)="toggle(i)"><app-icon [name]="on(i) ? 'pause' : 'play'"/></button></div>
          </div>
        }
      </div>
      <button type="button" class="both" id="both" (click)="both()">Play A, then B</button>
      <div class="h2">What to listen for</div>
      <app-md [text]="p.text"/>
      <app-chips [ids]="[p.concept]" style="margin:16px 0 64px"/>
    </div>
  } @else if (load.error(); as err) {
    <div class="wrap loading">Something went wrong: {{ err }}</div>
  } @else {
    <div class="wrap loading caps">Loading…</div>
  } }`,
})
export class PairComponent {
  private readonly data = inject(DataService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  readonly player = inject(PlayerService);
  readonly id = input.required<string>();

  readonly p = computed(() => this.data.lib()?.pairings.find((x) => x.id === this.id()) ?? null);

  /** The loaded data, or undefined while loading and on an error. */
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : undefined));

  readonly load = resource({
    params: () => this.id(),
    loader: async ({ params: id }): Promise<Side[]> => {
      const p = this.data.lib()?.pairings.find((x) => x.id === id);
      if (!p?.a || !p.b) throw new Error('no such pairing');
      return Promise.all([p.a, p.b].map(async (s) => {
        const a = await this.data.album(s.album);
        const t = a.tracks.find((x) => x.id === s.track);
        if (!t) throw new Error(`no track ${s.track}`);
        return { s, a, t, an: await this.data.analysis(s.album, s.track) };
      }));
    },
  });

  // Each side is a clip on the one player. The clip key tells which side is loaded; the stop page uses the same key.
  private clipOf(i: number): PlayReq {
    const m = this.page()![i];
    return { album: m.s.album, track: m.s.track, clip: { key: `pair:${this.id()}:${i}`, start: m.s.start, end: m.s.end, label: `${'AB'[i]} · ${m.s.label}` } };
  }
  readonly active = computed(() => { const k = this.player.clip()?.key; return k === `pair:${this.id()}:0` ? 0 : k === `pair:${this.id()}:1` ? 1 : -1; });
  on(i: number): boolean { return this.active() === i && !this.player.paused(); }
  nowOf(i: number): number { return this.active() === i ? this.player.time() : this.page()![i].s.start; }

  toggle(i: number): void {
    if (this.active() === i) this.player.toggle();
    else void this.player.play(this.clipOf(i));
  }
  both(): void { void this.player.chain([this.clipOf(0), this.clipOf(1)]); }
  onSeek(i: number, { t, commit }: Seek): void { if (commit) void this.player.play({ ...this.clipOf(i), at: t }); }

  /** Mean steadiness over the clip, 0–100. */
  avg(m: Side): number {
    const st = m.an.curveStep, xs = m.an.pulse.slice(Math.floor(m.s.start / st), Math.ceil(m.s.end / st));
    return xs.length ? Math.round((xs.reduce((q, v) => q + v, 0) / xs.length) * 100) : 0;
  }

  constructor() {
    effect(() => { const p = this.p(); if (p) this.title.setTitle(`${p.title} · Trane`); });
    effect(() => { if (this.load.error() || (this.data.lib() && !this.p())) void this.router.navigateByUrl('/'); });
  }
}
