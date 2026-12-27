// One track on the record page of the new version (trane-a97, trane-a110). Everything is in sight: a play button, the
// number, the title, the length, the strip of the four stems, the text of the featured track, and every note with its
// number and its time. The same number stands on the strip. A note and its number light each other, and a click on
// either plays from that time. A click on the strip plays from there.
// Nothing stands behind a control (trane-a125; Marco: "there just is not reason to hide anything"). The strip carries
// the tempo in a band of its own. The tags of the track stand under its title; a tag with a time plays from there and
// opens its pane. The connections to tracks of other records stand under the notes, one line each: five alike and two
// apart at most, as the bundle gives them (trane-a113). The whole figure of a pair opens from its line.
// Listen blind shows one grey shape and hides the tempo, the tags, the notes, the connections and the text of the
// featured track.
// A track far from the window is not laid out (`content-visibility`): one record has 88 of them.

import { Component, computed, inject, input, signal } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { PrefsService } from '../core/prefs.service';
import { IconComponent } from '../shared/icon';
import { FmtPipe, MdComponent } from '../shared/md';
import { ConnectionComponent } from './connection';
import { FootComponent } from './foot';
import { featuredText, notesOf, trackLists, trackTags } from './pure';
import { V2StripComponent } from './strip';
import type { V2Connection, V2Record, V2RecordLine, V2Strip, V2Text, V2Track } from './types';

@Component({
  selector: 'app-v2-track',
  imports: [IconComponent, FmtPipe, MdComponent, ConnectionComponent, FootComponent, V2StripComponent],
  template: `
    <button type="button" class="pbtn" [class.on]="playing()" [attr.aria-label]="(playing() ? 'Pause ' : 'Play ') + t().title" (click)="playPause()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
    <div class="thead">
      <span class="n num">{{ t().position }}</span>
      <h3>{{ t().title }}</h3>
      @if (featured()) {<span class="plate">Featured</span>}
      <span class="dur num">{{ t().duration | fmt }}</span>
    </div>
    <div class="tbody">
      @if (!prefs.blind() && tags().length) {
        <div class="chips" aria-label="Tags of the track">
          @for (g of tags(); track g.id) {
            @if (g.at !== null) {<button type="button" class="chip" [attr.data-pane]="'tag:' + g.id" [title]="'Play from ' + (g.at | fmt)" (click)="playAt(g.at)">{{ g.name }} <span class="num when">▸ {{ g.at | fmt }}</span></button>}
            @else {<button type="button" class="chip" [attr.data-pane]="'tag:' + g.id">{{ g.name }}</button>}
          }
        </div>
      }
      <app-v2-strip [strip]="strip()" [duration]="t().duration || 0" [marks]="times()" [hot]="hot()" [now]="now()" [blind]="prefs.blind()" [tempo]="true"
        (seek)="playAt($event)" (note)="playNote(notes()[$event])" (over)="hot.set($event)"/>
      @if (!prefs.blind()) {
        @if (featured() && ftext(); as x) {<div class="ftext"><app-md [text]="x.body"/><app-foot [of]="x"/></div>}
        @if (notes().length) {
          <ol class="notes">
            @for (n of notes(); track n.id; let i = $index) {
              <li [class.hot]="hot() === i" (mouseenter)="hot.set(i)" (mouseleave)="hot.set(null)" (click)="onNote($event, n)">
                @if (n.t !== null) {<button type="button" class="at num" [title]="n.where || ''" [attr.aria-label]="'Note ' + (i + 1) + ': play from ' + (n.t | fmt)"><b>{{ i + 1 }}</b>{{ n.t | fmt }}</button>}
                @else {<span class="at whole">Whole track</span>}
                <div><app-md [text]="n.body"/><app-foot [of]="n"/></div>
              </li>
            }
          </ol>
        }
        @if (pairs().length) {
          <div class="pairs" aria-label="Connections of the track">
            @for (x of pairs(); track x.c.other) {<app-connection [c]="x.c" [me]="t().id" [meTitle]="t().title" [records]="records()" [apart]="x.apart" [compact]="true"/>}
          </div>
        }
      }
    </div>
  `,
  styles: `
    /* The padding at the sides keeps the numbers at the ends of a strip inside the box, which content-visibility clips. */
    :host { display: grid; grid-template-columns: 44px minmax(0, 1fr); column-gap: 16px; padding: 18px 10px 20px; margin: 0 -10px; content-visibility: auto; contain-intrinsic-size: auto 460px; background: linear-gradient(var(--rule), var(--rule)) center bottom / calc(100% - 20px) 1px no-repeat; scroll-margin-top: calc(var(--bar-h, 0px) + 8px); }
    .pbtn { grid-column: 1; grid-row: 1 / 3; align-self: start; width: 44px; height: 44px; padding: 0; border: 0; border-radius: 0; background: var(--ink); color: var(--paper); display: grid; place-items: center; cursor: pointer; }
    .pbtn.on { background: var(--cyan); color: var(--on-cyan); }
    @media (hover: hover) { .pbtn:not(.on):hover { background: var(--cyan-deep); } }
    .thead { grid-column: 2; display: flex; align-items: baseline; gap: 12px; margin-bottom: 8px; min-width: 0; }
    .n, .dur { color: var(--muted); font-size: 15px; }
    :host(.here) .n { background: var(--cyan); color: var(--on-cyan); padding: 0 6px; }
    h3 { font: 600 24px/1.1 "Oswald", sans-serif; letter-spacing: .01em; text-transform: uppercase; margin: 0; min-width: 0; overflow-wrap: anywhere; }
    .plate { flex: none; align-self: center; }
    .dur { margin-left: auto; }
    .tbody { grid-column: 2; min-width: 0; }
    .ftext { font-size: 17px; margin: 14px 0 0; max-width: 78ch; }
    .notes { list-style: none; margin: 14px 0 0; padding: 0; display: grid; grid-template-columns: 1fr 1fr; column-gap: 34px; }
    .notes li { display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 12px; border-top: 1px solid var(--rule); padding: 10px 0 11px; font-size: 15.5px; line-height: 1.4; cursor: pointer; }
    .notes li:only-child { grid-column: 1 / -1; max-width: 78ch; }
    .notes app-foot { margin-top: 3px; font-size: 13px; }
    .at { display: flex; gap: 8px; align-items: center; align-self: start; min-height: 22px; border: 0; background: none; padding: 0; font-size: 15px; letter-spacing: .04em; cursor: pointer; }
    .at b { display: grid; place-items: center; width: 19px; height: 19px; background: var(--ink); color: var(--paper); font-weight: 500; font-size: 11.5px; }
    .at.whole { font: 500 11px/1.3 "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); cursor: default; }
    li.hot .at { color: var(--cyan-deep); } li.hot .at b { background: var(--cyan); color: var(--on-cyan); }
    .chips { gap: 6px; margin: 0 0 8px; } .chip { border-radius: 0; padding: 2px 10px; min-height: 28px; }
    .when { font-size: 12px; color: var(--muted); margin-left: 3px; } 
    .pairs { margin-top: 16px; border-top: 1px solid var(--ink); } .pairs app-connection:last-child { border-bottom: 0; }
    @container record (max-width: 719px) {
      :host { grid-template-columns: 40px minmax(0, 1fr); column-gap: 12px; }
      .pbtn { grid-row: 1; width: 40px; height: 40px; }
      .thead { min-height: 40px; align-items: center; margin-bottom: 10px; }
      h3 { font-size: 19px; }
      .tbody { grid-column: 1 / -1; }
      .notes { grid-template-columns: minmax(0, 1fr); }
      .chip { min-height: 34px; }
    }
  `,
  host: { '[id]': "'t-' + t().slug", '[class.here]': 'here()' },
})
export class V2TrackComponent {
  readonly player = inject(PlayerService);
  readonly prefs = inject(PrefsService);

