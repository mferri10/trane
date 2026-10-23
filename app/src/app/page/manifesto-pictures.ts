// The manifesto's four pictures, one over each section of the page head. Three play, restored from the landing
// (trane-a48, removed in trane-a58): one pairing, one strip with a note lit, one thread as a row of covers. Each is
// the real thing in miniature, on the one player, with the same clip keys the blocks and the panes use. The fourth
// is the stops in miniature: the twelve covers in order under their era labels; a tap scrolls to the stop.

import { Component, computed, effect, inject, input, resource, signal, untracked } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService, type PlayReq } from '../core/player.service';
import { fmt, key } from '../core/util';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe } from '../shared/md';
import { ListeningStripComponent, type Seek } from '../shared/strip';
import type { ClipSrc, Era, LibraryAlbum, TimelineRecord } from '../core/types';
import { noteWindow, pageItems } from './pure';

/** A pairing: two covers, the question, a play button each. The clips are the stop cell's (`pair:<id>:<i>`). */
@Component({
  selector: 'app-landing-pair',
  imports: [IconComponent, FmtPipe, InlinePipe, CoverDirective],
  template: `@if (p(); as p) {
    <div class="sides">
      @for (s of sides(); track $index; let i = $index) {
        <button type="button" class="side" [class.playing]="on(i)" (click)="toggle(i)" [attr.aria-label]="'Play ' + 'AB'[i] + ': ' + s.label">
          @if (s.record) {<img class="cover" [appCover]="s.record" [size]="72" alt="" loading="lazy">} @else {<span class="cover"></span>}
          <span class="letter">{{ 'AB'[i] }}</span>
          <span class="tbtn play sm"><app-icon [name]="on(i) ? 'pause' : 'play'"/></span>
          <span class="text"><b>{{ s.label }}</b><small>{{ s.album?.title }} ({{ s.album?.year }}) · {{ s.clip.start | fmt }}–{{ s.clip.end | fmt }}</small></span>
        </button>
      }
    </div>
    <p class="q" [innerHTML]="p.question | inline"></p>
  }`,
  styles: `
    :host { display: block; }
    .sides { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
    .side { position: relative; display: grid; grid-template-columns: auto 1fr; grid-template-rows: auto auto; gap: 4px 10px; align-items: center; text-align: left;
      background: var(--bg); border: 1px solid var(--rule); border-radius: 6px; padding: 10px; cursor: pointer; min-width: 0; }
    .side.playing { border-color: var(--accent); }
    .cover { grid-row: 1 / 3; width: 72px; height: 72px; border-radius: 3px; object-fit: cover; background: var(--rule); display: block; }
    .letter { position: absolute; left: 6px; top: 4px; font: 600 22px/1 "Oswald", sans-serif; color: var(--accent-ink); background: var(--accent); border-radius: 3px; padding: 2px 5px; }
    .tbtn { width: 36px; height: 36px; }
    .tbtn svg { width: 16px; height: 16px; }
    .text { display: flex; flex-direction: column; min-width: 0; line-height: 1.2; }
    .text b { font: 600 15px "Newsreader", serif; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .text small { font: 400 11px/1.3 "Oswald", sans-serif; letter-spacing: .06em; color: var(--muted); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
    .q { font-style: italic; font-size: 17px; line-height: 1.3; margin: 10px 0 0; }
    @media (max-width: 679px) { .sides { grid-template-columns: 1fr; } }
  `,
})
export class LandingPairComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly id = input.required<string>();

  readonly p = computed(() => this.data.lib()?.pairings.find((x) => x.id === this.id()) ?? null);
  readonly sides = computed(() => {
    const p = this.p(), lib = this.data.lib();
    if (!p?.a || !p.b) return [];
    return [p.a, p.b].map((clip) => { const album = lib?.albums.find((a) => a.id === clip.album); return { clip, label: clip.label || album?.title || clip.album, album, record: album?.record || null }; });
  });
  readonly active = computed(() => { const k = this.player.clip()?.key; return k === `pair:${this.id()}:0` ? 0 : k === `pair:${this.id()}:1` ? 1 : -1; });
  on(i: number): boolean { return this.active() === i && !this.player.paused(); }

  toggle(i: number): void {
    const s = this.sides()[i]?.clip;
    if (!s) return;
    if (this.active() === i) this.player.toggle();
    else void this.player.play({ album: s.album, track: s.track, clip: { key: `pair:${this.id()}:${i}`, start: s.start, end: s.end, label: `${'AB'[i]} · ${this.sides()[i].label}` } });
  }
}

