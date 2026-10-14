// An album: head, tracks, where else it is heard, what was written.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { DataService } from '../core/data.service';
import { TracksComponent, WrittenComponent } from '../shared/chips';
import { MdComponent } from '../shared/md';

@Component({
  selector: 'app-album',
  imports: [TracksComponent, WrittenComponent, MdComponent],
  template: `@if (page(); as v) {
    <div class="wrap">
      <div class="topbar"><a class="back" href="#/">← Trane</a></div>
      <div class="album-head">
        <div class="by">{{ v.a.artist }} · {{ v.a.year }}</div>
        <h1>{{ v.a.title }}</h1>
        @if (v.a.recorded) {<div class="rec">{{ v.a.recorded }}</div>}
        @if (v.a.personnel?.length) {<ul class="personnel">@for (p of v.a.personnel; track $index) {<li>{{ p }}</li>}</ul>}
        <app-md class="intro" [text]="v.a.intro"/>
      </div>
      <div class="h2">Tracks</div>
      <app-tracks [album]="v.a" [heard]="v.heard"/>
      @if (around().length) {
        <div class="h2">Around this record</div>
        <ul class="tl-links">@for (i of around(); track i.href) {<li><a [href]="i.href">{{ i.label }}</a> <span class="muted">{{ i.kind }}</span></li>}</ul>
      }
      <app-written [items]="v.a.literature || []" [album]="v.a"/>
      <div style="height:64px"></div>
    </div>
  } @else if (load.error(); as err) {
    <div class="wrap loading">Something went wrong: {{ err }}</div>
  } @else {
    <div class="wrap loading caps">Loading…</div>
  }`,
})
export class AlbumComponent {
  private readonly data = inject(DataService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  readonly album = input.required<string>();

  /** The loaded data, or undefined while loading and on an error. */
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : undefined));

  readonly load = resource({
    params: () => this.album(),
    loader: async ({ params: id }) => {
      const [a, heard] = await Promise.all([this.data.album(id), this.data.trace()]);
      return { a, heard };
    },
  });

  /** Where else the album is heard: its stop, its pairings, the threads that pass through it. */
  readonly around = computed(() => {
    const a = this.page()?.a, lib = this.data.lib();
    if (!a || !lib) return [];
    const pairs = lib.pairings.filter((p) => p.a?.album === a.id || p.b?.album === a.id);
    const threads = (lib.threads || []).filter((t) => t.clips.some((c) => c.album === a.id));
    return [
      ...(a.stop ? [{ href: `#/stop/${a.stop}`, label: 'The stop', kind: 'this record and its cousin' }] : []),
      ...pairs.map((p) => ({ href: `#/pair/${p.id}`, label: p.title, kind: 'pairing' })),
      ...threads.map((t) => ({ href: `#/thread/${t.id}`, label: t.title, kind: 'thread' })),
    ];
  });

  constructor() {
    effect(() => { const a = this.page()?.a; if (a) this.title.setTitle(`${a.title} · Trane`); });
    effect(() => { if (this.load.error()) void this.router.navigateByUrl('/'); });
  }
}
