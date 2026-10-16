// The four cell templates of the board, one per zoom level, and the intro cell. Each is laid out at its level's
// authored scale (`K[level]` in view.ts) and never grows: a cell says one line, and the rest opens elsewhere.
// Taps are declared as `data-go="<level>:<at>"` and `data-pane="<kind>:<id>"`; the board handles them.

import { Component, computed, inject, input, resource, signal, untracked, effect } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService } from '../core/player.service';
import { PrefsService } from '../core/prefs.service';
import { motifAt, motifLine, motifsOf } from '../core/roll';
import { LANES, chorusLines, sectionAt, spanBars } from '../core/viz';
import { fmt, key } from '../core/util';
import { HeardComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { FormPanelComponent } from '../shared/form-panel';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe } from '../shared/md';
import { NoteRollComponent } from '../shared/roll';
import { ListeningStripComponent, type Seek } from '../shared/strip';
import type { Note, TimelineRecord, Trace } from '../core/types';
import type { Node } from './layout';
import { atOf } from './view';

export const ROLE: Record<string, string> = { classic: 'Classic', avant: 'Avant cousin', also: 'Another answer' };

/** The decade cell: the cover, the year, the heard mark. The intro cell is the brand and "start here". The board
 * fits a phone's width at about 0.4 of the authored scale, so the cover's `sizes` says 44 px there: the 160 file. */
@Component({
  selector: 'app-cell-decade',
  imports: [HeardComponent, CoverDirective],
  template: `@if (n().r; as r) {
    <img class="cover" [appCover]="r.id" size="(max-width: 700px) 44px, 108px" [alt]="r.title" [title]="r.artist + ' · ' + r.title" loading="lazy">
    <div class="line num">{{ r.year }}<app-heard [on]="heard()?.records?.[r.id]"/></div>
  } @else {
    <div class="brand">Tra<span>ne</span></div>
    <div class="line">Start here →</div>
  }`,
  styles: `
    :host { display: flex; flex-direction: column; height: 100%; padding: 6px; gap: 3px; }
    .cover { width: 100%; aspect-ratio: 1; object-fit: cover; border-radius: 3px; background: var(--rule); display: block; }
    .line { font: 400 12px "Oswald", sans-serif; letter-spacing: .08em; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .brand { font: 600 34px/1 "Oswald", sans-serif; text-transform: uppercase; margin: 24px 0 8px; }
    .brand span { color: var(--accent); }
  `,
})
export class DecadeCellComponent {
  readonly n = input.required<Node>();
  readonly heard = input<Trace | null>(null);
}

/** The stop cell: for a classic, its question and the two clips of its pairing; for its cousin and the other answers,
 * the cover, the title and one line on why it is here. */
