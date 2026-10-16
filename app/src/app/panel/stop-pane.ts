// The stop pane: one stop read top to bottom (docs/ux-map.md, "The stop pane"). Layer 0 is the question and its two
// clips; 1 the classic; 2 the cousin and any further answer, with the relation and "Also hear"; then the canon line,
// the returns, what to open next (the theory, the pairings and the threads of these albums) and the links out.
// Nothing is locked. An empty field hides its section. One file answers the whole stop: `stop/<id>.json`.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService, type PlayReq } from '../core/player.service';
import { key } from '../core/util';
import { HeardComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe, MdComponent } from '../shared/md';
import { gapLabel } from './focus';
import { PanelService } from './panel.service';
import type { Stop, StopRecord, Trace } from '../core/types';

const ROLE: Record<string, string> = { classic: 'Classic', avant: 'Avant cousin', also: 'Another answer' };
const offDrive = (r: StopRecord) => (r.state === 'not_owned' ? 'Not on the drive.' : 'On the drive. Not annotated yet.');

/** One record of the stop: cover, title, personnel, history, reception, importance, the featured track's play button. */
@Component({
  selector: 'app-stop-card',
  imports: [HeardComponent, IconComponent, MdComponent, CoverDirective],
  template: `@if (r(); as r) {
    <div class="card-head">
      <img class="cover" [appCover]="r.id" [size]="84" alt="" loading="lazy">
      <div class="head-text">
        <div class="by caps">{{ label() }} · <span class="num">{{ r.year }}</span></div>
        <h3>{{ r.title }}<app-heard [on]="heard()?.records?.[r.id]"/></h3>
        <div class="muted">{{ r.artist }}</div>
      </div>
    </div>
    @if (r.personnel.length) {<ul class="personnel">@for (p of r.personnel; track $index) {<li>{{ p }}</li>}</ul>}
    @if (r.history) {<app-md [text]="r.history"/>} @else if (!r.reception && !r.importance && r.why) {<app-md [text]="r.why"/>}
    @if (r.reception) {<h4 class="caps">At the time</h4><app-md [text]="r.reception"/>}
    @if (r.importance) {<h4 class="caps">Why it matters</h4><app-md [text]="r.importance"/>}
    @if (r.album) {
      <div class="feat">
        @if (featured(); as f) {
          <button type="button" class="tbtn play sm" [attr.aria-label]="playing() ? 'Pause' : 'Play'" (click)="toggle()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
          <span class="line"><b>Featured</b> · {{ f.title }}</span>
        }
        <button type="button" class="more" [attr.data-go]="'record:' + r.id">The record on the board →</button>
      </div>
    } @else {<p class="muted">{{ offDrive(r) }}</p>}
  }`,
  styles: `
    :host { display: block; margin-top: 28px; }
    .card-head { display: flex; gap: 14px; align-items: center; }
    .cover { width: 84px; height: 84px; border-radius: 4px; object-fit: cover; background: var(--rule); flex: none; box-shadow: var(--shadow); }
    .head-text { min-width: 0; }
    .by { font-size: 12px; color: var(--muted); }
    h3 { font: 600 24px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 2px 0 4px; }
    h4 { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; color: var(--accent); margin: 16px 0 4px; }
    .personnel { margin: 12px 0; }
    app-md { margin-top: 10px; }
    .feat { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin-top: 14px; }
    .feat .tbtn { flex: none; }
    .line { font-size: 14px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .line b { font-weight: 600; color: var(--accent); }
    .more { margin-left: auto; border: 0; background: none; padding: 6px 0; color: var(--accent); cursor: pointer; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
  `,
})
export class StopCardComponent {
  readonly player = inject(PlayerService);
  readonly r = input.required<StopRecord>();
  readonly v = input.required<Stop>();
  readonly label = input('');
  readonly heard = input<Trace | null>(null);
  offDrive = offDrive;

  /** The featured track, from the stop's album lists; else the album's first track. */
  readonly featured = computed(() => {
    const r = this.r(), a = r.album ? this.v().albums[r.album] : null;
    return a?.tracks.find((t) => t.id === r.featured) || a?.tracks[0] || null;
  });
  private readonly key = computed(() => { const f = this.featured(), a = this.r().album; return f && a ? key(a, f.id) : null; });
  readonly following = computed(() => !!this.key() && this.player.loaded() === this.key());
  readonly playing = computed(() => this.following() && !this.player.paused());

  toggle(): void {
    const f = this.featured(), a = this.r().album;
    if (!f || !a) return;
    if (this.following()) this.player.toggle();
    else void this.player.play({ album: a, track: f.id, at: this.player.savedPos(a, f.id) });
  }
}

