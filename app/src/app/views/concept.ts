// A concept's own page: the definition, every moment that names it, its threads, pairings and literature.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { DataService } from '../core/data.service';
import { HearComponent, WrittenComponent } from '../shared/chips';
import { FmtPipe, GlossPipe, InlinePipe, MdComponent } from '../shared/md';
import type { UseNote } from '../core/types';

@Component({
  selector: 'app-concept',
  imports: [HearComponent, WrittenComponent, FmtPipe, GlossPipe, InlinePipe, MdComponent],
  template: `@if (c(); as c) {
    <div class="wrap concept-page">
      <div class="topbar"><a class="back" href="#/">← Trane</a></div>
      <div class="album-head">
        <div class="by">{{ c.tier === 'term' ? 'Term' : 'Concept' }}</div>
        <h1>{{ c.name }}</h1>
        @if (c.short) {<p class="short" [innerHTML]="c.short | inline"></p>}
      </div>
      <app-hear [concept]="c"/>
      @if (c.body) {<app-md [text]="c.body" [skip]="c.id"/>}
      @if (c.listen) {<div class="box"><div class="caps">Listen for</div><div [innerHTML]="c.listen | gloss:c.id"></div></div>}
      @if (c.later) {<div class="box"><div class="caps">Where it goes next</div><div [innerHTML]="c.later | gloss:c.id"></div></div>}
      @if (threads().length) {
        <div class="h2">Threads</div>
        <ul class="tl-links">@for (t of threads(); track t.id) {<li><a [href]="'#/thread/' + t.id">{{ t.title }}</a> <span class="muted">{{ t.clips.length }} clips</span></li>}</ul>
      }
      @if (pairings().length) {
        <div class="h2">Pairings</div>
        <ul class="tl-links">@for (p of pairings(); track p.id) {<li><a [href]="'#/pair/' + p.id">{{ p.title }}</a> <span class="muted num">{{ p.years || '' }}</span></li>}</ul>
      }
      @if (byAlbum().length) {
        <div class="h2">In the music</div>
        @for (g of byAlbum(); track g.album) {
          <div class="uses">
            <a class="uses-album" [href]="'#/album/' + g.album">{{ g.head.albumTitle }}</a> <span class="muted">{{ g.head.artist }} · {{ g.head.year || '' }}</span>
            <ul>@for (n of g.notes; track n.id) {
              <li><button type="button" class="at-play" [attr.data-play]="n.album + '/' + n.track + '/' + n.t">{{ n.title }}<span class="at-t num">{{ n.t | fmt }}</span></button>
                <a class="at-open" [href]="'#/album/' + n.album + '/' + n.track + '?t=' + n.t" [attr.aria-label]="'Open ' + n.trackTitle + ' at ' + (n.t | fmt)">{{ n.trackTitle }} ↗</a></li>
            }</ul>
          </div>
        }
      }
      <app-written [items]="page()?.excerpts || []"/>
      <div style="height:64px"></div>
    </div>
  }`,
})
export class ConceptComponent {
  private readonly data = inject(DataService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  readonly id = input.required<string>();

  readonly c = computed(() => this.data.concept(this.id()));
  /** The loaded data, or undefined while loading and on an error. */
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : undefined));
  readonly load = resource({ params: () => this.id(), loader: ({ params: id }) => this.data.conceptUses(id) });
  readonly threads = computed(() => (this.data.lib()?.threads || []).filter((t) => t.concept === this.id()));
  readonly pairings = computed(() => (this.data.lib()?.pairings || []).filter((p) => p.concept === this.id()));
  readonly byAlbum = computed(() => {
    const out: { album: string; head: UseNote; notes: UseNote[] }[] = [];
    for (const n of this.page()?.notes || []) {
      const last = out[out.length - 1];
      if (last?.album === n.album) last.notes.push(n);
      else out.push({ album: n.album, head: n, notes: [n] });
    }
    return out;
  });

  constructor() {
    effect(() => { const c = this.c(); if (c) this.title.setTitle(`${c.name} · Trane`); });
    effect(() => { if (this.data.lib() && !this.c()) void this.router.navigateByUrl('/'); });
  }
}
