// The track view: the listening strip, the form panel, the note roll, the notes, and Edit mode.
// It follows the player while the player holds this track. Otherwise it keeps its own position, and Play
// loads this track there.

import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { resource } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService } from '../core/player.service';
import { PrefsService } from '../core/prefs.service';
import { SheetService } from '../core/sheet.service';
import { motifAt, motifLine, motifsOf } from '../core/roll';
import { LANES, chorusLines, kindVar, sectionAt, spanBars, tempoCurve } from '../core/viz';
import { fmt, trustLine } from '../core/util';
import { ChipsComponent, HeardComponent } from '../shared/chips';
import { FormPanelComponent, type SpanEdit } from '../shared/form-panel';
import { IconComponent } from '../shared/icon';
import { FmtPipe, MdComponent } from '../shared/md';
import { NudgeBarComponent } from '../shared/nudge';
import { NoteRollComponent } from '../shared/roll';
import { ListeningStripComponent, type Seek } from '../shared/strip';
import type { Note, Section } from '../core/types';

const isLit = (x: Note) => x.kind === 'literature';

@Component({
  selector: 'app-track',
  imports: [IconComponent, FmtPipe, MdComponent, ChipsComponent, HeardComponent, ListeningStripComponent, NoteRollComponent, FormPanelComponent, NudgeBarComponent],
  template: `@if (page(); as v) {
    <div class="wrap" [class.blind]="blind()" id="trackwrap">
      <div class="player">
        <div class="topbar"><a class="back" [href]="'#/album/' + v.a.id">← {{ v.a.title }}</a>
          <button type="button" class="pill" id="edit" [attr.aria-pressed]="edit()" (click)="prefs.setEdit(!edit())">Edit</button></div>
        <div class="player-title"><h1>{{ v.t.title }}<app-heard [on]="v.heard.tracks[key()]"/></h1>
          <span class="now-section scaffold" id="nowsec">@if (section(); as sec) {<span class="dot" [style.background]="kindVar(sec.kind)"></span>{{ sec.label }}}</span></div>
        <div class="tools">
          <button type="button" class="pill" id="blind" [attr.aria-pressed]="blind()" (click)="prefs.setBlind(!blind())">Listen blind</button>
          <button type="button" class="pill" id="click" [attr.aria-pressed]="player.clickOn()" (click)="player.setClick(!player.clickOn())">Click on beats</button>
        </div>
        <div class="blind-note" id="blindnote">Listening blind. The grid, the lanes and the notes are hidden. Tap “Listen blind” to bring them back.</div>
        <app-strip id="viz" [an]="v.an" [ev]="v.ev" [notes]="notes()" [sections]="v.t.sections" [lines]="lines()" [now]="now()"
          [activeNote]="note()?.id" [noteSpan]="noteSpan()" [blind]="blind()" (seek)="seek($event)" (zoom)="zoomed.set($event)"/>
        <div class="viz-legend scaffold">
          <span class="lanes-key">@if (v.ev?.lanes) {@for (l of LANES; track l[0]) {<i [style.background]="'var(' + l[1] + ')'"></i>{{ l[2] }} }} @else {No instrument lanes yet}</span>
          <button type="button" (click)="sheet.openConcept('pulse')">Tempo (?)</button>
        </div>
        <div class="viz-legend scaffold" id="zoomnote"><span>{{ zoomNote() }}</span><span class="num" id="bpm">@if (bpm(); as b) {≈ {{ b }} beats a minute}</span></div>
        @if (v.ev?.notes; as lane) {
          <app-roll id="roll" class="scaffold" [lane]="lane" [motifs]="motifs()" [bars]="bars()" [lines]="lines()" [now]="now()" [activeNote]="note()?.id" [blind]="blind()" (seek)="seek($event)"/>
          <div class="viz-legend scaffold roll-legend"><span id="rollsrc">{{ rollSrc() }}</span><button type="button" (click)="sheet.openConcept('motif')">Motif (?)</button></div>
          <div class="roll-motif scaffold" id="rollmotif">{{ motifText() }}</div>
        }
        <div class="transport">
          <span class="time num" id="cur">{{ now() | fmt }}</span>
          <div class="tbtns">
            <button type="button" class="tbtn sm" id="prevt" aria-label="Previous track" [disabled]="!prevT()" (click)="goTrack(-1)"><app-icon name="prevTrack"/></button>
            <button type="button" class="tbtn scaffold-btn" id="prevn" aria-label="Previous note" (click)="prevNote()"><app-icon name="prev"/></button>
            <button type="button" class="tbtn play" id="play" [attr.aria-label]="playing() ? 'Pause' : 'Play'" (click)="playing() ? player.pause() : play()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
            <button type="button" class="tbtn scaffold-btn" id="nextn" aria-label="Next note" (click)="nextNote()"><app-icon name="next"/></button>
            <button type="button" class="tbtn sm" id="nextt" aria-label="Next track" [disabled]="!nextT()" (click)="goTrack(1)"><app-icon name="nextTrack"/></button>
          </div>
          <span class="time r num">{{ v.an.duration | fmt }}</span>
        </div>
      </div>
      @if (v.t.form.length) {
        <app-form-panel id="formpanel" [spans]="v.t.form" [grids]="grids()" [now]="now()" [edit]="edit()" [saved]="savedTick()['form'] || 0" (spanEdit)="onSpanEdit($event)"/>
      }
      <div class="note-now scaffold" id="notenow">
        @if (note(); as n) {
          <div class="when">{{ now() + 0.05 >= n.t ? 'Now' : 'Coming up' }} · {{ n.t | fmt }}@if (isLit(n)) { · What was written}</div>
          <h2>{{ n.title }}</h2>
          <div class="trust" [class.hollow]="!isLit(n) && n.checked !== true">{{ trustLine(n) }}</div>
          <app-md [class.lit]="isLit(n)" [text]="n.text"/>
          @if (n.href) {<a class="lit-src" [href]="n.href" target="_blank" rel="noopener">Source ↗</a>}
          <app-chips [ids]="n.concepts"/>
          @if (lit().length) {
            <div class="lit-under"><div class="when">What was written</div>
              @for (x of lit(); track x.id) {
                <div class="lit-item"><div class="why">{{ x.title }}</div><app-md class="lit" [text]="x.text"/>
                  @if (x.href) {<a class="lit-src" [href]="x.href" target="_blank" rel="noopener">Source ↗</a>}</div>
              }
            </div>
          }
        }
      </div>
      <div class="h2 scaffold">Listening notes</div>
      <ul class="timeline scaffold" id="timeline">
        @for (n of notes(); track n.id) {
          <li [class.active]="n === note() || lit().includes(n)" [class.past]="n.t < (note()?.t ?? 0)">
            <button type="button" class="row" (click)="play(n.t)"><span class="tm">{{ n.t | fmt }}</span><span class="tt">@if (isLit(n)) {<span class="lit-mark">Written</span>}{{ n.title }}@if (n.edited) {<span class="edited-mark">EDITED</span>}</span></button>
            @if (edit() && !isLit(n)) {<app-nudge [value]="n.t" [now]="now()" [saved]="savedTick()[n.id] || 0" (change)="noteEdit(n, $event)"/>}
          </li>
        }
      </ul>
      @if (edit() && v.t.sections.length) {
        <div id="secedit"><div class="h2">Sections</div>
          <ul class="sections-list">
            @for (s of v.t.sections; track s.id) {
              <li><div class="sl"><span class="dot" [style.background]="kindVar(s.kind)"></span>{{ s.label }} <span class="num muted" style="font-weight:400">{{ s.start | fmt }}</span>@if (s.edited) {<span class="edited-mark">EDITED</span>}</div>
                <app-nudge class="flush" [value]="s.start" [now]="now()" [saved]="savedTick()[s.id] || 0" (change)="sectionEdit(s, $event)"/></li>
            }
          </ul>
        </div>
      }
      <div class="topbar" style="margin:28px 0 64px">
        @if (prevT(); as p) {<a class="back" [href]="'#/album/' + v.a.id + '/' + p.id">← {{ p.title }}</a>} @else {<span></span>}
        @if (nextT(); as nx) {<a class="back" [href]="'#/album/' + v.a.id + '/' + nx.id">{{ nx.title }} →</a>}
      </div>
    </div>
  } @else if (load.error(); as err) {
    <div class="wrap loading">Something went wrong: {{ err }}</div>
  } @else {
    <div class="wrap loading caps">Loading…</div>
  }`,
  host: { '(document:keydown)': 'onKey($event)' },
})
export class TrackComponent {
  private readonly data = inject(DataService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  readonly player = inject(PlayerService);
  readonly prefs = inject(PrefsService);
  readonly sheet = inject(SheetService);
  readonly LANES = LANES;
  readonly kindVar = kindVar;
  readonly trustLine = trustLine;
  readonly isLit = isLit;

  readonly album = input.required<string>();
  readonly track = input.required<string>();
  /** The `t` query: a start position in seconds. */
  readonly t = input<string>();

  /** The loaded data, or undefined while loading and on an error. */
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : undefined));

  readonly load = resource({
    params: () => ({ album: this.album(), track: this.track() }),
    loader: async ({ params: p }) => {
      const a = await this.data.album(p.album);
      const t = a.tracks.find((x) => x.id === p.track);
      if (!t) throw new Error('no such track');
      const [an, ev, heard] = await Promise.all([this.data.analysis(p.album, p.track), this.data.evidence(p.album, p.track), this.data.trace()]);
      return { a, t, an, ev, heard };
    },
  });

  /** Bumped after every in-place edit of the notes, sections or spans. */
  readonly edits = signal(0);
  readonly savedTick = signal<Record<string, number>>({});
  readonly local = signal(0);
  readonly scrubbing = signal(false);
  readonly zoomed = signal<[number, number] | null>(null);
  readonly blind = this.prefs.blind;
  readonly edit = this.prefs.edit;

  readonly key = computed(() => `${this.album()}/${this.track()}`);
  readonly following = computed(() => this.player.loaded() === this.key());
  readonly now = computed(() => (this.following() && !this.scrubbing() ? this.player.time() : this.local()));
  readonly playing = computed(() => this.following() && !this.player.paused());

  readonly notes = computed(() => { this.edits(); return [...(this.page()?.t.notes ?? [])]; });
  // The current note is an authored note. Timed literature in its span shows under it, so a
  // quote never hides the note it comments on. A track with only literature falls back to it.
  readonly steps = computed(() => { const ns = this.notes(), auth = ns.filter((x) => !isLit(x)); return auth.length ? auth : ns; });
  readonly note = computed(() => {
    const now = this.now(), steps = this.steps();
    let n: Note | null = null;
    for (const x of steps) if (x.t <= now + 0.05) n = x;
    return n || steps[0] || null;
  });
  readonly lit = computed(() => {
    const n = this.note(), steps = this.steps();
    if (!n || isLit(n)) return [];
    const next = steps[steps.indexOf(n) + 1];
    return this.notes().filter((x) => isLit(x) && x.t >= (n === steps[0] ? 0 : n.t) && (!next || x.t < next.t));
  });
  readonly noteSpan = computed<[number, number] | null>(() => {
    const n = this.note(), steps = this.steps(), v = this.page();
    if (!n || !v) return null;
    const next = steps[steps.indexOf(n) + 1];
    return [n.t, next ? next.t : v.an.duration];
  });
  readonly section = computed<Section | null>(() => { this.edits(); const v = this.page(); return v ? sectionAt(v.t.sections, this.now()) : null; });
  readonly grids = computed(() => { this.edits(); const v = this.page(); return v ? spanBars(v.t.form, v.an.beats, v.an.downbeats ?? [], v.an.meter ?? null) : []; });
  readonly lines = computed(() => chorusLines(this.grids()));
  readonly bars = computed(() => this.grids().flatMap((g) => g.starts));
  readonly motifs = computed(() => motifsOf(this.notes()));
  readonly motifText = computed(() => motifLine(motifAt(this.motifs(), this.now(), this.note()?.id)));
  readonly rollSrc = computed(() => {
    const lane = this.page()?.ev?.notes, now = this.now();
    if (!lane) return '';
    const solo = lane.solos.find((s) => s.start <= now && now < s.end);
    if (solo) return `Notes · hand transcription (WJazzD)${solo.performer ? ` · ${solo.performer}` : ''}`;
    return lane.machine ? 'Notes · machine transcription · approximate' : '';
  });
  readonly bpm = computed(() => { const v = this.page(); return v ? tempoCurve(v.an)?.bpm ?? null : null; });
  readonly zoomNote = computed(() => { const w = this.zoomed(); return w ? `Zoomed ${fmt(w[0])}–${fmt(w[1])} · double-tap: out` : 'Double-tap: zoom to a chorus'; });
  private readonly idx = computed(() => { const v = this.page(); return v ? v.a.tracks.indexOf(v.t) : -1; });
  readonly prevT = computed(() => this.page()?.a.tracks[this.idx() - 1] ?? null);
  readonly nextT = computed(() => this.page()?.a.tracks[this.idx() + 1] ?? null);

  constructor() {
    // When the data arrives: the start position, the title, and a seek when the player already holds this track.
    effect(() => {
      const v = this.page();
      if (!v) return;
      untracked(() => {
        const startAt = this.startAt();
        this.local.set(startAt ?? this.player.savedPos(this.album(), this.track()));
        this.title.setTitle(`${v.t.title} · Trane`);
        if (startAt != null && this.following()) this.player.seek(startAt);
      });
    });
    // A missing track: back to the index.
    effect(() => { if (this.load.error()) void this.router.navigateByUrl('/'); });
    // The player moved on from this track (the track ended, or a track button): the view follows.
    effect(() => {
      const from = this.player.from(), album = this.player.album(), track = this.player.track();
      if (from === this.key() && album === this.album() && track && track !== this.track()) void this.router.navigate(['/album', album, track]);
    });
  }

  private startAt(): number | null {
    const t = parseFloat(this.t() ?? '');
    return Number.isFinite(t) ? t : null;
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
    if (at != null) this.local.set(at);
    if (this.following() && at == null && !this.player.clip()) void this.player.play();
    else void this.player.play({ album: this.album(), track: this.track(), at: at ?? this.now() });
  }

  // Track buttons: when this track is loaded, the player moves on (and keeps playing if it played).
  // Otherwise they open the neighbour track.
  goTrack(d: number): void {
    const x = d > 0 ? this.nextT() : this.prevT();
    if (!x) return;
    if (this.following()) return d > 0 ? this.player.nextTrack() : this.player.prevTrack();
    void this.router.navigate(['/album', this.album(), x.id]);
  }

  prevNote(): void { const now = this.now(), prev = [...this.notes()].reverse().find((n) => n.t < now - 2); this.play(prev ? prev.t : 0); }
  nextNote(): void { const now = this.now(), nx = this.notes().find((n) => n.t > now + 0.5); if (nx) this.play(nx.t); }

  onKey(e: KeyboardEvent): void {
    if (e.code !== 'Space' || e.target !== document.body) return;
    e.preventDefault();
    this.playing() ? this.player.pause() : this.play();
  }

  /* ---------------- Edit mode ---------------- */

  noteEdit(n: Note, v: number): void {
    n.t = v; n.edited = true;
    this.edits.update((x) => x + 1);
    this.save(n.id, { t: v });
  }

  sectionEdit(s: Section, v: number): void {
    s.start = v; s.edited = true;
    this.edits.update((x) => x + 1);
    this.save(s.id, { start: v });
  }

  onSpanEdit({ span, fields }: SpanEdit): void {
    this.edits.update((x) => x + 1);
    if (this.following()) this.player.regrid();
    this.save(span.id, fields, 'form');
  }

  private save(itemId: string, fields: Record<string, number>, tick = itemId): void {
    void this.data.saveEdit(this.album(), this.track(), itemId, fields)
      .then(() => this.savedTick.update((m) => ({ ...m, [tick]: (m[tick] || 0) + 1 })));
  }
}
