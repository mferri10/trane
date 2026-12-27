// The card of one curated connection on the record page (trane-a113; docs/ux-map.md, "A connection"). Marco: "In
// connections themselves, we need to make it evident what exactly is being said, first of all. Just referencing a
// mention is not going to carry us anywhere."
// Three columns: the two covers, each with its "Listened" toggle (trane-a119); the plate Alike or Apart, the head and the text of the curator; and the ground of the
// text, in parts: what a critic says (the verbatim words, with who wrote them), who plays, what you can hear (with
// the A and B clips of the named pairs of tracks), and the stored facts of the two records.
// The mark of memory is always in sight: a sentence that stands on the model's memory wears a dotted underline
// (`.mem`, global), with one line of legend under the text. A connection that no stored source carries wears the plate
// "Proposed from memory". Every other sentence stands on the ground: a pointer on it (a tap on a touch screen, or the
// keyboard focus) lights the parts that carry it, and a pointer on a part lights its sentences.
// The engine's figure is the scaffold: it stands behind "The measures". A connection that only a book or memory
// brought has no measures and no such control.

import { NgTemplateOutlet } from '@angular/common';
import { Component, computed, inject, input, signal } from '@angular/core';
import { PlayerService, type PlayReq } from '../core/player.service';
import { ListenedComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe } from '../shared/md';
import { ConnectionComponent } from './connection';
import { DuoDirective } from './duo';
import { FootComponent } from './foot';
import { HeardDirective } from './heard';
import { groundOf, recordOf, slugOf, type GroundItem } from './pure';
import type { V2Connection, V2RecordLine } from './types';

type Side = 'a' | 'b';

