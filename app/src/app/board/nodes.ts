// The node templates of the board, one per kind. A node is laid out at scale 1 (UNIT px per unit) and follows the
// zoom geometrically; a child (track, source) is laid out at scale 2 and halved, since it is read zoomed in. A node
// shows more when it is large on screen (`px`, its width in screen px): the record its personnel and featured track,
// the track its listening strip. Taps are declared as `data-go`, `data-pane`, `data-act` and `data-thread`; the
// board handles them.

import { Component, computed, inject, input, resource } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService } from '../core/player.service';
import { key } from '../core/util';
import { HeardComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe } from '../shared/md';
import { ListeningStripComponent, type Seek } from '../shared/strip';
import type { TimelineRecord, Trace } from '../core/types';
import type { Node } from './layout';

export const ROLE: Record<string, string> = { classic: 'Classic', avant: 'Avant cousin', also: 'Another answer' };
/** A record node this wide on screen shows its personnel and featured track; a track node, its strip. */
export const RECORD_BIG = 240, TRACK_BIG = 480;

/** The record: cover, year and role, title, artist, the heard mark. A further answer is a small node: the cover on
 * top, the year, one title line. Large on screen, the personnel line and the featured track's play button. */
@Component({
  selector: 'app-node-record',
  imports: [HeardComponent, CoverDirective, IconComponent],
  template: `@if (n().r; as r) {
    <img class="cover" [appCover]="r.id" [size]="n().small ? 100 : 96" [alt]="r.title" loading="lazy">
    <div class="text">
      <div class="by caps">{{ r.year }}@if (!n().small) { · {{ role(r) }}}<app-heard [on]="heard()?.records?.[r.id]"/></div>
      <div class="title">{{ r.title }}</div>
      @if (!n().small && !narrow()) {<div class="artist">{{ r.artist }}</div>}
      @if (big() && album()?.personnel; as who) {<div class="who">{{ who.join(' · ') }}</div>}
      @if (big() && featured(); as f) {
        <div class="feat"><button type="button" class="tbtn play sm" [attr.aria-label]="playing() ? 'Pause' : 'Play'" (click)="toggle($event)"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
          <span class="line"><b>Featured</b> · {{ f.title }}</span></div>
      }
    </div>
  }`,
  styles: `
    :host { display: flex; gap: 10px; height: 100%; padding: 8px; }
    :host(.small) { flex-direction: column; gap: 4px; padding: 7px; }
    .cover { height: 100%; aspect-ratio: 1; object-fit: cover; border-radius: 3px; background: var(--rule); flex: none; }
    :host(.small) .cover { height: auto; width: 100%; max-height: 64px; }
    .text { min-width: 0; display: flex; flex-direction: column; gap: 1px; flex: 1; }
    .by { font-size: 10.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .title { font: 600 16px/1.05 "Oswald", sans-serif; text-transform: uppercase; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
    :host(.narrow) .title { font-size: 14px; -webkit-line-clamp: 3; }
    :host(.small) .title { font-size: 12px; -webkit-line-clamp: 1; }
    .artist { font-size: 13px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .who { font-size: 11px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: auto; }
    .feat { display: flex; align-items: center; gap: 6px; }
    .feat .tbtn { width: 20px; height: 20px; flex: none; }
    .feat .tbtn svg { width: 10px; height: 10px; }
    .line { font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .line b { font-weight: 600; color: var(--accent); }
  `,
  host: { '[class.small]': 'n().small', '[class.narrow]': 'narrow()' },
})
export class RecordNodeComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly n = input.required<Node>();
  readonly heard = input<Trace | null>(null);
  readonly focused = input(false);
  readonly px = input(0);

  readonly narrow = computed(() => !this.n().small && this.n().w < 2);
  readonly big = computed(() => this.px() >= RECORD_BIG && !this.n().small);
  role(r: TimelineRecord): string { return ROLE[r.role] || r.role; }

  // The album loads when the node is large enough to show its personnel.
  private readonly load = resource({
    params: () => { const r = this.n().r; return this.big() && r?.album ? { album: r.album, featured: r.featured } : undefined; },
    loader: async ({ params: p }) => { const a = await this.data.album(p.album); return { a, t: a.tracks.find((x) => x.id === p.featured) || a.tracks[0] || null }; },
  });
  readonly album = computed(() => (this.load.hasValue() ? this.load.value().a : null));
  readonly featured = computed(() => (this.load.hasValue() ? this.load.value().t : null));
  private readonly key = computed(() => { const f = this.featured(), a = this.n().r?.album; return f && a ? key(a, f.id) : null; });
  readonly playing = computed(() => !!this.key() && this.player.loaded() === this.key() && !this.player.paused());

  toggle(e: Event): void {
    e.stopPropagation();
    const f = this.featured(), a = this.n().r?.album;
    if (!f || !a) return;
    if (this.player.loaded() === this.key()) this.player.toggle();
    else void this.player.play({ album: a, track: f.id, at: this.player.savedPos(a, f.id) });
  }
}

