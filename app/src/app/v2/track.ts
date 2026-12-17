// One track on the record page of the new version (trane-a97). A row: a play button, the number, the title, the
// length. Open, it shows the listening strip (the stem view of legacy: waveform, instrument lanes, tempo), the tags
// that stand on the track, its few notes, and its connections to tracks of other records. The featured track is open
// on load, carries a plate, and has its own text above the strip. The waveform and the lanes load when the row opens.
// Listen blind hides the lanes, the note marks, the chips and the notes: the page's `.blind` class and the strip's
// own input.

import { Component, computed, inject, input, output, resource, signal } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService } from '../core/player.service';
import { PrefsService } from '../core/prefs.service';
import { LANES } from '../core/viz';
import { IconComponent } from '../shared/icon';
import { FmtPipe, MdComponent } from '../shared/md';
import { ListeningStripComponent, type Seek } from '../shared/strip';
import { ConnectionComponent } from './connection';
import { FootComponent } from './foot';
import { featuredText, noteMarks, notesOf, trackGroups, trackTags } from './pure';
import type { V2Connection, V2Record, V2RecordLine, V2Track } from './types';

@Component({
  selector: 'app-v2-track',
  imports: [IconComponent, FmtPipe, MdComponent, ListeningStripComponent, ConnectionComponent, FootComponent],
  template: `
    <div class="thead">
      <button type="button" class="tbtn sm play" [attr.aria-label]="playing() ? 'Pause' : 'Play ' + t().title" (click)="playPause()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
      <button type="button" class="ttl" [attr.aria-expanded]="open()" (click)="toggle.emit()">
        <span class="n num">{{ t().position }}</span>
        <span class="name">{{ t().title }}@if (featured()) {{{ ' ' }}<span class="plate feat">Featured</span>}</span>
        <span class="dur num">{{ t().duration | fmt }}</span>
        <span class="caret" aria-hidden="true">{{ open() ? '▾' : '▸' }}</span>
      </button>
    </div>
    @if (open()) {
      <div class="tbody">
        @if (featured() && ftext(); as x) {<div class="ftext"><app-md [text]="x.body"/><app-foot [of]="x"/></div>}
        @if (v(); as v) {
          <app-strip class="viz" [an]="v.an" [ev]="v.ev" [notes]="marks()" [now]="now()" [blind]="prefs.blind()" (seek)="seek($event)"/>
          <div class="viz-legend scaffold">
            <span class="lanes-key">@if (v.ev?.lanes) {@for (l of LANES; track l[0]) {<i [style.background]="'var(' + l[1] + ')'"></i>{{ l[2] }} }}</span>
            <span class="num">{{ now() | fmt }} / {{ t().duration | fmt }}</span>
          </div>
        } @else if (load.error()) {
          <div class="nowave muted">No waveform for this track yet. The play button works.</div>
        } @else {
          <div class="nowave caps muted">Loading the waveform…</div>
        }
        @if (tags().length) {
          <div class="chips scaffold">@for (g of tags(); track g.id) {<button type="button" class="chip" [attr.data-pane]="'tag:' + g.id">{{ g.name }}@if (g.at !== null) {{{ ' ' }}<span class="num at">{{ g.at | fmt }}</span>}</button>}</div>
        }
        @if (notes().length) {
          <ul class="notes scaffold">
            @for (n of notes(); track n.id) {
              <li>
                @if (n.t !== null) {<button type="button" class="at-play when" (click)="playAt(n.t)">{{ n.where || 'Listen' }}<span class="at-t num">{{ n.t | fmt }}</span></button>}
                @else {<span class="when whole">{{ n.where || 'The whole track' }}</span>}
                <app-md [text]="n.body"/><app-foot [of]="n"/>
              </li>
            }
          </ul>
        } @else if (hasTexts()) {<p class="none muted scaffold">No notes on this track.</p>}
        @if (count()) {
          <button type="button" class="cfold" [attr.aria-expanded]="conn()" (click)="conn.set(!conn())">
            <span class="caret" aria-hidden="true">{{ conn() ? '▾' : '▸' }}</span> Connections
            <span class="cnt">@if (g().alike.length) {{{ g().alike.length }} alike}@if (g().alike.length && g().apart.length) { · }@if (g().apart.length) {{{ g().apart.length }} apart}</span>
          </button>
          @if (conn()) {
            @if (g().alike.length) {
              <div class="h3">Alike <span class="cnt">{{ g().alike.length }}</span></div>
              @for (c of g().alike; track c.other) {<app-connection [c]="c" [me]="t().id" [meTitle]="t().title" [records]="records()"/>}
            }
            @if (g().apart.length) {
              <div class="h3">Apart <span class="cnt">{{ g().apart.length }}</span></div>
              @for (c of g().apart; track c.other) {<app-connection [c]="c" [me]="t().id" [meTitle]="t().title" [records]="records()" [apart]="true"/>}
            }
          }
        }
      </div>
    }
  `,
  styles: `
    :host { display: block; border-bottom: 1px solid var(--rule); scroll-margin-top: calc(var(--bar-h, 0px) + 12px); }
    :host(.featured) { border: 1px solid var(--ink); border-radius: 6px; padding: 4px 14px; background: var(--surface); margin: 0 0 18px; }
    .thead { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 10px; align-items: center; padding: 8px 0; }
    .ttl { display: grid; grid-template-columns: 28px minmax(0, 1fr) auto 14px; gap: 8px; align-items: baseline; border: 0; background: none; padding: 6px 0; text-align: left; cursor: pointer; min-height: 44px; }
    .n { color: var(--muted); font-size: 14px; }
    .name { font: 600 19px/1.2 "Newsreader", serif; }
    :host(.featured) .name { font-size: 24px; }
    .dur { color: var(--muted); font-size: 14px; }
    .caret { color: var(--accent); font-size: 12px; }
    .plate.feat { background: var(--ink); color: var(--bg); vertical-align: middle; }
    .tbody { padding: 0 0 18px; }
    .ftext { margin: 4px 0 14px; max-width: 68ch; }
    .nowave { min-height: 64px; display: grid; place-items: center; font-size: 13px; }
    /* Listen blind: the global rule loses to the display this component sets, so the component says it too. */
    :host-context(.blind) .scaffold { display: none; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 14px 0 0; }
    .chip .at { font-size: 12px; color: var(--muted); }
    .notes { list-style: none; margin: 14px 0 0; padding: 0; display: grid; gap: 14px; max-width: 68ch; }
    .notes .when { display: block; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; margin-bottom: 2px; }
    .notes .when.whole { color: var(--muted); }
    .none { margin: 12px 0 0; font-size: 15px; }
    .cfold { display: flex; gap: 8px; align-items: baseline; margin-top: 16px; border: 0; background: none; padding: 8px 0; cursor: pointer; font: 500 13px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; min-height: 44px; }
    .cnt { color: var(--muted); font-weight: 400; letter-spacing: .08em; }
    .h3 { font: 500 12px "Oswald", sans-serif; letter-spacing: .16em; text-transform: uppercase; border-bottom: 1px solid var(--ink); padding-bottom: 4px; margin: 14px 0 0; }
  `,
  host: { '[class.featured]': 'featured()', '[class.open]': 'open()', '[id]': "'t-' + t().slug" },
})
export class V2TrackComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly prefs = inject(PrefsService);
  readonly LANES = LANES;

  readonly r = input.required<V2Record>();
  readonly t = input.required<V2Track>();
  readonly featured = input(false);
  readonly open = input(false);
  /** Every connection between a track of this record and a track of another one. */
  readonly conns = input<V2Connection[]>([]);
  readonly records = input.required<Map<string, V2RecordLine>>();
  readonly toggle = output<void>();

  /** The connections fold. */
  readonly conn = signal(false);

  private readonly rec = computed(() => this.r().record.id);
  readonly load = resource({
    params: () => (this.open() ? { rec: this.rec(), slug: this.t().slug } : undefined),
    loader: async ({ params: p }) => {
      const [an, ev] = await Promise.all([this.data.analysis(p.rec, p.slug), this.data.evidence(p.rec, p.slug)]);
      return { an, ev };
    },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));

  readonly ftext = computed(() => featuredText(this.r()));
  readonly notes = computed(() => notesOf(this.r(), this.t().id));
  readonly marks = computed(() => noteMarks(this.notes()));
  readonly tags = computed(() => trackTags(this.r(), this.t()));
  /** A record whose texts exist says so when a track has no note; a record with no text yet says nothing. */
  readonly hasTexts = computed(() => this.r().texts.some((x) => x.kind === 'note'));
  readonly g = computed(() => trackGroups(this.conns(), this.t().id));
  readonly count = computed(() => this.g().alike.length + this.g().apart.length);

  private readonly mine = computed(() => this.player.isLoaded(this.rec(), this.t().slug));
  readonly playing = computed(() => this.mine() && !this.player.paused() && !this.player.clip());
  readonly now = computed(() => (this.mine() ? this.player.time() : this.player.savedPos(this.rec(), this.t().slug)));

  private req(at: number) { return { album: this.rec(), track: this.t().slug, at, v2: true }; }

  /** Play the whole track from where it was left, or pause it. A clip of this track gives way to the track. */
  playPause(): void {
    if (this.mine() && !this.player.clip()) { this.player.toggle(); return; }
    void this.player.play(this.req(this.mine() ? this.player.time() : this.player.savedPos(this.rec(), this.t().slug)));
  }

  playAt(t: number): void { void this.player.play(this.req(t)); }

  /** A drag on the strip moves the playhead of a loaded track; a tap on the strip of another track loads it there. */
  seek({ t, commit }: Seek): void {
    if (this.mine()) this.player.seek(t);
    else if (commit) void this.player.cue(this.rec(), this.t().slug, t, true);
  }
}