/** One strip on the window of one note, that note lit; a tap plays the moment as a time link does. */
@Component({
  selector: 'app-landing-strip',
  imports: [IconComponent, FmtPipe, ListeningStripComponent],
  template: `@if (page(); as v) {
    <div class="head"><span class="caps by">{{ v.a.artist }} · {{ v.a.title }} · {{ v.t.title }}</span></div>
    <app-strip [an]="v.an" [sections]="v.t.sections" [notes]="v.t.notes" [range]="win()" [withTempo]="false" [now]="now()" [activeNote]="s().note" (seek)="seek($event)"/>
    <div class="note">
      <button type="button" class="tbtn play sm" [attr.aria-label]="playing() ? 'Pause' : 'Play from ' + fmt(v.n.t)" (click)="toggle()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
      <span class="when caps">{{ v.n.t | fmt }}</span>
      <span class="title">{{ v.n.title }}</span>
    </div>
  } @else if (load.error()) {<div class="loading">Something went wrong</div>} @else {<div class="loading caps">Loading…</div>}`,
  styles: `
    :host { display: block; }
    .by { font-size: 11px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; display: block; }
    app-strip { margin-top: 6px; }
    .note { display: flex; align-items: center; gap: 10px; margin-top: 10px; min-width: 0; }
    .tbtn { flex: none; }
    .when { font-size: 11px; color: var(--accent); flex: none; }
    .title { font: 600 16px "Newsreader", serif; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .loading { padding: 24px 0; }
  `,
})
export class LandingStripComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly s = input.required<{ album: string; track: string; note: string }>();
  readonly fmt = fmt;

  readonly load = resource({
    params: () => this.s(),
    loader: async ({ params: s }) => {
      const a = await this.data.album(s.album);
      const t = a.tracks.find((x) => x.id === s.track);
      const n = t?.notes.find((x) => x.id === s.note);
      if (!t || !n) throw new Error(`no such note ${s.album}/${s.track}/${s.note}`);
      return { a, t, n, an: await this.data.analysis(s.album, s.track) };
    },
  });
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly win = computed<[number, number] | null>(() => { const v = this.page(); return v ? noteWindow(v.t.notes, v.n.id, v.an.duration) : null; });

  private readonly key = computed(() => key(this.s().album, this.s().track));
  readonly following = computed(() => this.player.loaded() === this.key());
  readonly playing = computed(() => this.following() && !this.player.paused());
  /** The playhead: the player's time while it holds this track and sits in the window, else the note's time. */
  readonly now = computed(() => {
    const v = this.page(), w = this.win(), t = this.player.time();
    if (!v) return 0;
    return this.following() && w && t >= w[0] && t <= w[1] ? t : v.n.t;
  });

  toggle(): void {
    const v = this.page();
    if (!v) return;
    if (this.playing()) this.player.pause();
    else void this.player.play({ album: v.a.id, track: v.t.id, at: this.following() && this.now() !== v.n.t ? null : v.n.t });
  }
  seek({ t, commit }: Seek): void {
    const v = this.page();
    if (v && commit) void this.player.play({ album: v.a.id, track: v.t.id, at: t });
  }
}

