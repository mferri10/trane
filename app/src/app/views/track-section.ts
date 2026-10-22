// One track on the album page (docs/ux-map.md, "The album page"): the listening strip, the form panel, the note roll,
// the notes, and Edit mode. It was the track page until trane-a64 (op3: "there are no more individual track pages");
// the album page now holds one section per track. The notes come with the album; the waveform, the beats and the
// transcription load from the API when the section nears the screen, or when its track plays. The section follows
// the player while the player holds its track. Otherwise it keeps its own position, and Play loads the track there.
// Listen blind, Edit and the click are the album head's switches, page-wide.

import { Component, ElementRef, DestroyRef, afterNextRender, computed, effect, inject, input, output, resource, signal, untracked } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService } from '../core/player.service';
import { PrefsService } from '../core/prefs.service';
import { SheetService } from '../core/sheet.service';
import { motifAt, motifLine, motifsOf } from '../core/roll';
import { LANES, chorusLines, kindVar, sectionAt, spanBars, tempoCurve } from '../core/viz';
import { fmt, key, trustLine } from '../core/util';
import { ChipsComponent, HeardComponent } from '../shared/chips';
import { FormPanelComponent, type SpanEdit } from '../shared/form-panel';
import { IconComponent } from '../shared/icon';
import { FmtPipe, MdComponent } from '../shared/md';
import { NudgeBarComponent } from '../shared/nudge';
import { NoteRollComponent } from '../shared/roll';
import { ListeningStripComponent, type Seek } from '../shared/strip';
import type { Album, Note, Section, Track, Trace } from '../core/types';

const isLit = (x: Note) => x.kind === 'literature';

