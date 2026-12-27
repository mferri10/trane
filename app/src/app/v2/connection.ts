// One connection of the new version, and its figure (trane-a97; the mock-up of the pre-brief, Marco's q5 A).
// The figure has five rows, always in the same order: players, time, critics, sound, tunes. A bar to the right says
// the two are alike on that layer; a bar to the left says they are apart; the length is the strength. A row with no
// bar holds nothing. Each row carries the one line that code made for it, and no other text.
// In a list, a connection is one row: the cover, the name, the small figure, one line. A tap opens the whole figure in
// place. A tap on a row of the figure shows its factors: a critic's own words for a contrast, and for a factor that
// can be heard its two clips, A (the track of this page) then B, through the one player.
// On a track of the record page (`compact`, trane-a125) the row is one line: Alike or Apart, the small cover, the other
// track with its record and year, the reason, and the two clips of that reason, which play with no tap to open first.
// Since trane-a113 the figure is the scaffold. A row leads with the head of the story when the connection has one
// (`rowLead`). The card of a curated connection (`story.ts`) shows the figure alone behind "The measures" (`bare`).

import { NgTemplateOutlet } from '@angular/common';
import { Component, computed, inject, input, signal } from '@angular/core';
import { PlayerService, type PlayReq } from '../core/player.service';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe } from '../shared/md';
import { HeardDirective } from './heard';
import { clipsOf, contrastWords, figRows, recordOf, rowLead, slugOf, trackLine, type FigRow } from './pure';
import type { Layer, V2Connection, V2Factor, V2RecordLine, V2Span } from './types';

/** The small figure of a list row: the five rows as thin bars, no text. */
@Component({
  selector: 'app-mini-figure',
  template: `@for (r of rows(); track r.layer) {
    <span class="mrow"><span class="half l">@if (r.apart) {<i class="apart" [class.pale]="!r.own" [style.width.%]="r.apart * 100"></i>}</span><span class="half r">@if (r.alike) {<i class="alike" [class.pale]="!r.own" [style.width.%]="r.alike * 100"></i>}</span></span>
  }`,
  styles: `
    :host { display: grid; gap: 2px; width: 84px; flex: none; background: linear-gradient(var(--faint), var(--faint)) center / 1px 100% no-repeat; }
    .mrow { display: grid; grid-template-columns: 1fr 1fr; height: 5px; }
    .half { display: flex; min-width: 0; } .half.l { justify-content: flex-end; }
    i { display: block; height: 5px; min-width: 2px; }
    .alike { background: var(--alike); margin-left: 1px; } .apart { background: var(--apart); margin-right: 1px; }
    .pale { opacity: .38; }
  `,
  host: { 'aria-hidden': 'true' },
})
export class MiniFigureComponent {
  readonly rows = input.required<FigRow[]>();
}

interface FactorView { f: V2Factor; words: { words: string; who: string } | null; clips: { a: V2Span; b: V2Span } | null }

