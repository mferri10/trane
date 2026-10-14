// The interim stop page: the question and its two clips, the records with their album links, the theory text.
// The stop pane of the focus panel (trane-a46) replaces it; `#/stop/<id>` then redirects into the board.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { DataService } from '../core/data.service';
import { PlayerService, type PlayReq } from '../core/player.service';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe, MdComponent } from '../shared/md';
import type { TimelineRecord } from '../core/types';

const ROLE: Record<string, string> = { classic: 'Classic', avant: 'Avant cousin', also: 'Another answer' };

@Component({
  selector: 'app-stop',
  imports: [IconComponent, FmtPipe, InlinePipe, MdComponent],
  template: `@if (page(); as v) {
    <div class="wrap stop">
      <section class="q0">
        <div class="topbar"><a class="back" href="#/">← Trane</a></div>
        <div class="q0-in">
          <div class="caps muted">{{ v.c.year }}@if (v.cousin) { · {{ v.cousin.year }}}</div>
          @if (v.c.question) {<p class="question" [innerHTML]="v.c.question | inline"></p>} @else {<h1>{{ v.c.title }}</h1>}
          @if (sides(); as sides) {
            <div class="q-clips">
              @for (s of sides; track $index; let i = $index) {
                <button type="button" class="q-clip" [class.playing]="on(i)" (click)="toggle(i)">
                  <span class="tbtn play"><app-icon [name]="on(i) ? 'pause' : 'play'"/></span>
                  <span><span class="letter">{{ 'AB'[i] }}</span> {{ s.label }}<small class="num">{{ s.start | fmt }}–{{ s.end | fmt }}</small></span>
                </button>
              }
            </div>
          } @else if (v.c.question && !v.c.album) {<p class="muted">Not on the drive. The clips cannot play.</p>}
        </div>
      </section>
      <p class="muted" style="font-size:14px">An interim stop page.</p>
      <div class="h2">The records</div>
      <ul class="tl-links">
        @for (r of records(); track r.id) {
          <li>@if (r.album) {<a [href]="'#/album/' + r.album">{{ r.title }}</a>} @else {<b>{{ r.title }}</b>} <span class="muted">{{ r.artist }} · <span class="num">{{ r.year }}</span> · {{ role(r) }}</span>
            @if (r.relation && r.role !== 'classic') {<app-md [text]="r.relation"/>}</li>
        }
      </ul>
      @if (links().length) {
        <div class="h2">Go on</div>
        <ul class="tl-links">@for (l of links(); track l.href) {<li><a [href]="l.href">{{ l.label }}</a></li>}</ul>
      }
      @if (theory()) {
        <div class="h2">What was written</div>
        @if (v.c.essay) {<app-md [text]="v.c.essay"/>} @else {<p class="muted">No essay for this stop yet.</p>}
        @if (refs().length) {
          <details class="refs" open><summary class="caps">Sources</summary>
            <ol>@for (s of refs(); track $index) {<li><span [innerHTML]="s.cite | inline"></span>@if (s.href) { · <a [href]="s.href" target="_blank" rel="noopener">Source ↗</a>}</li>}</ol>
          </details>
        }
      }
      @if (v.c.canon) {<app-md class="canon" [text]="v.c.canon"/>}
      <div style="height:64px"></div>
    </div>
  } @else if (load.error(); as err) {
    <div class="wrap loading">Something went wrong: {{ err }}</div>
  } @else {
    <div class="wrap loading caps">Loading…</div>
  }`,
})
export class StopComponent {
  private readonly data = inject(DataService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  readonly player = inject(PlayerService);
  readonly id = input.required<string>();
  readonly theory = input(false);

  /** The loaded data, or undefined while loading and on an error. */
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : undefined));

  readonly load = resource({
    params: () => this.id(),
    loader: async ({ params: id }) => {
      const T = await this.data.timeline();
      const c = T.records.find((r) => r.id === id && r.role === 'classic');
      if (!c) throw new Error(`no stop ${id}`);
      const byId = Object.fromEntries(T.records.map((r) => [r.id, r]));
      return { T, c, cousin: (c.cousin && byId[c.cousin]) || null, others: c.others.map((x) => byId[x]).filter(Boolean) };
    },
  });

  readonly records = computed(() => { const v = this.page(); return v ? [v.c, v.cousin, ...v.others].filter((r): r is TimelineRecord => !!r) : []; });
  readonly p = computed(() => { const v = this.page(); return (v && this.data.lib()?.pairings.find((x) => x.id === v.c.pairing)) || null; });
  readonly sides = computed(() => { const p = this.p(), v = this.page(); return p?.a && p.b && v?.c.album ? [p.a, p.b] : null; });
  readonly links = computed(() => {
    const v = this.page(), lib = this.data.lib(), p = this.p();
    if (!v || !lib) return [];
    const albums = new Set(this.records().map((r) => r.album).filter(Boolean));
    const out: { href: string; label: string }[] = [];
    if (!this.theory() && (v.c.essay || v.c.refs?.length)) out.push({ href: `#/stop/${v.c.id}/theory`, label: 'Theory: what was written' });
    if (p) out.push({ href: `#/pair/${p.id}`, label: `Pairing: ${p.title}` });
    for (const x of lib.pairings) if (x !== p && (albums.has(x.a?.album) || albums.has(x.b?.album))) out.push({ href: `#/pair/${x.id}`, label: `Pairing: ${x.title}` });
    for (const t of lib.threads || []) if (t.clips.some((c) => albums.has(c.album))) out.push({ href: `#/thread/${t.id}`, label: `Thread: ${t.title}` });
    return out;
  });
  readonly refs = computed(() => {
    const v = this.page();
    if (!v) return [];
    const ids = [...new Set(this.records().flatMap((r) => r.refs || []))];
    return ids.map((i) => v.T.sources[i]).filter(Boolean);
  });

  role(r: TimelineRecord): string { return ROLE[r.role] || r.role; }

  // Layer 0: each clip plays through the one player. The key matches the pairing view's.
  private clipOf(i: number): PlayReq {
    const p = this.p()!, s = [p.a!, p.b!][i];
    return { album: s.album, track: s.track, clip: { key: `pair:${p.id}:${i}`, start: s.start, end: s.end, label: `${'AB'[i]} · ${s.label}` } };
  }
  readonly active = computed(() => { const k = this.player.clip()?.key, p = this.p(); return p && k === `pair:${p.id}:0` ? 0 : p && k === `pair:${p.id}:1` ? 1 : -1; });
  on(i: number): boolean { return this.active() === i && !this.player.paused(); }
  toggle(i: number): void { this.active() === i ? this.player.toggle() : void this.player.play(this.clipOf(i)); }

  constructor() {
    effect(() => { const v = this.page(); if (v) this.title.setTitle(`${v.c.title} · Trane`); });
    effect(() => { if (this.load.error()) void this.router.navigateByUrl('/'); });
  }
}