@Component({
  selector: 'app-stop-pane',
  imports: [StopCardComponent, IconComponent, FmtPipe, InlinePipe, MdComponent],
  template: `@if (page(); as v) {
    <section class="q0">
      <div class="caps muted small">{{ v.classic.year }}@if (v.cousin) { · {{ v.cousin.year }}}</div>
      @if (v.classic.question) {<p class="question" [innerHTML]="v.classic.question | inline"></p>} @else {<h2>{{ v.classic.title }}</h2>}
      @if (sides(); as sides) {
        <div class="q-clips">
          @for (s of sides; track $index; let i = $index) {
            <button type="button" class="q-clip" [class.playing]="on(i)" (click)="toggle(i)">
              <span class="tbtn play"><app-icon [name]="on(i) ? 'pause' : 'play'"/></span>
              <span><span class="letter">{{ 'AB'[i] }}</span> {{ s.label }}<small class="num">{{ s.start | fmt }}–{{ s.end | fmt }}</small></span>
            </button>
          }
        </div>
      } @else if (v.classic.question && !v.classic.album) {<p class="muted">{{ offDrive(v.classic) }} The clips cannot play.</p>}
    </section>

    <app-stop-card [r]="v.classic" [v]="v" label="Classic" [heard]="heard()"/>

    @if (v.cousin; as c) {
      <div class="gap caps">{{ gap(c.year - v.classic.year) }}</div>
      <app-stop-card [r]="c" [v]="v" label="Avant cousin" [heard]="heard()"/>
      @if (c.relation) {<h4 class="caps">The two records</h4><app-md [text]="c.relation"/>}
    } @else {<p class="muted" style="margin-top:24px">No avant cousin chosen yet.</p>}
    @for (r of v.others; track r.id) {
      <div class="gap caps">{{ gap(r.year - v.classic.year) }}</div>
      <app-stop-card [r]="r" [v]="v" label="Another answer" [heard]="heard()"/>
      @if (r.relation) {<h4 class="caps">The records together</h4><app-md [text]="r.relation"/>}
    }
    @if (also().length) {
      <h4 class="caps">Also hear</h4>
      <ul class="also">@for (h of also(); track h.id) {<li><b>{{ h.title }}</b> <span class="muted">{{ h.artist }} · <span class="num">{{ h.year }}</span></span>@if (h.why) {<app-md [text]="h.why"/>}</li>}</ul>
    }

    @if (v.classic.canon) {<app-md class="canon" [text]="v.classic.canon"/>}

    @if (returns().length) {
      <div class="h2">Heard before</div>
      <ul class="tl-links">@for (x of returns(); track x.id) {<li><button type="button" class="link" [attr.data-go]="'stop:' + x.id" [attr.data-pane]="'stop:' + x.id">{{ x.title }}</button>@if (x.why) { · <span [innerHTML]="x.why | inline"></span>}</li>}</ul>
    }

    @if (deeper().length) {
      <div class="h2">Go deeper</div>
      <ul class="tl-links">@for (d of deeper(); track d.pane) {<li><button type="button" class="link" [attr.data-pane]="d.pane">{{ d.label }}</button> <span class="muted">{{ d.kind }}</span></li>}</ul>
    }

    @if (links().length) {
      <div class="h2">Find more</div>
      <ul class="tl-links">@for (l of links(); track $index) {<li><a [href]="l.url" target="_blank" rel="noopener">{{ l.label }} ↗</a> <span class="muted">· {{ l.rec }}@if (l.kind) { · {{ l.kind }}}</span></li>}</ul>
    }
    @if (refs().length) {
      <details class="refs"><summary class="caps">Sources</summary>
        <ol>@for (s of refs(); track $index) {<li><span [innerHTML]="s.cite | inline"></span>@if (s.href) { · <a [href]="s.href" target="_blank" rel="noopener">Source ↗</a>}</li>}</ol>
      </details>
    }
  } @else if (load.error(); as err) {<div class="loading">Something went wrong: {{ err }}</div>} @else {<div class="loading caps">Loading…</div>}`,
  styles: `
    .small { font-size: 12px; }
    .q0 { gap: 10px; }
    .q0 .question { font-size: 23px; }
    h2 { font: 600 30px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 0; }
    h4 { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; color: var(--accent); margin: 18px 0 4px; }
    .gap { font-size: 12px; color: var(--muted); margin-top: 32px; padding-top: 10px; border-top: 1px dashed var(--rule); text-align: center; }
    .also { list-style: none; margin: 0; padding: 0; }
    .also li { padding: 8px 0; border-bottom: 1px solid var(--rule); }
    .also .md { font-size: 15px; margin-top: 2px; }
    .link { border: 0; background: none; padding: 0; cursor: pointer; font: 600 17px "Newsreader", serif; color: var(--accent); text-align: left; }
    .tl-links a { color: var(--accent); }
    .h2 { margin-top: 36px; }
  `,
})
export class StopPaneComponent {
  private readonly data = inject(DataService);
  private readonly panel = inject(PanelService);
  readonly player = inject(PlayerService);
  readonly id = input.required<string>();
  gap = gapLabel;
  offDrive = offDrive;