  readonly r = input.required<V2Record>();
  readonly t = input.required<V2Track>();
  readonly featured = input(false);
  /** The URL names this track. */
  readonly here = input(false);
  /** The lanes of the track; null: it has no stems; undefined: the file of the record still loads. */
  readonly strip = input<V2Strip | null | undefined>();
  /** Every connection between a track of this record and a track of another one. */
  readonly conns = input<V2Connection[]>([]);
  readonly records = input.required<Map<string, V2RecordLine>>();

  /** The note under the pointer, by its place in the list. */
  readonly hot = signal<number | null>(null);

  private readonly rec = computed(() => this.r().record.id);

  readonly ftext = computed(() => featuredText(this.r()));
  /** The timed notes first, in the order of their times: the place in the list is the number. */
  readonly notes = computed(() => notesOf(this.r(), this.t().id));
  readonly times = computed(() => this.notes().filter((n) => n.t != null).map((n) => n.t!));
  readonly tags = computed(() => trackTags(this.r(), this.t()));
  /** The connections of this track, the alike ones first. */
  readonly pairs = computed(() => { const g = trackLists(this.conns(), this.t().id); return [...g.alike.map((c) => ({ c, apart: false })), ...g.apart.map((c) => ({ c, apart: true }))]; });

  private readonly mine = computed(() => this.player.isLoaded(this.rec(), this.t().slug));
  readonly playing = computed(() => this.mine() && !this.player.paused() && !this.player.clip());
  /** The play head: where the track plays, or where it was left. Null: at the start. */
  readonly now = computed(() => (this.mine() ? this.player.time() : this.player.savedPos(this.rec(), this.t().slug)) || null);

  private req(at: number) { return { album: this.rec(), track: this.t().slug, at, v2: true }; }

  /** Play the whole track from where it was left, or pause it. A clip of this track gives way to the track. */
  playPause(): void {
    if (this.mine() && !this.player.clip()) { this.player.toggle(); return; }
    void this.player.play(this.req(this.now() ?? 0));
  }

  playAt(t: number): void { void this.player.play(this.req(t)); }
  playNote(n: V2Text): void { if (n.t !== null) this.playAt(n.t); }

  /** A click anywhere on a note plays it, but not on a link or a term in it, and not at the end of a text selection. */
  onNote(e: MouseEvent, n: V2Text): void {
    const el = e.target as HTMLElement;
    if (el.closest('a, dfn, [data-pane], button:not(.at)') || window.getSelection()?.toString()) return;
    this.playNote(n);
  }
}