/** The pairing on the spine: the stop's question and the two clips, A and B, on the one player with the pairing
 * view's keys. The other questions these two records ask are chips that open their pair pane. */
@Component({
  selector: 'app-node-pairing',
  imports: [IconComponent, FmtPipe, InlinePipe],
  template: `@if (n().pairing; as p) {
    <p class="q" [innerHTML]="(n().r?.question || p.question || p.title) | inline"></p>
    @if (sides(); as sides) {
      <div class="clips">
        @for (s of sides; track $index; let i = $index) {
          <button type="button" class="clip" [class.playing]="on(i)" (click)="toggle(i, $event)">
            <span class="tbtn play"><app-icon [name]="on(i) ? 'pause' : 'play'"/></span>
            <span class="clip-text"><span class="letter">{{ 'AB'[i] }}</span>{{ s.label }}<small class="num">{{ s.start | fmt }}–{{ s.end | fmt }}</small></span>
          </button>
        }
      </div>
    } @else {<div class="line muted caps">Not annotated yet</div>}
    @if (n().more?.length) {<div class="more caps">@for (m of n().more; track m.id) {<button type="button" [attr.data-pane]="'pair:' + m.id">+ {{ m.title }}</button>}</div>}
  } @else if (n().r; as r) {
    <p class="q" [innerHTML]="(r.question || r.why) | inline"></p>
    <div class="line muted caps">Not annotated yet</div>
  }`,
  styles: `
    :host { display: flex; flex-direction: column; height: 100%; padding: 8px 10px; gap: 5px; }
    .q { font: italic 400 13.5px/1.28 "Newsreader", serif; margin: 0; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
    .clips { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: auto; }
    .clip { display: flex; align-items: center; gap: 6px; text-align: left; background: var(--bg); border: 1px solid var(--rule); border-radius: 5px; padding: 4px 6px; cursor: pointer; font: 600 11px/1.15 "Newsreader", serif; color: var(--ink); min-width: 0; }
    .clip.playing { border-color: var(--accent); }
    .clip .tbtn { width: 22px; height: 22px; flex: none; }
    .clip .tbtn svg { width: 10px; height: 10px; }
    .clip-text { min-width: 0; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
    .clip .letter { font: 600 12px/1 "Oswald", sans-serif; color: var(--accent); margin-right: 4px; }
    .clip small { display: block; font: 400 9.5px "Oswald", sans-serif; color: var(--muted); }
    .line { font-size: 10px; margin-top: auto; }
    .more { display: flex; flex-wrap: wrap; gap: 4px 8px; font-size: 9.5px; }
    .more button { border: 0; background: none; padding: 0; cursor: pointer; color: var(--accent); font: inherit; letter-spacing: .08em; white-space: nowrap; }
  `,
})
export class PairingNodeComponent {
  readonly player = inject(PlayerService);
  readonly n = input.required<Node>();

