// The pictures of the About tab's annotation steps (trane-a84), one over each step's words. Each is the real thing,
// drawn from the evidence of the one track `content/about.md` names: the waveform, the instrument lanes, the bar
// lines and tempo, the machine notes, the dataset notes, the digest the model reads, the excerpt, the note. A tap
// plays the moment, on the one player.

import { Component, computed, inject, input } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { LANES } from '../core/viz';
import { fmt, key, trustLine } from '../core/util';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe, MdComponent } from '../shared/md';
import { NoteRollComponent } from '../shared/roll';
import { ListeningStripComponent, type Seek } from '../shared/strip';
import type { About, Album, Analysis, Evidence, Excerpt, Note, NoteLane, Track } from '../core/types';
import { LandingStripComponent } from './manifesto-pictures';
import { aboutWindows } from './pure';

/** What every picture reads: the track, its analysis and evidence, the note and the excerpt the file names. */
export interface AboutTrack { about: About; a: Album; t: Track; an: Analysis; ev: Evidence | null; n: Note | null; ex: Excerpt | null }

@Component({
  selector: 'app-about-pic',
  imports: [IconComponent, FmtPipe, InlinePipe, MdComponent, ListeningStripComponent, NoteRollComponent, LandingStripComponent],
  template: `@switch (step()) {
    @case ('recording') {
      <app-strip [an]="v().an" [now]="now()" [withTempo]="false" (seek)="seek($event)"/>
      <div class="key"><span class="caps">{{ v().t.title }} · {{ v().an.duration | fmt }}</span></div>
    }
    @case ('stems') {
      <app-strip [an]="v().an" [ev]="v().ev" [now]="now()" [withTempo]="false" (seek)="seek($event)"/>
      <div class="key">@if (v().ev?.lanes) {@for (l of lanes; track l[0]) {<span class="lane"><i [style.background]="'var(' + l[1] + ')'"></i>{{ l[2] }}</span>}}</div>
    }
    @case ('beats') {
      <app-strip [an]="v().an" [range]="w().beats" [lines]="bars()" [now]="nowIn(w().beats)" (seek)="seek($event)"/>
      <div class="key"><span class="caps">{{ w().beats[0] | fmt }}–{{ w().beats[1] | fmt }} · bar lines · tempo</span></div>
    }
    @case ('notes') {
      @if (machine(); as lane) {<app-roll [lane]="lane" [bars]="bars()" [now]="w().notes"/>}
      <div class="key">@if (machine()) {<span class="lane"><i class="pale"></i>Machine notes</span>}{{ ' ' }}<button type="button" class="play" (click)="play(w().notes - 3.5)"><app-icon name="play"/>{{ w().notes - 3.5 | fmt }}</button></div>
    }
    @case ('truth') {
      @if (v().ev?.notes; as lane) {<app-roll [lane]="lane" [bars]="bars()" [now]="w().truth"/>}
      <div class="key"><span class="lane"><i class="pale"></i>Machine</span><span class="lane"><i></i>Weimar Jazz Database, by hand</span>{{ ' ' }}<button type="button" class="play" (click)="play(w().truth - 3.5)"><app-icon name="play"/>{{ w().truth - 3.5 | fmt }}</button></div>
    }
    @case ('reading') {
      <pre class="digest">{{ v().about.digest }}</pre>
      <div class="key"><span class="caps">trane.listen · one row per bar</span>{{ ' ' }}<button type="button" class="play" (click)="play(w().reading)"><app-icon name="play"/>{{ w().reading | fmt }}</button></div>
    }
    @case ('literature') {
      @if (v().ex; as ex) {
        <blockquote class="quote" [innerHTML]="ex.quote | inline"></blockquote>
        <div class="cite">{{ ex.cite }}</div>
        <div class="key"><button type="button" class="link" [attr.data-pane]="'excerpt:' + v().a.id + ':' + ex.id">The excerpt →</button>@if (ex.t != null) {{{ ' ' }}<button type="button" class="play" (click)="play(ex.t)"><app-icon name="play"/>{{ ex.t | fmt }}</button>}</div>
      }
    }
    @case ('note') {
      @if (v().n; as n) {
        <app-landing-strip [s]="{ album: v().a.id, track: v().t.id, note: n.id }"/>
        @if (n.text) {<app-md class="text" [text]="n.text"/>}
        <div class="trust">{{ trust(n) }}</div>
        <div class="key"><a class="link" [href]="'#/album/' + v().a.id + '/' + v().t.id + '?t=' + n.t">On the album page →</a></div>
      }
    }
  }`,
  styles: `
    :host { display: block; min-width: 0; }
    app-roll { margin-top: 0; }
    .key { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; margin-top: 8px; font-size: 12px; color: var(--muted); }
    .caps { font: 500 11px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
    .lane { display: inline-flex; align-items: center; gap: 5px; }
    .lane i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; background: var(--k-sax); }
    .lane i.pale { opacity: .35; }
    .play { display: inline-flex; align-items: center; gap: 4px; border: 0; background: none; padding: 2px 0; cursor: pointer; color: var(--accent); font: 500 12px "Oswald", sans-serif; letter-spacing: .08em; }
    .play app-icon, .play svg { width: 12px; height: 12px; }
    .link { border: 0; background: none; padding: 0; cursor: pointer; color: var(--accent); font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; text-decoration: none; }
    .link:hover { text-decoration: underline; }
    .digest { margin: 0; padding: 10px 12px; overflow-x: auto; background: var(--bg); border: 1px solid var(--rule); border-radius: 6px; font: 400 11px/1.5 ui-monospace, "SFMono-Regular", Menlo, monospace; color: var(--ink); white-space: pre; }
    .quote { margin: 0; font: italic 17px/1.4 "Newsreader", serif; color: var(--ink); }
    .cite { margin-top: 6px; font-size: 13px; color: var(--muted); }
    .text { display: block; margin-top: 10px; font-size: 15px; line-height: 1.45; }
    .trust { margin-top: 6px; font-size: 12px; color: var(--muted); }
  `,
})
export class AboutPicComponent {
  readonly player = inject(PlayerService);
  readonly step = input.required<string>();
  readonly v = input.required<AboutTrack>();
  readonly lanes = LANES;
  readonly fmt = fmt;

  /** The moments each picture shows, from the track's first dataset solo and the digest. */
  readonly w = computed(() => aboutWindows(this.v().ev?.notes?.solos || [], this.v().an.duration, this.v().about.digest));
  /** The bar starts: the tracked downbeats. */
  readonly bars = computed(() => this.v().an.downbeats || []);
  /** The machine notes alone, without the dataset's solos. */
  readonly machine = computed<NoteLane | null>(() => {
    const lane = this.v().ev?.notes;
    if (!lane) return null;
    const items = lane.items.filter((x) => !x[3]);
    return items.length ? { items, solos: [], machine: lane.machine } : null;
  });

  private readonly key = computed(() => key(this.v().a.id, this.v().t.id));
  private readonly following = computed(() => this.player.loaded() === this.key());
  /** The playhead: the player's time while it holds this track, else the start. */
  readonly now = computed(() => (this.following() ? this.player.time() : 0));
  /** The playhead inside a window: the player's time when it sits there, else the window's start. */
  nowIn([a, b]: [number, number]): number { const t = this.player.time(); return this.following() && t >= a && t <= b ? t : a; }

  trust(n: Note): string { return trustLine(n); }
  play(at: number): void { void this.player.play({ album: this.v().a.id, track: this.v().t.id, at: Math.max(0, at) }); }
  seek({ t, commit }: Seek): void { if (commit) this.play(t); }
}