@Component({
  selector: 'app-connection',
  imports: [CoverDirective, HeardDirective, IconComponent, FmtPipe, InlinePipe, MiniFigureComponent, NgTemplateOutlet],
  template: `
    <ng-template #ab let-f let-k="k">
      <span class="clips">
        <button type="button" class="clip" [class.on]="on(f, 'a')" (click)="play(f, 'a')" [attr.aria-label]="'Play clip A: ' + meTitle()"><app-icon [name]="on(f, 'a') ? 'pause' : 'play'"/>A <span class="num">{{ k.a.start | fmt }}</span></button>
        <button type="button" class="clip" [class.on]="on(f, 'b')" (click)="play(f, 'b')" [attr.aria-label]="'Play clip B: ' + title()"><app-icon [name]="on(f, 'b') ? 'pause' : 'play'"/>B <span class="num">{{ k.b.start | fmt }}</span></button>
      </span>
    </ng-template>
    @if (compact()) {
      <div class="crow">
        <button type="button" class="copen" [attr.aria-expanded]="open()" (click)="open.set(!open())">
          <span class="plate" [class.apart]="apart()" [class.alike]="!apart()">{{ apart() ? 'Apart' : 'Alike' }}</span>
          <span class="cov" [appHeard]="rec()" #h="appHeard"><img [appCover]="rec()" [size]="44" [alt]="h.on() ? 'Listened.' : ''" loading="lazy"></span>
          <span class="lwho"><b>{{ title() }}</b><span class="sub"><i>{{ line()?.title }}</i> · <span class="num">{{ line()?.year }}</span></span></span>
          <span class="lline" [innerHTML]="said().line | inline"></span>
          <span class="caret" aria-hidden="true">{{ open() ? '▾' : '▸' }}</span>
        </button>
        @if (said().factor; as f) {<ng-container [ngTemplateOutlet]="ab" [ngTemplateOutletContext]="{ $implicit: f, k: clipsFor(f) }"/>}
      </div>
    } @else if (!bare()) {
      <button type="button" class="lrow" [attr.aria-expanded]="open()" (click)="open.set(!open())">
        <span class="cov" [appHeard]="rec()" #h="appHeard"><img [appCover]="rec()" [size]="44" [alt]="h.on() ? 'Listened.' : ''" loading="lazy"></span>
        <span class="lwho"><b>{{ title() }}</b><span class="sub">{{ line()?.artist }}@if (c().track) { · <i>{{ line()?.title }}</i>} · <span class="num">{{ line()?.year }}</span></span></span>
        <app-mini-figure [rows]="rows()"/>
        <span class="lline" [innerHTML]="lead() | inline"></span>
        <span class="caret" aria-hidden="true">{{ open() ? '▾' : '▸' }}</span>
      </button>
    }
    @if (open() || bare()) {
      <div class="full">
        @if (!bare()) {
          <div class="top">
            <span class="plates">
              @if (c().shows.oppositional) {<span class="plate apart">Apart</span>}
              @if (c().shows.aligned) {<span class="plate alike">Alike</span>}
              @if (c().same_leader) {<span class="plate plain">Same leader</span>}
            </span>
            <a class="jump" [href]="href()">{{ c().track ? 'Open the track →' : 'Open the record →' }}</a>
          </div>
        }
        <div class="fig">
          <div class="axis" aria-hidden="true"><span></span><span class="track"><span>← apart</span><span>alike →</span></span><span></span></div>
          @for (r of rows(); track r.layer) {
            <div class="row" [class.none]="!r.holds">
              <span class="lname">{{ r.name }}</span>
              <span class="track" role="img" [attr.aria-label]="label(r)">
                <span class="half l">@if (r.apart) {<i class="bar apart" [class.pale]="!r.own" [style.width.%]="r.apart * 100" [title]="r.name + ': apart ' + r.apart.toFixed(2)"></i>}</span>
                <span class="half r">@if (r.alike) {<i class="bar alike" [class.pale]="!r.own" [style.width.%]="r.alike * 100" [title]="r.name + ': alike ' + r.alike.toFixed(2)"></i>}</span>
              </span>
              <div class="ltext">
                @if (!r.holds) {<span class="nothing">—</span>}
                @else if (layer() === r.layer && views(r).length) {
                  <button type="button" class="fold" (click)="pick(null)" [attr.aria-label]="'Fold ' + r.name">▾ <span class="n">{{ views(r).length }} {{ views(r).length === 1 ? 'reason' : 'reasons' }}</span></button>
                  <ul class="factors">
                    @for (v of views(r); track v.f.id) {
                      <li>
                        <span class="dot" [class.apart]="v.f.direction === 'oppositional'"></span>
                        @if (v.words; as w) {<span class="fline"><q>{{ w.words }}</q>{{ ' ' }}<span class="cite">{{ w.who }}</span></span>} @else {<span class="fline" [innerHTML]="v.f.line | inline"></span>}
                        @if (v.clips; as k) {<ng-container [ngTemplateOutlet]="ab" [ngTemplateOutletContext]="{ $implicit: v.f, k }"/>}
                      </li>
                    }
                  </ul>
                } @else if (r.own && views(r).length) {
                  <button type="button" class="fold" (click)="pick(r.layer)" [attr.aria-label]="'Unfold ' + r.name">▸ <span [innerHTML]="r.line | inline"></span></button>
                } @else {
                  <span [innerHTML]="r.line | inline"></span>
                  @if (!r.own) {<span class="from">from the two records</span>}
                }
              </div>
            </div>
          }
        </div>
        @if (best(); as f) {<button type="button" class="ab" (click)="both(f)">Play A, then B</button>}
      </div>
    }
  `,
  host: { '[class.bare]': 'bare()' },
  styles: `
    :host { display: block; border-bottom: 1px solid var(--rule); container-type: inline-size; }
    :host(.bare) { border-bottom: 0; } :host(.bare) .full { padding: 0; } :host(.bare) .fig { margin-top: 0; }
    .lrow { display: grid; grid-template-columns: 44px minmax(120px, 210px) 84px minmax(0, 1fr) 14px; gap: 12px; align-items: center; width: 100%; padding: 9px 0; border: 0; background: none; text-align: left; cursor: pointer; }
    .crow { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 12px; align-items: center; }
    .copen { display: grid; grid-template-columns: 50px 36px minmax(120px, 220px) minmax(0, 1fr) 12px; gap: 12px; align-items: center; min-height: 48px; padding: 6px 0; border: 0; background: none; text-align: left; cursor: pointer; }
    .copen .plate { justify-self: start; } .copen .cov { width: 36px; height: 36px; border-radius: 0; }
    .copen .lwho b { font-size: 15px; } .copen .sub { font-size: 13px; line-height: 1.25; } .copen .lline { font-size: 14px; }
    @media (hover: hover) { .copen:hover b { color: var(--accent); } }
    .cov { position: relative; width: 44px; height: 44px; border-radius: 3px; overflow: hidden; background: var(--rule); display: block; } .cov img { display: block; width: 100%; height: 100%; object-fit: cover; }
    .lwho { display: grid; min-width: 0; } .lwho b { font: 600 16px/1.15 "Oswald", sans-serif; text-transform: uppercase; }
    .sub { font-size: 13.5px; color: var(--muted); }
    .lline { font-size: 14.5px; color: var(--muted); line-height: 1.3; }
    .caret { color: var(--accent); font-size: 12px; }
    .full { padding: 2px 0 16px; }
    .top { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .plates { display: flex; gap: 6px; flex-wrap: wrap; }
    .jump { font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--accent); text-decoration: none; white-space: nowrap; padding: 6px 0; }
    .fig { margin-top: 8px; display: grid; }
    .axis, .row { display: grid; grid-template-columns: 76px 220px minmax(0, 1fr); column-gap: 14px; align-items: start; }
    .axis { font: 500 10px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--muted); padding-bottom: 4px; }
    .axis .track { display: flex; justify-content: space-between; background: none; height: auto; }
    .row { padding: 7px 0; border-top: 1px solid var(--rule); }
    .lname { font: 500 12px/20px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; }
    .row.none .lname { color: var(--faint); }
    .track { display: grid; grid-template-columns: 1fr 1fr; height: 20px; align-items: center; background: linear-gradient(var(--faint), var(--faint)) center / 1px 100% no-repeat; }
    .half { display: flex; align-items: center; min-width: 0; } .half.l { justify-content: flex-end; }
    .bar { display: block; height: 10px; min-width: 3px; }
    .bar.alike { background: var(--alike); border-radius: 0 4px 4px 0; margin-left: 1px; }
    .bar.apart { background: var(--apart); border-radius: 4px 0 0 4px; margin-right: 1px; }
    .bar.pale { opacity: .38; }
    .ltext { font-size: 15.5px; line-height: 20px; min-width: 0; }
    .nothing { color: var(--faint); }
    .fold { border: 0; background: none; padding: 0; text-align: left; cursor: pointer; font: inherit; line-height: inherit; color: var(--accent); }
    .fold span { color: var(--ink); }
    .fold .n { font: 500 11px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
    .from { display: block; font: 400 11px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
    .factors { list-style: none; margin: 4px 0 2px; padding: 0; display: grid; gap: 8px; }
    .factors li { display: grid; grid-template-columns: 10px minmax(0, 1fr) auto; gap: 8px; align-items: start; font-size: 15px; }
    .dot { width: 8px; height: 8px; border-radius: 50%; margin-top: 6px; background: var(--alike); } .dot.apart { background: var(--apart); }
    q { quotes: "“" "”"; font-style: italic; }
    .cite { color: var(--muted); font-size: 14px; white-space: nowrap; }
    .clips { display: flex; gap: 6px; }
    .clip { display: inline-flex; align-items: center; gap: 5px; min-height: 32px; padding: 2px 10px 2px 6px; border: 1px solid var(--rule); border-radius: 999px; background: none; color: var(--ink); font: 500 12px "Oswald", sans-serif; letter-spacing: .08em; cursor: pointer; }
    .clip.on { background: var(--ink); color: var(--bg); border-color: var(--ink); }
    .ab { margin-top: 12px; min-height: 40px; padding: 6px 16px; border: 0; border-radius: 999px; background: var(--ink); color: var(--bg); font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; cursor: pointer; }
    @container (max-width: 560px) {
      .lrow { grid-template-columns: 44px minmax(0, 1fr) 84px; }
      .lline { grid-column: 2 / -1; } .lrow .caret { display: none; }
      .crow { grid-template-columns: minmax(0, 1fr); gap: 0; padding-bottom: 8px; }
      .copen { grid-template-columns: 50px 36px minmax(0, 1fr) 12px; gap: 4px 10px; } .copen .caret { grid-column: 4; grid-row: 1; } .copen .lline { grid-column: 1 / -1; }
      .crow .clips { grid-column: 1; }
      .axis, .row { grid-template-columns: 64px minmax(0, 1fr); }
      .axis > span:last-child { display: none; }
      .ltext { grid-column: 1 / -1; padding-top: 4px; }
      .factors li { grid-template-columns: 10px minmax(0, 1fr); }
      .clips { grid-column: 2; }
    }
  `,
})
export class ConnectionComponent {
  private readonly player = inject(PlayerService);