@Component({
  selector: 'app-track-section',
  imports: [IconComponent, FmtPipe, MdComponent, ChipsComponent, HeardComponent, ListeningStripComponent, NoteRollComponent, FormPanelComponent, NudgeBarComponent],
  template: `
    <div class="player">
      <div class="player-title"><h2><span class="n num">{{ n() }}</span>{{ t().title }}<app-heard [on]="heard()?.tracks?.[key()]"/></h2>
        <span class="now-section scaffold nowsec">@if (section(); as sec) {<span class="dot" [style.background]="kindVar(sec.kind)"></span>{{ sec.label }}}</span></div>
      @if (v(); as v) {
        <app-strip class="viz" [an]="v.an" [ev]="v.ev" [notes]="notes()" [sections]="t().sections" [lines]="lines()" [now]="now()"
          [activeNote]="note()?.id" [noteSpan]="noteSpan()" [blind]="blind()" (seek)="seek($event)" (zoom)="zoomed.set($event)"/>
        <div class="viz-legend scaffold">
          <span class="lanes-key">@if (v.ev?.lanes) {@for (l of LANES; track l[0]) {<i [style.background]="'var(' + l[1] + ')'"></i>{{ l[2] }} }} @else {No instrument lanes yet}</span>
          <button type="button" (click)="sheet.openConcept('pulse')">Tempo (?)</button>
        </div>
        <div class="viz-legend scaffold zoomnote"><span>{{ zoomNote() }}</span><span class="num bpm">@if (bpm(); as b) {≈ {{ b }} beats a minute}</span></div>
        @if (v.ev?.notes; as lane) {
          <app-roll class="roll scaffold" [lane]="lane" [motifs]="motifs()" [bars]="bars()" [lines]="lines()" [now]="now()" [activeNote]="note()?.id" [blind]="blind()" (seek)="seek($event)"/>
          <div class="viz-legend scaffold roll-legend"><span class="rollsrc">{{ rollSrc() }}</span><button type="button" (click)="sheet.openConcept('motif')">Motif (?)</button></div>
          <div class="roll-motif scaffold rollmotif">{{ motifText() }}</div>
        }
      } @else if (load.error()) {
        <div class="viz-wait muted">No waveform for this track.</div>
      } @else {
        <div class="viz-wait caps muted">Loading the waveform…</div>
      }
      <div class="transport">
        <span class="time num cur">{{ now() | fmt }}</span>
        <div class="tbtns">
          <button type="button" class="tbtn sm prevt" aria-label="Previous track" [disabled]="!prev()" (click)="goTrack(-1)"><app-icon name="prevTrack"/></button>
          <button type="button" class="tbtn scaffold-btn prevn" aria-label="Previous note" (click)="prevNote()"><app-icon name="prev"/></button>
          <button type="button" class="tbtn play" [attr.aria-label]="playing() ? 'Pause' : 'Play ' + t().title" (click)="playing() ? player.pause() : play()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
          <button type="button" class="tbtn scaffold-btn nextn" aria-label="Next note" (click)="nextNote()"><app-icon name="next"/></button>
          <button type="button" class="tbtn sm nextt" aria-label="Next track" [disabled]="!next()" (click)="goTrack(1)"><app-icon name="nextTrack"/></button>
        </div>
        <span class="time r num">{{ duration() | fmt }}</span>
      </div>
    </div>
    @if (t().form.length && v()) {
      <app-form-panel class="formpanel" [spans]="t().form" [grids]="grids()" [now]="now()" [edit]="edit()" [saved]="savedTick()['form'] || 0" (spanEdit)="onSpanEdit($event)"/>
    }
    <div class="note-now scaffold notenow">
      @if (note(); as n) {
        <div class="when">{{ now() + 0.05 >= n.t ? 'Now' : 'Coming up' }} · {{ n.t | fmt }}@if (isLit(n)) { · What was written}</div>
        <h3>{{ n.title }}</h3>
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
      } @else {<p class="muted">No notes on this track yet.</p>}
    </div>
    @if (notes().length) {
      <div class="h2 scaffold">Listening notes</div>
      <ul class="timeline scaffold">
        @for (n of notes(); track n.id) {
          <li [class.active]="n === note() || lit().includes(n)" [class.past]="n.t < (note()?.t ?? 0)">
            <button type="button" class="row" (click)="play(n.t)"><span class="tm">{{ n.t | fmt }}</span><span class="tt">@if (isLit(n)) {<span class="lit-mark">Written</span>}{{ n.title }}@if (n.edited) {<span class="edited-mark">EDITED</span>}</span></button>
            @if (edit() && !isLit(n)) {<app-nudge [value]="n.t" [now]="now()" [saved]="savedTick()[n.id] || 0" (change)="noteEdit(n, $event)"/>}
          </li>
        }
      </ul>
    }
    @if (edit() && t().sections.length) {
      <div class="secedit"><div class="h2">Sections</div>
        <ul class="sections-list">
          @for (s of t().sections; track s.id) {
            <li><div class="sl"><span class="dot" [style.background]="kindVar(s.kind)"></span>{{ s.label }} <span class="num muted" style="font-weight:400">{{ s.start | fmt }}</span>@if (s.edited) {<span class="edited-mark">EDITED</span>}</div>
              <app-nudge class="flush" [value]="s.start" [now]="now()" [saved]="savedTick()[s.id] || 0" (change)="sectionEdit(s, $event)"/></li>
          }
        </ul>
      </div>
    }`,
  host: { class: 'track-sec', '[class.playing]': 'following()', '[attr.data-track]': 't().id' },
})
export class TrackSectionComponent {
  private readonly data = inject(DataService);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly player = inject(PlayerService);
  readonly prefs = inject(PrefsService);
  readonly sheet = inject(SheetService);
  readonly LANES = LANES;
  readonly kindVar = kindVar;
  readonly trustLine = trustLine;
  readonly isLit = isLit;

  readonly a = input.required<Album>();
  readonly t = input.required<Track>();
  readonly heard = input<Trace | null>(null);
  /** A neighbour track's button when the player does not hold this track: the page scrolls to that section. */
  readonly go = output<string>();

  /** The section came near the screen once, or its track played: its analysis loads, and stays. */
  readonly near = signal(false);
  readonly load = resource({
    params: () => (this.near() || this.following() ? { album: this.a().id, track: this.t().id } : undefined),
    loader: async ({ params: p }) => {
      const [an, ev] = await Promise.all([this.data.analysis(p.album, p.track), this.data.evidence(p.album, p.track)]);
      return { an, ev };
    },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : undefined));

  /** Bumped after every in-place edit of the notes, sections or spans. */
  readonly edits = signal(0);
  readonly savedTick = signal<Record<string, number>>({});
  readonly local = signal(0);
  readonly scrubbing = signal(false);
  readonly zoomed = signal<[number, number] | null>(null);
  readonly blind = this.prefs.blind;
  readonly edit = this.prefs.edit;

  readonly key = computed(() => key(this.a().id, this.t().id));
  readonly n = computed(() => this.a().tracks.indexOf(this.t()) + 1);
  readonly following = computed(() => this.player.loaded() === this.key());
  readonly now = computed(() => (this.following() && !this.scrubbing() ? this.player.time() : this.local()));
  readonly playing = computed(() => this.following() && !this.player.paused());
  readonly duration = computed(() => this.v()?.an.duration ?? this.t().duration ?? 0);