  readonly load = resource({
    params: () => this.id(),
    loader: async ({ params: id }) => { const [v, heard, T] = await Promise.all([this.data.stop(id), this.data.trace(), this.data.timeline()]); return { v, heard, T }; },
  });
  readonly page = computed(() => (this.load.hasValue() ? this.load.value().v : undefined));
  readonly heard = computed(() => (this.load.hasValue() ? this.load.value().heard : null));
  private readonly byId = computed(() => new Map((this.load.hasValue() ? this.load.value().T.records : []).map((r) => [r.id, r])));

  readonly records = computed(() => { const v = this.page(); return v ? [v.classic, v.cousin, ...v.others].filter((r): r is StopRecord => !!r) : []; });
  readonly p = computed(() => this.page()?.pairing ?? null);
  readonly sides = computed(() => { const p = this.p(), v = this.page(); return p?.a && p.b && v?.classic.album ? [p.a, p.b] : null; });

  readonly also = computed(() => (this.page()?.classic.also_hear || []).map((h) => ({ ...h, ...this.byId().get(h.id) })).filter((h) => h.title));
  readonly returns = computed(() => (this.page()?.classic.returns || [])
    .map((x) => (typeof x === 'string' ? { id: x, why: '' } : (x as { id: string; why?: string })))
    .map((x) => ({ ...x, title: this.byId().get(x.id)?.title || '' })).filter((x) => x.title));

  /** The theory, then the other pairings of these albums and the threads through them, each a pane. */
  readonly deeper = computed(() => {
    const v = this.page(), lib = this.data.lib(), p = this.p();
    if (!v || !lib) return [];
    const albums = new Set<string | null | undefined>(this.records().map((r) => r.album));
    const out: { pane: string; label: string; kind: string }[] = [];
    if (v.classic.essay || v.classic.essay_refs.length || this.records().some((r) => r.album)) out.push({ pane: `theory:${v.id}`, label: 'What was written', kind: 'theory' });
    for (const x of lib.pairings) if (x !== p && x.id !== p?.id && (albums.has(x.a?.album) || albums.has(x.b?.album))) out.push({ pane: `pair:${x.id}`, label: x.title, kind: 'pairing' });
    for (const t of lib.threads || []) if (t.clips.some((c) => albums.has(c.album))) out.push({ pane: `thread:${t.id}`, label: t.title, kind: 'thread' });
    return out;
  });
  readonly links = computed(() => this.records().flatMap((r) => r.links.filter((l) => l.url).map((l) => ({ ...l, rec: r.title }))));
  readonly refs = computed(() => {
    const v = this.page();
    if (!v) return [];
    const ids = [...new Set(this.records().flatMap((r) => r.refs))];
    return ids.map((i) => v.sources[i]).filter(Boolean);
  });

  role(r: StopRecord): string { return ROLE[r.role] || r.role; }

  // Layer 0: each clip plays through the one player, with the pairing's keys, so the stop cell shows the same clip playing.
  private clipOf(i: number): PlayReq {
    const p = this.p()!, s = [p.a!, p.b!][i];
    return { album: s.album, track: s.track, clip: { key: `pair:${p.id}:${i}`, start: s.start, end: s.end, label: `${'AB'[i]} · ${s.label}` } };
  }
  readonly active = computed(() => { const k = this.player.clip()?.key, p = this.p(); return p && k === `pair:${p.id}:0` ? 0 : p && k === `pair:${p.id}:1` ? 1 : -1; });
  on(i: number): boolean { return this.active() === i && !this.player.paused(); }
  toggle(i: number): void { this.active() === i ? this.player.toggle() : void this.player.play(this.clipOf(i)); }

  constructor() {
    effect(() => { const v = this.page(); if (v) this.panel.setLabel({ kind: 'stop', id: this.id() }, v.classic.title); });
  }
}
