// The sheet of the board (trane-a109; docs/ux-map.md, "The home screen"): the one place for the record in focus.
// Marco: "The details of the record are ugli and open at random." It never opens anywhere else: at the right of a wide
// window, from the bottom on a phone. It holds the cover, the title, "Play the featured track", "Open the record", and
// the connections of the record as the bundle gives them: five alike and two apart at most, the strongest first, each
// with the line it shows first (`leadLine`). The curated lists arrive with trane-a113.
// A pointer on a connection lights its line on the board. A click shows the two records together; a second click on
// the same row puts the other record in focus.
// On a phone the sheet rises in two steps: first the head and the two actions, so the board stays in sight; a tap on
// "Connections" opens it higher.

import { Component, ElementRef, afterRenderEffect, computed, effect, inject, input, output, resource, signal, untracked } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { CoverDirective } from '../shared/cover';
import { InlinePipe } from '../shared/md';
import { DuoDirective } from './duo';
import { groups, leadLine, slugOf } from './pure';
import { V2DataService } from './v2-data.service';
import type { V2Connection, V2RecordLine } from './types';

/** The sheet lists this many connections alike and apart: the caps of the curator (trane-a108). */
const ALIKE = 5, APART = 2;

@Component({
  selector: 'app-board-sheet',
  imports: [CoverDirective, DuoDirective, InlinePipe],
  template: `
    @if (rec(); as r) {
      <button type="button" class="x" (click)="close.emit()">Close ✕</button>
      <div class="hero">
        <span class="cov" [appDuo]="true"><img [appCover]="r.id" [size]="190" alt=""></span>
        <div><h2>{{ r.title }}</h2><div class="who">{{ r.artist }}</div>
          <div class="meta">{{ r.year }}@if (r.label) { · {{ r.label }}} · {{ r.tracks }} {{ r.tracks === 1 ? 'track' : 'tracks' }}</div></div>
      </div>
      <div class="act">
        @if (r.featured) {<button type="button" [class.on]="playing()" (click)="play()">{{ playing() ? '❚❚' : '▶' }} &nbsp;<span class="long">{{ playing() ? 'Pause the featured track' : 'Play the featured track' }}</span><span class="short">Featured track</span></button>}
        <a class="go" [href]="'#/v2/record/' + r.id">Open the record →</a>
      </div>
      @if (lists(); as l) {
        <button type="button" class="grip" [attr.aria-expanded]="full()" (click)="full.set(!full())"><span>Connections</span><em>{{ l.alike.length }} alike · {{ l.apart.length }} apart &nbsp;{{ full() ? '▾' : '▴' }}</em></button>
        <section>
          <h3><span class="plate">Alike</span><em>{{ l.alike.length }} of {{ l.alikeAll }}</em></h3>
          @for (c of l.alike; track c.other) {
            <button type="button" class="con live" (pointerenter)="hot.emit(c.other)" (pointerleave)="hot.emit(null)" (click)="tap(c.other)">
              <span class="cov" appDuo><img [appCover]="c.other" [size]="62" alt="" loading="lazy"></span>
              <span><b>{{ c.title }}</b><span class="a">{{ c.artist }} · <span class="num">{{ c.year }}</span></span><span class="p" [innerHTML]="c.line | inline"></span></span>
            </button>
          } @empty {<div class="cut">None yet.</div>}
          @if (l.alikeAll > l.alike.length) {<a class="cut" [href]="'#/v2/record/' + r.id">{{ l.alikeAll - l.alike.length }} more on the page of the record →</a>}
        </section>
        <section>
          <h3><span class="plate ink">Apart</span><em>{{ l.apart.length }} of {{ l.apartAll }}</em></h3>
          @for (c of l.apart; track c.other) {
            <button type="button" class="con live" (pointerenter)="hot.emit(c.other)" (pointerleave)="hot.emit(null)" (click)="tap(c.other)">
              <span class="cov" appDuo><img [appCover]="c.other" [size]="62" alt="" loading="lazy"></span>
              <span><b>{{ c.title }}</b><span class="a">{{ c.artist }} · <span class="num">{{ c.year }}</span></span><span class="p" [innerHTML]="c.line | inline"></span></span>
            </button>
          } @empty {<div class="cut">None yet.</div>}
          @if (l.apartAll > l.apart.length) {<a class="cut" [href]="'#/v2/record/' + r.id">{{ l.apartAll - l.apart.length }} more on the page of the record →</a>}
        </section>
        @if (l.same) {<section><a class="cut" [href]="'#/v2/record/' + r.id">{{ l.same }} more by {{ r.artist }} →</a></section>}
      }
    }
  `,
  styles: `
    :host { position: fixed; right: 0; top: var(--board-top, 132px); bottom: 0; width: 460px; z-index: 30; background: var(--card); border-left: 2px solid var(--ink); transform: translateX(102%); transition: transform .45s cubic-bezier(.22, .8, .24, 1); overflow-y: auto; overscroll-behavior: contain; visibility: hidden; }
    :host(.open) { transform: none; visibility: visible; }
    .x { position: absolute; right: 14px; top: 12px; z-index: 2; border: 0; background: none; cursor: pointer; color: var(--on-cyan); font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; }
    .hero { display: grid; grid-template-columns: 190px 1fr; gap: 18px; padding: 22px 22px 18px; background: var(--cyan); color: var(--on-cyan); align-items: end; }
    .hero .cov { width: 190px; height: 190px; box-shadow: 0 0 0 2px var(--ink); }
    h2 { font: 600 34px/.98 "Oswald", sans-serif; letter-spacing: .01em; text-transform: uppercase; margin: 0; overflow-wrap: anywhere; }
    .who { font-size: 18px; margin-top: 8px; }
    .meta { font: 400 12px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; margin-top: 4px; }
    .act { display: flex; border-bottom: 2px solid var(--ink); }
    .act > * { flex: 1 1 auto; padding: 13px 22px 11px; border: 0; background: none; color: var(--ink); cursor: pointer; text-align: left; text-decoration: none; white-space: nowrap; font: 400 13px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
    .act .on { background: var(--cyan); color: var(--on-cyan); }
    .act .go { background: var(--ink); color: var(--paper); text-align: right; }
    .short, .grip { display: none; }
    section { padding: 16px 22px 4px; }
    h3 { font: 500 13px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; display: flex; gap: 10px; align-items: baseline; margin: 0 0 8px; }
    h3 em { font-style: normal; color: var(--muted); letter-spacing: .08em; }
    .con { display: grid; grid-template-columns: 62px 1fr; gap: 12px; width: 100%; padding: 9px 0; border: 0; border-top: 1px solid var(--rule); background: none; color: inherit; cursor: pointer; text-align: left; font: inherit; }
    .con .cov { width: 62px; height: 62px; }
    .con b { font: 600 16px/1.1 "Oswald", sans-serif; letter-spacing: .02em; text-transform: uppercase; display: block; }
    .con .a { font-size: 13.5px; color: var(--muted); display: block; }
    .con .p { display: block; margin: 3px 0 0; font-size: 14.5px; line-height: 1.32; }
    @media (hover: hover) { .con:hover b { color: var(--cyan-deep); } }
    .con:focus-visible b { color: var(--cyan-deep); }
    .cut { display: block; font-size: 13px; color: var(--muted); border-top: 1px solid var(--rule); padding: 8px 0 12px; text-decoration: none; }
    /* A phone: the sheet rises from the bottom, in two steps. */
    @media (max-width: 720px) {
      :host { left: 0; top: auto; width: auto; max-height: 74dvh; border-left: 0; border-top: 2px solid var(--ink); transform: translateY(102%); }
      .x { top: 8px; right: 10px; }
      .hero { grid-template-columns: 84px 1fr; gap: 14px; padding: 14px 14px 12px; align-items: center; }
      .hero .cov { width: 84px; height: 84px; }
      h2 { font-size: 22px; padding-right: 64px; } .who { font-size: 15px; margin-top: 4px; } .meta { font-size: 11px; }
      .act > * { padding: 13px 14px 11px; font-size: 12px; letter-spacing: .1em; }
      .long { display: none; } .short { display: inline; }
      .grip { display: flex; width: 100%; justify-content: space-between; align-items: baseline; padding: 11px 14px 10px; border: 0; border-bottom: 1px solid var(--rule); background: none; color: var(--ink); cursor: pointer; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
      .grip em { font-style: normal; color: var(--muted); }
      :host(:not(.full)) section { display: none; }
      section { padding: 12px 14px 4px; }
    }
    @media (prefers-reduced-motion: reduce) { :host { transition: none; } }
  `,
  host: { role: 'complementary', 'aria-label': 'The record in focus', '[class.open]': '!!rec()', '[class.full]': 'full()' },
})
export class BoardSheetComponent {
  private readonly v2 = inject(V2DataService);
  private readonly player = inject(PlayerService);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  /** The record in focus. Null: the sheet is away. */
  readonly rec = input<V2RecordLine | null>(null);
  readonly records = input.required<V2RecordLine[]>();
  readonly close = output<void>();
  /** A connection under the pointer: the board lights its line. Null: the pointer left. */
  readonly hot = output<string | null>();
  /** Show the record in focus and this one together on the board. */
  readonly both = output<string>();
  /** Put this record in focus. */
  readonly pick = output<string>();
  /** The height of the sheet in its first step, in px: on a phone the board keeps clear of it. */
  readonly peek = output<number>();