  readonly c = input.required<V2Connection>();
  /** Where the listener stands: the record of the page, or the track (`<record>/<slug>`) for a pair of tracks. */
  readonly me = input.required<string>();
  readonly meTitle = input('');
  /** True in an Apart list: the row leads with what sets the two apart. */
  readonly apart = input(false);
  readonly records = input.required<Map<string, V2RecordLine>>();
  /** The figure alone, always open, with no row: "The measures" of a story card. */
  readonly bare = input(false);
  /** One line with its clips: a connection of one track, under the notes of the track. */
  readonly compact = input(false);

  readonly open = signal(false);
  /** The layer whose factors show. Until the listener picks one, a pair of tracks shows the layer that can be heard. */
  private readonly picked = signal<Layer | null | undefined>(undefined);
  readonly layer = computed<Layer | null>(() => { const p = this.picked(); return p === undefined ? this.best()?.layer ?? null : p; });
  pick(l: Layer | null): void { this.picked.set(l); }

  readonly rec = computed(() => (this.c().track ? recordOf(this.c().other) : this.c().other));
  readonly line = computed(() => this.records().get(this.rec()) ?? null);
  readonly title = computed(() => (this.c().track ? this.c().other_title || slugOf(this.c().other) : this.line()?.title || this.c().other));
  readonly href = computed(() => (this.c().track ? `#/v2/record/${this.rec()}/${slugOf(this.c().other)}` : `#/v2/record/${this.c().other}`));
  readonly rows = computed(() => figRows(this.c()));
  readonly said = computed(() => trackLine(this.c(), this.apart()));
  clipsFor(f: V2Factor): { a: V2Span; b: V2Span } | null { return clipsOf(f, this.me(), this.c().other); }
  readonly lead = computed(() => rowLead(this.c(), this.apart()));
  /** The strongest factor with two clips, for "Play A, then B". */
  readonly best = computed(() => (this.c().track ? [...this.c().factors].sort((a, b) => b.strength - a.strength).find((f) => f.clip_a && f.clip_b) ?? null : null));