  readonly sides = computed(() => { const p = this.n().pairing; return p?.a && p.b && this.n().r?.album ? [p.a, p.b] : null; });
  readonly active = computed(() => { const k = this.player.clip()?.key, p = this.n().pairing; return p && k === `pair:${p.id}:0` ? 0 : p && k === `pair:${p.id}:1` ? 1 : -1; });
  on(i: number): boolean { return this.active() === i && !this.player.paused(); }
  toggle(i: number, e: Event): void {
    e.stopPropagation();
    const p = this.n().pairing!, s = [p.a!, p.b!][i];
    if (this.active() === i) this.player.toggle();
    else void this.player.play({ album: s.album, track: s.track, clip: { key: `pair:${p.id}:${i}`, start: s.start, end: s.end, label: `${'AB'[i]} · ${s.label}` } });
  }
}

/** A thread on the shelf: title, clip count, concept. On, it is lit and its curve is drawn. */
@Component({
  selector: 'app-node-thread',
  template: `@if (n().thread; as t) {
    <div class="knot"></div>
    <div class="text">
      <div class="title">{{ t.title }}</div>
      <div class="sub caps">{{ t.clips.length }} clips@if (concept(); as c) { · {{ c }}}</div>
      <div class="hint caps">{{ on() ? 'Drawn · tap to fold' : 'Tap to draw' }}</div>
    </div>
  }`,
  styles: `
    :host { display: flex; gap: 10px; align-items: center; height: 100%; padding: 10px 12px; }
    .knot { width: 14px; height: 14px; border-radius: 50%; border: 2.5px solid var(--accent); background: var(--surface); flex: none; }
    :host(.on) .knot { background: var(--accent); }
    .text { min-width: 0; }
    .title { font: 600 15px/1.1 "Oswald", sans-serif; text-transform: uppercase; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .sub { font-size: 10px; color: var(--muted); margin-top: 3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .hint { font-size: 9px; color: var(--accent); margin-top: 4px; }
  `,
  host: { '[class.on]': 'on()' },
})
export class ThreadNodeComponent {
  private readonly data = inject(DataService);
  readonly n = input.required<Node>();
  readonly on = input(false);
  readonly concept = computed(() => this.data.concept(this.n().thread?.concept)?.name || null);
}

/** The title strip: the brand, the app's question, one line. A tap opens the intro. */
@Component({
  selector: 'app-node-intro',
  template: `
    <div class="brand">Tra<span>ne</span></div>
    <div class="text">
      <div class="q">Why does this sound like this?</div>
      <div class="line">Twelve classic records, each with an avant-garde cousin, and the question the pair asks. <b>Start here →</b></div>
    </div>
    <div class="right caps">{{ span() }} · read like a page</div>`,
  styles: `
    :host { display: flex; align-items: center; gap: 22px; height: 100%; padding: 0 22px; background: var(--ink); color: var(--bg); border-radius: 8px; }
    .brand { font: 600 32px/1 "Oswald", sans-serif; text-transform: uppercase; flex: none; }
    .brand span { color: var(--accent); }
    .text { min-width: 0; flex: 1; }
    .q { font: italic 400 17px/1.2 "Newsreader", serif; }
    .line { font-size: 11.5px; opacity: .8; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 3px; }
    .line b { font-weight: 600; opacity: 1; color: var(--accent); }
    .right { font-size: 11px; opacity: .7; white-space: nowrap; flex: none; }
    @media (max-width: 679px) { .right { display: none; } }
  `,
})
export class IntroNodeComponent {
  readonly span = input('');
}

/** A track as a child of its record: number, title, play, the heard mark; large on screen, its listening strip.
 * Laid out at scale 2 and halved. The note roll, the form panel and the notes stay on the track page. */