  /** A phone: the sheet stands in its second step, with the connections. */
  readonly full = signal(false);

  private readonly byId = computed(() => new Map(this.records().map((r) => [r.id, r])));
  private readonly conns = resource({
    params: () => ({ id: this.rec()?.id ?? null, epoch: this.v2.epoch() }),
    loader: ({ params }) => (params.id ? this.v2.connections(params.id).catch(() => null) : Promise.resolve(null)),
  });

  readonly lists = computed(() => {
    const me = this.rec(), file = this.conns.hasValue() ? this.conns.value() : null;
    if (!me || !file || file.record !== me.id) return null;
    const g = groups(file.records), by = this.byId();
    const row = (apart: boolean) => (c: V2Connection) => {
      const o = by.get(c.other);
      return o ? [{ other: o.id, title: o.title, artist: o.artist, year: o.year, line: leadLine(c, apart) }] : [];
    };
    return {
      alike: g.alike.slice(0, ALIKE).flatMap(row(false)), alikeAll: g.alike.length,
      apart: g.apart.slice(0, APART).flatMap(row(true)), apartAll: g.apart.length,
      same: g.same.length,
    };
  });

  private readonly track = computed(() => { const f = this.rec()?.featured; return f ? slugOf(f) : null; });
  readonly playing = computed(() => !!this.rec() && !!this.track() && this.player.isLoaded(this.rec()!.id, this.track()!) && !this.player.paused() && !this.player.clip());

  private last: string | null = null;

  constructor() {
    // A new record in focus: the sheet goes back to its first step, at its top.
    effect(() => { this.rec()?.id; untracked(() => { this.full.set(false); this.last = null; this.host.nativeElement.scrollTop = 0; }); });
    // The height of the first step, after each render that can change it.
    afterRenderEffect(() => {
      const open = !!this.rec(); this.lists();
      if (this.full()) return;
      this.peek.emit(open ? this.host.nativeElement.offsetHeight : 0);
    });
  }

  play(): void {
    const r = this.rec(), t = this.track();
    if (!r || !t) return;
    if (this.player.isLoaded(r.id, t) && !this.player.clip()) { this.player.toggle(); return; }
    void this.player.play({ album: r.id, track: t, at: this.player.savedPos(r.id, t), v2: true });
  }

  /** The first click shows the two records together; a second click on the same row puts the other in focus. */
  tap(other: string): void {
    if (this.last === other) { this.pick.emit(other); return; }
    this.last = other;
    this.full.set(false);
    this.both.emit(other);
  }
}