/** A thread as a row of covers joined by a line, one knot per clip; a tap plays the thread from there (`thread:<id>:<i>`). */
@Component({
  selector: 'app-landing-thread',
  imports: [IconComponent, CoverDirective],
  template: `@if (th(); as th) {
    <div class="row" [class.many]="clips().length > 6"><div class="track">
      @for (m of clips(); track $index; let i = $index) {
        <button type="button" class="clip" [class.on]="on(i)" [class.lit]="active() === i" (click)="toggle(i)" [attr.aria-label]="'Play the thread from ' + (m.c.label || m.album?.title)">
          @if (m.record) {<img class="cover" [appCover]="m.record" [size]="56" alt="" loading="lazy">} @else {<span class="cover"></span>}
          <span class="knot"><app-icon [name]="on(i) ? 'pause' : 'play'"/></span>
          <span class="year num">{{ m.album?.year || '' }}</span>
        </button>
      }
    </div></div>
    <div class="line"><b>{{ th.title }}</b> · {{ current() }}</div>
  }`,
  styles: `
    /* A grid item in .pic: min-width 0 holds it to the card, so a long row scrolls instead of clipping. */
    :host { display: block; min-width: 0; }
    .row { overflow-x: auto; padding: 2px 2px 4px; scrollbar-width: none; }
    /* The track spans the scrolled width, so the line runs under every clip. */
    .track { position: relative; display: flex; gap: 8px; justify-content: space-between; width: max-content; min-width: 100%; }
    .track::before { content: ""; position: absolute; left: 24px; right: 24px; top: 29px; height: 2px; background: var(--accent); opacity: .55; }
    .clip { position: relative; flex: none; display: flex; flex-direction: column; align-items: center; gap: 4px; border: 0; background: none; padding: 0; cursor: pointer; width: 56px; }
    .cover { width: 56px; height: 56px; border-radius: 3px; object-fit: cover; background: var(--rule); display: block; border: 1px solid var(--rule); box-shadow: var(--shadow); }
    .lit .cover, .on .cover { outline: 2px solid var(--accent); outline-offset: 1px; }
    .knot { position: absolute; left: 50%; top: 20px; width: 20px; height: 20px; margin-left: -10px; border-radius: 50%; background: var(--bg); border: 2px solid var(--accent); display: grid; place-items: center; color: var(--accent); }
    .on .knot { background: var(--accent); color: var(--accent-ink); }
    .knot svg { width: 10px; height: 10px; fill: currentColor; }
    .year { font-size: 11px; color: var(--muted); }
    .line { margin-top: 8px; font-size: 14px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .line b { color: var(--ink); font-weight: 600; }
  `,
})
export class LandingThreadComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly id = input.required<string>();

  readonly th = computed(() => (this.data.lib()?.threads || []).find((x) => x.id === this.id()) ?? null);
  readonly clips = computed(() => {
    const th = this.th(), lib = this.data.lib();
    if (!th || !lib) return [];
    return th.clips.map((c) => { const album = lib.albums.find((a) => a.id === c.album) as LibraryAlbum | undefined; return { c, album, record: album?.record || null }; });
  });
  readonly active = computed(() => { const k = this.player.clip()?.key, pre = `thread:${this.id()}:`; return k?.startsWith(pre) ? +k.slice(pre.length) : -1; });
  on(i: number): boolean { return this.active() === i && !this.player.paused(); }
  /** The clip that plays, else the first: its label, one line. */
  readonly current = computed(() => { const cs = this.clips(), i = this.active(); const m = cs[i >= 0 ? i : 0]; return m?.c.label || m?.album?.title || ''; });

  private clipOf(i: number): PlayReq {
    const { c } = this.clips()[i], th = this.th()!;
    return { album: c.album, track: c.track, clip: { key: `thread:${th.id}:${i}`, start: c.start, end: c.end, label: `${th.title} · ${c.label}` } };
  }
  toggle(i: number): void {
    if (this.active() === i) this.player.toggle();
    else void this.player.chain(this.clips().slice(i).map((_, j) => this.clipOf(i + j)));
  }
}

/** The stops in miniature: each era that holds a stop, its label, then its stops' covers in recording order. A cover
 * is a `data-go` button: the page's tap handler scrolls to the block and pushes its URL. */
@Component({
  selector: 'app-stops-mini',
  imports: [CoverDirective],
  template: `<div class="eras">
    @for (g of groups(); track g.era.id) {
      <div class="era">
        <span class="label caps">@if (g.era.title !== '' + g.era.from) {<span class="num">{{ g.era.from }}</span> }{{ g.era.title }}</span>
        <div class="covers">
          @for (r of g.stops; track r.id) {
            <button type="button" class="stop" [attr.data-go]="r.id" [attr.aria-label]="'Go to ' + r.title + ', ' + r.year" [title]="r.artist + ', ' + r.title + ' (' + r.year + ')'">
              <img class="cover" [appCover]="r.id" [size]="44" alt="" loading="lazy">
            </button>
          }
        </div>
      </div>
    }
  </div>`,
  styles: `
    :host { display: block; }
    .eras { display: flex; flex-wrap: wrap; gap: 10px 14px; }
    .era { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
    .label { font-size: 10px; color: var(--muted); white-space: nowrap; }
    .label .num { color: var(--accent); margin-right: .4em; }
    .covers { display: flex; gap: 4px; }
    .stop { border: 0; background: none; padding: 0; cursor: pointer; display: block; }
    .cover { width: 44px; height: 44px; border-radius: 3px; object-fit: cover; background: var(--rule); display: block; border: 1px solid var(--rule); box-shadow: var(--shadow); }
    .stop:hover .cover, .stop:focus-visible .cover { outline: 2px solid var(--accent); outline-offset: 1px; }
  `,
})
export class StopsMiniComponent {
  readonly records = input.required<TimelineRecord[]>();
  readonly eras = input.required<Era[]>();

  readonly groups = computed(() => {
    const out: { era: Era; stops: TimelineRecord[] }[] = [];
    for (const it of pageItems(this.records(), this.eras())) {
      if (it.kind === 'era') { if (!it.empty) out.push({ era: it.era, stops: [] }); }
      else out.at(-1)?.stops.push(it.r);
    }
    return out;
  });
}

export type { ClipSrc };