@Component({
  selector: 'app-story',
  imports: [ConnectionComponent, CoverDirective, DuoDirective, FmtPipe, FootComponent, HeardDirective, IconComponent, InlinePipe, ListenedComponent, NgTemplateOutlet],
  template: `
    @if (c().story; as s) {
      <div class="pair">
        <div class="two">
          <span [appDuo]="true" [appHeard]="me()"><img [appCover]="me()" [size]="150" alt="" loading="lazy"></span>
          <a [appDuo]="true" [appHeard]="c().other" [href]="href()" [attr.aria-label]="'Open ' + title(c().other)"><img [appCover]="c().other" [size]="150" alt="" loading="lazy"></a>
        </div>
        <div class="lab">
          <div><span class="nm" [class.hot]="lit().has('record:' + me())">{{ title(me()) }}<i>{{ by(me()) }}</i></span><app-listened kind="record" [id]="me()" [name]="title(me())"/></div>
          <div><a class="nm" [href]="href()" [class.hot]="lit().has('record:' + c().other)">{{ title(c().other) }}<i>{{ by(c().other) }}</i></a><app-listened kind="record" [id]="c().other" [name]="title(c().other)"/></div>
        </div>
      </div>
      <div class="body">
        <div class="plates">
          <span class="plate" [class.ink]="apart()">{{ apart() ? 'Apart' : 'Alike' }}</span>
          @if (c().curated?.basis === 'memory') {<span class="plate plain" title="No stored source joins the two records: the model proposed this connection from its memory.">Proposed from memory</span>}
        </div>
        <h3>{{ s.head }}</h3>
        <p class="txt">@for (z of s.sentences; track $index; let i = $index) {<span class="s" [class.mem]="z.memory" [class.at]="on(i)" tabindex="0"
          (pointerenter)="over.set(i)" (pointerleave)="over.set(null)" (focus)="over.set(i)" (blur)="over.set(null)" (click)="tap(i)" [innerHTML]="z.text | inline"></span>{{ ' ' }}}</p>
        @if (memory()) {<p class="key" [class.hot]="onMemory()"><span class="mem">Dotted</span>: from the model’s memory, with no stored source behind it. Every other sentence stands on the ground beside it.</p>}
        <app-foot [of]="s"/>
        <div class="ctl">
          @if (c().factors.length) {<button type="button" [attr.aria-expanded]="measures()" (click)="measures.set(!measures())">The measures {{ measures() ? '▾' : '▸' }}</button>}
          <a [href]="href()">Open the record →</a>
        </div>
        @if (measures()) {<app-connection class="fig" [c]="c()" [me]="me()" [meTitle]="title(me())" [records]="records()" [bare]="true"/>}
      </div>
      <div class="ground" aria-label="What the text stands on">
        @if (g().critic.length || g().more.length) {
          <div class="g"><h4>What a critic says</h4>
            @for (x of g().critic; track $index) {<ng-container [ngTemplateOutlet]="item" [ngTemplateOutletContext]="{ $implicit: x }"/>}
            @if (g().more.length; as n) {
              <button type="button" class="more" [attr.aria-expanded]="more()" (click)="more.set(!more())">{{ more() ? '▾' : '▸' }} {{ n }} more {{ n === 1 ? 'text stands' : 'texts stand' }} behind this connection</button>
              @if (more()) {@for (x of g().more; track $index) {<ng-container [ngTemplateOutlet]="item" [ngTemplateOutletContext]="{ $implicit: x }"/>}}
            }
          </div>
        }
        @if (g().players.length) {<div class="g"><h4>Who plays</h4>@for (x of g().players; track $index) {<ng-container [ngTemplateOutlet]="item" [ngTemplateOutletContext]="{ $implicit: x }"/>}</div>}
        @if (g().hear.length) {<div class="g"><h4>What you can hear</h4>@for (x of g().hear; track $index) {<ng-container [ngTemplateOutlet]="item" [ngTemplateOutletContext]="{ $implicit: x }"/>}</div>}
        @if (g().facts.length) {<div class="g"><h4>The facts of the two records</h4>@for (x of g().facts; track $index) {<ng-container [ngTemplateOutlet]="item" [ngTemplateOutletContext]="{ $implicit: x }"/>}</div>}
        @if (!g().refs.size) {<p class="none">No stored ground: the whole text stands on the model’s memory.</p>}
      </div>

      <ng-template #item let-x>
        <div class="it" [class.hot]="lit().has(x.ref) || ref() === x.ref" [class.unused]="!x.used" (pointerenter)="ref.set(x.ref)" (pointerleave)="ref.set(null)">
          <span class="says" [innerHTML]="x.says | inline"></span>
          @if (x.words) {<q>{{ x.words }}</q>}
          @if (x.cite) {<cite>{{ x.cite }}</cite>}
          @for (k of x.credits ?? []; track $index) {<q>{{ k.words }}</q><cite>This credit stands on a text: {{ k.who }}@if (k.year) {, {{ k.year }}}</cite>}
          @if (x.clips; as k) {
            <span class="clips">
              <button type="button" class="clip" [class.on]="playing(x, 'a')" (click)="play(x, 'a')" [attr.aria-label]="'Play clip A: ' + k.a.title"><app-icon [name]="playing(x, 'a') ? 'pause' : 'play'"/>A · {{ k.a.title }} <span class="num">{{ k.a.span.start | fmt }}</span></button>
              <button type="button" class="clip" [class.on]="playing(x, 'b')" (click)="play(x, 'b')" [attr.aria-label]="'Play clip B: ' + k.b.title"><app-icon [name]="playing(x, 'b') ? 'pause' : 'play'"/>B · {{ k.b.title }} <span class="num">{{ k.b.span.start | fmt }}</span></button>
              <button type="button" class="clip then" (click)="both(x)">A, then B</button>
            </span>
          }
        </div>
      </ng-template>
    }
  `,
  styles: `
    :host { display: grid; grid-template-columns: 300px minmax(0, 1fr) 420px; background: var(--card); box-shadow: 0 0 0 2px var(--ink); margin-top: 18px; container: story / inline-size; }
    .pair { background: var(--ink); padding: 20px; display: flex; flex-direction: column; gap: 12px; }
    .two { display: grid; grid-template-columns: 1fr 1fr; --cut-ink: var(--paper); } .two > * { aspect-ratio: 1; }
    .lab { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; color: var(--paper); font: 500 12px/1.25 "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; }
    .lab > div { display: flex; flex-direction: column; align-items: flex-start; justify-content: space-between; gap: 8px; min-width: 0; }
    .nm { padding: 3px 5px; margin: -3px -5px; color: inherit; text-decoration: none; overflow-wrap: anywhere; }
    .lab i { display: block; font-style: normal; font-weight: 400; opacity: .7; }
    .lab .hot { background: var(--cyan); color: var(--on-cyan); }
    .body { padding: 22px 30px 20px; min-width: 0; }
    .plates { display: flex; gap: 6px; flex-wrap: wrap; }
    h3 { font: 600 clamp(24px, 2.3vw, 34px)/.98 "Oswald", sans-serif; letter-spacing: .01em; text-transform: uppercase; margin: 10px 0 12px; overflow-wrap: anywhere; }
    .txt { font-size: 19.5px; line-height: 1.5; margin: 0; max-width: 58ch; }
    .s { padding: 1px 0; outline: none; }
    .s.at { background: var(--cyan-wash); box-shadow: 0 0 0 3px var(--cyan-wash); }
    .s.mem.at { background: none; box-shadow: none; text-decoration-style: solid; }
    .key { font-size: 13px; color: var(--muted); margin: 14px 0 0; } .key .mem { text-underline-offset: 3px; } .key.hot { color: var(--ink); }
    app-foot { margin-top: 12px; }
    .ctl { display: flex; gap: 18px; flex-wrap: wrap; align-items: baseline; margin-top: 14px; }
    .ctl button, .ctl a { border: 0; background: none; padding: 6px 0; cursor: pointer; text-decoration: none; color: var(--accent); font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
    .fig { margin-top: 8px; border-top: 1px solid var(--rule); padding-top: 10px; }
    .ground { border-left: 2px solid var(--ink); padding: 18px 22px 20px; display: flex; flex-direction: column; gap: 16px; background: var(--paper); min-width: 0; }
    h4 { margin: 0 0 6px; font: 500 11.5px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--muted); }
    .it { margin: 0 -8px 6px; padding: 5px 8px; font-size: 14.5px; line-height: 1.36; border-left: 3px solid transparent; }
    .it.unused { color: var(--muted); }
    .it.hot { background: var(--cyan-wash); border-left-color: var(--cyan-deep); color: var(--ink); }
    .says { display: block; }
    q { display: block; font-style: italic; margin-top: 2px; quotes: "“" "”"; }
    cite { display: block; font: 400 11px "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); margin-top: 2px; }
    .more { border: 0; background: none; padding: 6px 0; cursor: pointer; text-align: left; color: var(--accent); font: 500 11.5px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; }
    .clips { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px; }
    .clip { display: inline-flex; align-items: center; gap: 5px; min-height: 30px; padding: 3px 9px 2px 6px; border: 1.5px solid var(--ink); border-radius: 0; background: var(--card); color: var(--ink); font: 500 11.5px "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; cursor: pointer; text-align: left; }
    .clip.then { padding-left: 9px; } .clip.on { background: var(--cyan); color: var(--on-cyan); }
    .clip app-icon { display: inline-flex; width: 12px; height: 12px; } .clip .num { color: var(--muted); } .clip.on .num { color: inherit; }
    .none { font-size: 14px; color: var(--muted); margin: 0; }
    @container record (max-width: 1240px) {
      :host { grid-template-columns: 248px minmax(0, 1fr); }
      .ground { grid-column: 1 / -1; border-left: 0; border-top: 2px solid var(--ink); }
    }
    @container record (max-width: 719px) {
      :host { grid-template-columns: minmax(0, 1fr); }
      .pair { flex-direction: row; align-items: center; padding: 12px; } .two { width: 132px; flex: none; } .lab { grid-template-columns: 1fr; gap: 6px; }
      .body { padding: 16px; } .txt { font-size: 18px; }
      .ground { padding: 14px 16px 16px; }
      .clip { min-height: 40px; }
    }
  `,
})
export class StoryComponent {
  private readonly player = inject(PlayerService);