@Component({
  selector: 'app-cell-stop',
  imports: [HeardComponent, IconComponent, FmtPipe, InlinePipe, CoverDirective],
  template: `@if (n().r; as r) {
    <div class="head">
      <img class="cover" [appCover]="r.id" [size]="64" alt="" loading="lazy">
      <div class="head-text">
        <div class="by caps">{{ r.year }} · {{ role(r) }}</div>
        <div class="title">{{ r.title }}<app-heard [on]="heard()?.records?.[r.id]"/></div>
        <div class="artist">{{ r.artist }}</div>
      </div>
    </div>
    @if (r.role === 'classic') {
      @if (r.question) {<p class="q" [innerHTML]="r.question | inline"></p>} @else {<p class="why" [innerHTML]="r.why | inline"></p>}
      @if (sides(); as sides) {
        <div class="clips">
          @for (s of sides; track $index; let i = $index) {
            <button type="button" class="clip" [class.playing]="on(i)" (click)="toggle(i)">
              <span class="tbtn play"><app-icon [name]="on(i) ? 'pause' : 'play'"/></span>
              <span class="clip-text"><span class="letter">{{ 'AB'[i] }}</span>{{ s.label }}<small class="num">{{ s.start | fmt }}–{{ s.end | fmt }}</small></span>
            </button>
          }
        </div>
      } @else if (!r.album) {<div class="line muted">Not annotated yet</div>}
      <button type="button" class="more" [attr.data-pane]="'stop:' + r.id">The stop →</button>
    } @else {
      <p class="why" [innerHTML]="r.why | inline"></p>
      @if (r.album) {<button type="button" class="more" [attr.data-go]="'record:' + r.id">The record →</button>}
      @else {<div class="line muted">Not annotated yet</div>}
    }
  } @else {
    <div class="brand">Tra<span>ne</span></div>
    <p class="q">Why does this sound like this?</p>
    <p class="why">Twelve classic records, each with an avant-garde cousin, and the question the pair asks.</p>
    <button type="button" class="more" data-pane="text:intro">Start here →</button>
  }`,
  styles: `
    :host { display: flex; flex-direction: column; height: 100%; padding: 14px; gap: 10px; }
    .head { display: flex; gap: 12px; align-items: center; }
    .cover { width: 64px; height: 64px; border-radius: 3px; object-fit: cover; background: var(--rule); flex: none; }
    .head-text { min-width: 0; }
    .by { font-size: 11px; color: var(--muted); }
    .title { font: 600 19px/1.1 "Oswald", sans-serif; text-transform: uppercase; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .artist { font-size: 14px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .q { font-style: italic; font-size: 17px; line-height: 1.3; margin: 0; display: -webkit-box; -webkit-line-clamp: 5; -webkit-box-orient: vertical; overflow: hidden; }
    .why { font-size: 15px; line-height: 1.35; margin: 0; color: var(--muted); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
    .line { font: 400 12px "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .clips { display: grid; gap: 8px; }
    .clip { display: flex; align-items: center; gap: 10px; text-align: left; background: var(--bg); border: 1px solid var(--rule); border-radius: 6px; padding: 8px 10px; cursor: pointer; font: 600 14px "Newsreader", serif; color: var(--ink); min-width: 0; }
    .clip.playing { border-color: var(--accent); }
    .clip .tbtn { width: 36px; height: 36px; flex: none; }
    .clip .tbtn svg { width: 16px; height: 16px; }
    .clip-text { min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .clip .letter { font: 600 18px/1 "Oswald", sans-serif; color: var(--accent); margin-right: 6px; }
    .clip small { display: block; font: 400 12px "Oswald", sans-serif; color: var(--muted); }
    .more { margin-top: auto; align-self: flex-start; border: 0; background: none; padding: 6px 0; color: var(--accent); cursor: pointer; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
    .brand { font: 600 40px/1 "Oswald", sans-serif; text-transform: uppercase; margin-top: 10px; }
    .brand span { color: var(--accent); }
  `,
})
export class StopCellComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly n = input.required<Node>();
  readonly heard = input<Trace | null>(null);

  readonly p = computed(() => { const id = this.n().r?.pairing; return (id && this.data.lib()?.pairings.find((x) => x.id === id)) || null; });
  readonly sides = computed(() => { const p = this.p(); return p?.a && p.b && this.n().r?.album ? [p.a, p.b] : null; });
  // Layer 0 of the stop: the pairing's clips, with the pairing view's keys, on the one player.
  readonly active = computed(() => { const k = this.player.clip()?.key, p = this.p(); return p && k === `pair:${p.id}:0` ? 0 : p && k === `pair:${p.id}:1` ? 1 : -1; });
  role(r: TimelineRecord): string { return ROLE[r.role] || r.role; }
  on(i: number): boolean { return this.active() === i && !this.player.paused(); }
  toggle(i: number): void {
    const p = this.p()!, s = [p.a!, p.b!][i];
    if (this.active() === i) this.player.toggle();
    else void this.player.play({ album: s.album, track: s.track, clip: { key: `pair:${p.id}:${i}`, start: s.start, end: s.end, label: `${'AB'[i]} · ${s.label}` } });
  }
}

/** The record cell: cover, title, personnel, the featured track as a strip when focused, and the track list, one
 * line per track. A track line zooms to the track. */