@Component({
  selector: 'app-node-track',
  imports: [HeardComponent, IconComponent, ListeningStripComponent],
  template: `@if (n().item; as c) {
    <div class="in" [class.big]="big()">
      <div class="head">
        <span class="num n">{{ c.sub }}</span>
        <span class="t">{{ c.label }}<app-heard [on]="heard()?.tracks?.[k()]"/></span>
        <button type="button" class="tbtn play sm" [attr.aria-label]="playing() ? 'Pause' : 'Play'" (click)="toggle($event)"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
        <a class="more caps" [href]="'#/album/' + n().r?.album + '/' + c.track" (click)="$event.stopPropagation()">Page →</a>
      </div>
      @if (big() && strip(); as s) {<app-strip class="nozoom" [an]="s.an" [sections]="s.t.sections" [notes]="s.t.notes" [withTempo]="false" [now]="now()" (seek)="seek($event)"/>}
    </div>
  }`,
  styles: `
    :host { display: block; height: 100%; overflow: hidden; }
    .in { width: 200%; height: 200%; transform: scale(.5); transform-origin: 0 0; display: flex; flex-direction: column; justify-content: center; gap: 6px; padding: 10px 14px; }
    .in.big { justify-content: flex-start; }
    .head { display: flex; align-items: center; gap: 10px; min-height: 34px; }
    .n { color: var(--faint); font-weight: 500; width: 26px; flex: none; font-size: 18px; }
    .t { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font: 600 21px "Newsreader", serif; }
    .tbtn { width: 30px; height: 30px; flex: none; }
    .tbtn svg { width: 13px; height: 13px; }
    .more { font-size: 11px; color: var(--accent); text-decoration: none; flex: none; }
    app-strip { flex: 1; min-height: 0; }
  `,
})
export class TrackNodeComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly n = input.required<Node>();
  readonly heard = input<Trace | null>(null);
  readonly px = input(0);

  readonly big = computed(() => this.px() >= TRACK_BIG);
  readonly k = computed(() => key(this.n().r?.album || '', this.n().item?.track || ''));

  // The album and the analysis load when the strip shows.
  private readonly load = resource({
    params: () => { const r = this.n().r, t = this.n().item?.track; return this.big() && r?.album && t ? { album: r.album, track: t } : undefined; },
    loader: async ({ params: p }) => {
      const [a, an] = await Promise.all([this.data.album(p.album), this.data.analysis(p.album, p.track).catch(() => null)]);
      const t = a.tracks.find((x) => x.id === p.track);
      return t && an ? { t, an } : null;
    },
  });
  readonly strip = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly following = computed(() => this.player.loaded() === this.k());
  readonly playing = computed(() => this.following() && !this.player.paused());
  readonly now = computed(() => { const r = this.n().r, t = this.n().item?.track; return this.following() ? this.player.time() : r?.album && t ? this.player.savedPos(r.album, t) : 0; });

  toggle(e: Event): void {
    e.stopPropagation();
    const r = this.n().r, t = this.n().item?.track;
    if (!r?.album || !t) return;
    if (this.following()) this.player.toggle();
    else void this.player.play({ album: r.album, track: t, at: this.now() });
  }
  seek({ t, commit }: Seek): void {
    const r = this.n().r, tr = this.n().item?.track;
    if (!r?.album || !tr || !commit) return;
    this.following() ? this.player.seek(t) : void this.player.play({ album: r.album, track: tr, at: t });
  }
}

/** A cited source as a child of its record: the short citation and its excerpt count. A tap opens its first excerpt. */
@Component({
  selector: 'app-node-source',
  template: `@if (n().item; as c) {
    <div class="in">
      <div class="cite">{{ c.label }}</div>
      <div class="sub caps">{{ c.sub }}</div>
    </div>
  }`,
  styles: `
    :host { display: block; height: 100%; overflow: hidden; }
    .in { width: 200%; height: 200%; transform: scale(.5); transform-origin: 0 0; display: flex; flex-direction: column; justify-content: center; gap: 4px; padding: 10px 16px; }
    .cite { font: 600 17px/1.15 "Newsreader", serif; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .sub { font-size: 11px; color: var(--muted); }
  `,
})
export class SourceNodeComponent {
  readonly n = input.required<Node>();
}