  /** A connection that the record of the page keeps, with its text. */
  readonly c = input.required<V2Connection>();
  /** The record of the page. */
  readonly me = input.required<string>();
  readonly records = input.required<Map<string, V2RecordLine>>();

  readonly apart = computed(() => this.c().curated?.list === 'apart');
  readonly href = computed(() => `#/v2/record/${this.c().other}`);
  readonly g = computed(() => groundOf(this.c(), this.me(), (id) => this.title(id)));
  /** True when a sentence of the text stands on memory: the legend shows. */
  readonly memory = computed(() => !!this.c().story?.sentences.some((s) => s.memory));

  readonly measures = signal(false);
  readonly more = signal(false);
  /** The sentence under the pointer or with the focus, the sentence that a tap holds, and the part under the pointer. */
  readonly over = signal<number | null>(null);
  private readonly held = signal<number | null>(null);
  readonly ref = signal<string | null>(null);

  private readonly now = computed(() => this.over() ?? this.held());
  /** The references that the sentence in hand stands on: their parts light. A memory sentence lights none. */
  readonly lit = computed(() => { const i = this.now(), s = i === null ? null : this.c().story?.sentences[i]; return new Set(s && !s.memory ? s.grounds : []); });
  readonly onMemory = computed(() => { const i = this.now(); return i !== null && !!this.c().story?.sentences[i]?.memory; });
  /** A sentence is lit when it is in hand, or when the part under the pointer carries it. */
  on(i: number): boolean { const r = this.ref(); return this.now() === i || (!!r && !!this.c().story?.sentences[i]?.grounds.includes(r)); }
  /** A tap holds a sentence, so a touch screen shows its ground; a second tap lets it go. */
  tap(i: number): void { this.held.update((h) => (h === i ? null : i)); }

  title(id: string): string { return this.records().get(id)?.title ?? id; }
  by(id: string): string { const r = this.records().get(id); return r ? [r.artist, r.year].filter(Boolean).join(' · ') : ''; }

  /* ---------------- the two clips of a pair of tracks ---------------- */

  private key(x: GroundItem, side: Side): string { return `story:${x.ref}:${this.me()}:${side}`; }
  playing(x: GroundItem, side: Side): boolean { return this.player.clip()?.key === this.key(x, side) && !this.player.paused(); }

  private req(x: GroundItem, side: Side): PlayReq | null {
    const k = x.clips?.[side];
    if (!k) return null;
    return { album: recordOf(k.track), track: slugOf(k.track), v2: true, clip: { key: this.key(x, side), start: k.span.start, end: k.span.end, label: `${side.toUpperCase()} · ${k.title}` } };
  }

  play(x: GroundItem, side: Side): void {
    if (this.player.clip()?.key === this.key(x, side)) { this.player.toggle(); return; }
    const r = this.req(x, side);
    if (r) void this.player.play(r);
  }

  both(x: GroundItem): void {
    const a = this.req(x, 'a'), b = this.req(x, 'b');
    if (a && b) void this.player.chain([a, b]);
  }
}