@Component({
  selector: 'app-cell-record',
  imports: [HeardComponent, IconComponent, ListeningStripComponent, CoverDirective],
  template: `@if (n().r; as r) {
    <div class="head">
      <img class="cover" [appCover]="r.id" [size]="128" alt="" loading="lazy">
      <div class="head-text">
        <div class="by caps">{{ r.artist }} · {{ r.year }} · {{ role(r) }}</div>
        <div class="title">{{ r.title }}<app-heard [on]="heard()?.records?.[r.id]"/></div>
        @if (album()?.personnel; as who) {<div class="line muted">{{ who.join(' · ') }}</div>}
        @else {<div class="line muted" [class.why]="!r.album">{{ r.album ? '' : r.why }}</div>}
      </div>
    </div>
    @if (featured(); as f) {
      <div class="feat">
        <div class="feat-head"><button type="button" class="tbtn play sm" [attr.aria-label]="playing() ? 'Pause' : 'Play'" (click)="toggle()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
          <span class="line"><b>Featured</b> · {{ f.t.title }}</span></div>
        <app-strip class="nozoom" [an]="f.an" [sections]="f.t.sections" [notes]="f.t.notes" [withTempo]="false" [now]="now()" (seek)="seek($event)"/>
      </div>
    }
    @if (tracks(); as ts) {
      <ol class="tracks">
        @for (t of ts; track t.id; let i = $index) {
          <li [attr.data-go]="'track:' + at(t.id)"><span class="num n">{{ i + 1 }}</span><span class="t">{{ t.title }}<app-heard [on]="heard()?.tracks?.[r.album + '/' + t.id]"/></span></li>
        }
      </ol>
      <a class="more" [href]="'#/album/' + r.album">The album page →</a>
    } @else {<div class="line muted" style="margin-top:auto">Not annotated yet</div>}
  }`,
  styles: `
    :host { display: flex; flex-direction: column; height: 100%; padding: 18px; gap: 12px; }
    .head { display: flex; gap: 16px; align-items: center; }
    .cover { width: 128px; height: 128px; border-radius: 4px; object-fit: cover; background: var(--rule); flex: none; box-shadow: var(--shadow); }
    .head-text { min-width: 0; }
    .by { font-size: 12px; color: var(--muted); }
    .title { font: 600 30px/1 "Oswald", sans-serif; text-transform: uppercase; margin: 4px 0 6px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
    .line { font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .line b { font-weight: 600; color: var(--accent); }
    .feat { border-top: 1px solid var(--rule); padding-top: 8px; }
    .feat-head { display: flex; align-items: center; gap: 10px; }
    .feat .tbtn { width: 36px; height: 36px; flex: none; }
    .feat .tbtn svg { width: 16px; height: 16px; }
    .tracks { list-style: none; margin: 0; padding: 0; overflow: hidden; flex: 1; min-height: 0; }
    .tracks li { display: flex; gap: 10px; align-items: baseline; padding: 7px 0; border-bottom: 1px solid var(--rule); cursor: pointer; font: 600 16px "Newsreader", serif; }
    .tracks .n { color: var(--faint); font-weight: 500; width: 22px; flex: none; }
    .tracks .t { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .more { align-self: flex-start; text-decoration: none; padding: 6px 0; color: var(--accent); font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
  `,
})
export class RecordCellComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly n = input.required<Node>();
  readonly heard = input<Trace | null>(null);
  readonly focused = input(false);

  readonly tracks = computed(() => { const a = this.n().r?.album; return (a && this.data.lib()?.albums.find((x) => x.id === a)?.tracks) || null; });
  at(track: string): string { return atOf(this.n().id, track); }
  role(r: TimelineRecord): string { return ROLE[r.role] || r.role; }

  // The album and the featured track's analysis load on focus only.
  private readonly load = resource({
    params: () => { const r = this.n().r; return this.focused() && r?.album ? { album: r.album, featured: r.featured } : undefined; },
    loader: async ({ params: p }) => {
      const a = await this.data.album(p.album);
      const t = a.tracks.find((x) => x.id === p.featured) || a.tracks[0];
      return { a, t, an: t ? await this.data.analysis(p.album, t.id).catch(() => null) : null };
    },
  });
  readonly album = computed(() => (this.load.hasValue() ? this.load.value().a : null));
  readonly featured = computed(() => { const v = this.load.hasValue() ? this.load.value() : null; return v?.t && v.an ? { t: v.t, an: v.an } : null; });

  private readonly key = computed(() => { const f = this.featured(), a = this.n().r?.album; return f && a ? key(a, f.t.id) : null; });
  readonly following = computed(() => !!this.key() && this.player.loaded() === this.key());
  readonly playing = computed(() => this.following() && !this.player.paused());
  readonly now = computed(() => { const f = this.featured(), a = this.n().r?.album; return this.following() ? this.player.time() : f && a ? this.player.savedPos(a, f.t.id) : 0; });

  toggle(): void {
    const f = this.featured(), a = this.n().r?.album;
    if (!f || !a) return;
    if (this.following()) this.player.toggle();
    else void this.player.play({ album: a, track: f.t.id, at: this.now() });
  }
  seek({ t, commit }: Seek): void {
    const f = this.featured(), a = this.n().r?.album;
    if (!f || !a || !commit) return;
    this.following() ? this.player.seek(t) : void this.player.play({ album: a, track: f.t.id, at: t });
  }
}