  readonly notes = computed(() => { this.edits(); return [...(this.t().notes ?? [])]; });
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
    const n = this.note(), steps = this.steps();
    if (!n) return null;
    const next = steps[steps.indexOf(n) + 1];
    return [n.t, next ? next.t : this.duration()];
  });
  readonly section = computed<Section | null>(() => { this.edits(); return sectionAt(this.t().sections, this.now()); });
  readonly grids = computed(() => { this.edits(); const v = this.v(); return v ? spanBars(this.t().form, v.an.beats, v.an.downbeats ?? [], v.an.meter ?? null) : []; });
  readonly lines = computed(() => chorusLines(this.grids()));
  readonly bars = computed(() => this.grids().flatMap((g) => g.starts));
  readonly motifs = computed(() => motifsOf(this.notes()));
  readonly motifText = computed(() => motifLine(motifAt(this.motifs(), this.now(), this.note()?.id)));
  readonly rollSrc = computed(() => {
    const lane = this.v()?.ev?.notes, now = this.now();
    if (!lane) return '';
    const solo = lane.solos.find((s) => s.start <= now && now < s.end);
    if (solo) return `Notes · hand transcription (WJazzD)${solo.performer ? ` · ${solo.performer}` : ''}`;
    return lane.machine ? 'Notes · machine transcription · approximate' : '';
  });
  readonly bpm = computed(() => { const v = this.v(); return v ? tempoCurve(v.an)?.bpm ?? null : null; });
  readonly zoomNote = computed(() => { const w = this.zoomed(); return w ? `Zoomed ${fmt(w[0])}–${fmt(w[1])} · double-tap: out` : 'Double-tap: zoom to a chorus'; });
  readonly prev = computed(() => this.a().tracks[this.n() - 2] ?? null);
  readonly next = computed(() => this.a().tracks[this.n()] ?? null);

  constructor() {
    // Near the screen (a screen and a half ahead): the waveform loads before the reader reaches it.
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { this.near.set(true); io.disconnect(); } }, { rootMargin: '150% 0px' });
    // While the section follows the player its own position keeps up, so a track that ends or is left keeps its place.
    effect(() => { if (this.following() && !this.scrubbing()) { const t = this.player.time(); untracked(() => this.local.set(t)); } });
    afterNextRender(() => { if (!this.landed) this.local.set(this.player.savedPos(this.a().id, this.t().id)); io.observe(this.host.nativeElement); });
    inject(DestroyRef).onDestroy(() => io.disconnect());
  }

  /** A link landed on this track at `t`: the section's position, and a seek when the player holds the track. */
  private landed = false;
  land(t: number): void {
    this.landed = true;
    this.local.set(t);
    if (this.following()) this.player.seek(t);
  }

  seek({ t, commit }: Seek): void {
    const now = Math.max(0, Math.min(this.duration() - 0.1, t));
    this.local.set(now);
    if ((commit || !this.scrubbing()) && this.following()) this.player.seek(now);
    this.scrubbing.set(!commit);
  }

  play(at?: number): void {
    if (at != null) this.local.set(at);
    if (this.following() && at == null && !this.player.clip()) void this.player.play();
    else void this.player.play({ album: this.a().id, track: this.t().id, at: at ?? this.now() });
  }

  toggle(): void { this.playing() ? this.player.pause() : this.play(); }

  // Track buttons: when this track is loaded, the player moves on (and keeps playing if it played).
  // Otherwise the page scrolls to the neighbour's section.
  goTrack(d: number): void {
    const x = d > 0 ? this.next() : this.prev();
    if (!x) return;
    if (this.following()) return d > 0 ? this.player.nextTrack() : this.player.prevTrack();
    this.go.emit(x.id);
  }

  prevNote(): void { const now = this.now(), prev = [...this.notes()].reverse().find((n) => n.t < now - 2); this.play(prev ? prev.t : 0); }
  nextNote(): void { const now = this.now(), nx = this.notes().find((n) => n.t > now + 0.5); if (nx) this.play(nx.t); }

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
    void this.data.saveEdit(this.a().id, this.t().id, itemId, fields)
      .then(() => this.savedTick.update((m) => ({ ...m, [tick]: (m[tick] || 0) + 1 })));
  }
}