  private readonly cache = new Map<FigRow, FactorView[]>();
  views(r: FigRow): FactorView[] {
    let v = this.cache.get(r);
    if (!v) {
      v = r.own ? r.factors.map((f) => ({ f, words: contrastWords(f), clips: this.c().track ? clipsOf(f, this.me(), this.c().other) : null })) : [];
      this.cache.set(r, v);
    }
    return v;
  }

  label(r: FigRow): string {
    if (!r.holds) return `${r.name}: nothing`;
    return `${r.name}: ${[r.alike ? `alike ${r.alike.toFixed(2)}` : '', r.apart ? `apart ${r.apart.toFixed(2)}` : ''].filter(Boolean).join(', ')}`;
  }

  /* ---------------- the two clips ---------------- */

  private key(f: V2Factor, side: 'a' | 'b'): string { return `conn:${f.id}:${this.me()}:${side}`; }
  on(f: V2Factor, side: 'a' | 'b'): boolean { return this.player.clip()?.key === this.key(f, side) && !this.player.paused(); }

  private req(f: V2Factor, side: 'a' | 'b'): PlayReq | null {
    const k = clipsOf(f, this.me(), this.c().other);
    if (!k) return null;
    const id = side === 'a' ? this.me() : this.c().other, span = k[side];
    const label = `${side.toUpperCase()} · ${side === 'a' ? this.meTitle() : this.title()}`;
    return { album: recordOf(id), track: slugOf(id), v2: true, clip: { key: this.key(f, side), start: span.start, end: span.end, label } };
  }

  play(f: V2Factor, side: 'a' | 'b'): void {
    if (this.player.clip()?.key === this.key(f, side)) { this.player.toggle(); return; }
    const r = this.req(f, side);
    if (r) void this.player.play(r);
  }

  both(f: V2Factor): void {
    const a = this.req(f, 'a'), b = this.req(f, 'b');
    if (a && b) void this.player.chain([a, b]);
  }
}