/** The track cell: the listening strip, the note roll and the form panel of one track, the transport, and the
 * current note as one line. The track page keeps the notes and Edit mode. */
@Component({
  selector: 'app-cell-track',
  imports: [HeardComponent, IconComponent, FmtPipe, ListeningStripComponent, NoteRollComponent, FormPanelComponent],
  template: `@if (page(); as v) {
    <div class="head">
      <div class="by caps">{{ v.a.artist }} · {{ v.a.title }} · {{ v.a.year }}</div>
      <div class="title-row"><div class="title">{{ v.t.title }}<app-heard [on]="heard()?.tracks?.[key()]"/></div>
        <span class="section caps">@if (section(); as s) {{{ s.label }}}</span></div>
    </div>
    <app-strip class="nozoom" [an]="v.an" [ev]="v.ev" [notes]="v.t.notes" [sections]="v.t.sections" [lines]="lines()" [now]="now()"
      [activeNote]="note()?.id" [noteSpan]="noteSpan()" [blind]="blind()" (seek)="seek($event)"/>
    @if (!blind()) {<div class="legend caps">@if (v.ev?.lanes) {@for (l of LANES; track l[0]) {<i [style.background]="'var(' + l[1] + ')'"></i>{{ l[2] }} }} @else {No instrument lanes yet}</div>}
    <div class="transport">
      <span class="time num">{{ now() | fmt }}</span>
      <div class="tbtns">
        <button type="button" class="tbtn" aria-label="Previous note" (click)="prevNote()"><app-icon name="prev"/></button>
        <button type="button" class="tbtn play" [attr.aria-label]="playing() ? 'Pause' : 'Play'" (click)="playing() ? player.pause() : play()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
        <button type="button" class="tbtn" aria-label="Next note" (click)="nextNote()"><app-icon name="next"/></button>
      </div>
      <span class="time r num">{{ v.an.duration | fmt }}</span>
    </div>
    @if (!blind() && note(); as nt) {<div class="note-line"><span class="when caps">{{ now() + 0.05 >= nt.t ? 'Now' : 'Coming up' }} · {{ nt.t | fmt }}</span> {{ nt.title }}</div>}
    @if (!blind()) {
      @if (v.ev?.notes; as lane) {
        <app-roll class="nozoom" [lane]="lane" [motifs]="motifs()" [bars]="bars()" [lines]="lines()" [now]="now()" [activeNote]="note()?.id" (seek)="seek($event)"/>
        <div class="legend caps">{{ motifText() }}</div>
      }
      @if (v.t.form.length) {<app-form-panel class="nozoom" [spans]="v.t.form" [grids]="grids()" [now]="now()"/>}
    }
    <a class="more" [href]="'#/album/' + v.a.id + '/' + v.t.id">The track page →</a>
  } @else if (load.error()) {
    <div class="loading">Something went wrong</div>
  } @else {
    <div class="loading caps">Loading…</div>
  }`,
  styles: `
    :host { display: flex; flex-direction: column; height: 100%; padding: 20px 22px; gap: 6px; }
    .by { font-size: 12px; color: var(--muted); }
    .title-row { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
    .title { font: 600 32px/1.05 "Oswald", sans-serif; text-transform: uppercase; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .section { font-size: 11px; color: var(--muted); white-space: nowrap; }
    .legend { display: flex; justify-content: space-between; font-size: 10.5px; color: var(--muted); }
    .legend i { display: inline-block; width: 10px; height: 6px; margin: 0 3px 0 8px; }
    .transport { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; margin-top: 4px; }
    .transport .time { font-size: 14px; color: var(--muted); }
    .transport .time.r { text-align: right; }
    .note-line { font-size: 17px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 6px; }
    .note-line .when { font-size: 11px; color: var(--accent); margin-right: 6px; }
    .more { align-self: flex-start; text-decoration: none; padding: 6px 0; color: var(--accent); font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
    .loading { padding: 40px 0; }
  `,
})
export class TrackCellComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  private readonly prefs = inject(PrefsService);
  readonly LANES = LANES;
  readonly n = input.required<Node>();
  readonly track = input.required<string>();
  readonly heard = input<Trace | null>(null);

  readonly key = computed(() => key(this.n().r?.album || '', this.track()));
  readonly load = resource({
    params: () => ({ album: this.n().r?.album || '', track: this.track() }),
    loader: async ({ params: p }) => {
      const a = await this.data.album(p.album);
      const t = a.tracks.find((x) => x.id === p.track);
      if (!t) throw new Error('no such track');
      const [an, ev] = await Promise.all([this.data.analysis(p.album, p.track), this.data.evidence(p.album, p.track)]);
      return { a, t, an, ev };
    },
  });
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : undefined));

  readonly local = signal(0);
  readonly scrubbing = signal(false);
  readonly blind = this.prefs.blind;
  readonly following = computed(() => this.player.loaded() === this.key());
  readonly now = computed(() => (this.following() && !this.scrubbing() ? this.player.time() : this.local()));
  readonly playing = computed(() => this.following() && !this.player.paused());

  private readonly steps = computed(() => { const ns = this.page()?.t.notes ?? [], auth = ns.filter((x) => x.kind !== 'literature'); return auth.length ? auth : ns; });
  readonly note = computed(() => {
    const now = this.now(), steps = this.steps();
    let n: Note | null = null;
    for (const x of steps) if (x.t <= now + 0.05) n = x;
    return n || steps[0] || null;
  });
  readonly noteSpan = computed<[number, number] | null>(() => {
    const n = this.note(), steps = this.steps(), v = this.page();
    if (!n || !v) return null;
    const next = steps[steps.indexOf(n) + 1];
    return [n.t, next ? next.t : v.an.duration];
  });
  readonly section = computed(() => { const v = this.page(); return v ? sectionAt(v.t.sections, this.now()) : null; });
  readonly grids = computed(() => { const v = this.page(); return v ? spanBars(v.t.form, v.an.beats, v.an.downbeats ?? [], v.an.meter ?? null) : []; });
  readonly lines = computed(() => chorusLines(this.grids()));
  readonly bars = computed(() => this.grids().flatMap((g) => g.starts));
  readonly motifs = computed(() => motifsOf(this.page()?.t.notes ?? []));
  readonly motifText = computed(() => motifLine(motifAt(this.motifs(), this.now(), this.note()?.id)));

  constructor() {
    // When the data arrives, start where the track was left.
    effect(() => { const v = this.page(); if (v) untracked(() => this.local.set(this.player.savedPos(v.a.id, v.t.id))); });
  }

  seek({ t, commit }: Seek): void {
    const v = this.page();
    if (!v) return;
    const now = Math.max(0, Math.min(v.an.duration - 0.1, t));
    this.local.set(now);
    if ((commit || !this.scrubbing()) && this.following()) this.player.seek(now);
    this.scrubbing.set(!commit);
  }

  play(at?: number): void {
    const v = this.page();
    if (!v) return;
    if (at != null) this.local.set(at);
    if (this.following() && at == null && !this.player.clip()) void this.player.play();
    else void this.player.play({ album: v.a.id, track: v.t.id, at: at ?? this.now() });
  }

  prevNote(): void { const now = this.now(), prev = [...(this.page()?.t.notes ?? [])].reverse().find((n) => n.t < now - 2); this.play(prev ? prev.t : 0); }
  nextNote(): void { const now = this.now(), nx = (this.page()?.t.notes ?? []).find((n) => n.t > now + 0.5); if (nx) this.play(nx.t); }

  fmt = fmt;
}
