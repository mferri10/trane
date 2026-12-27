// The sheet of the board (trane-a109; docs/ux-map.md, "The home screen"): the one place for the record in focus.
// Marco: "The details of the record are ugli and open at random." It never opens anywhere else: at the right of a wide
// window, from the bottom on a phone. It holds the cover, the title, "Featured track", "Listened", "Open the record", and
// the curated lists of the record (trane-a113): five alike and two apart at most, in the curator's order. A row leads
// with the head of the story (`rowLead`); a connection that stands on memory alone wears a plate that says so.
// A pointer on a connection lights its line on the board. A click shows the two records together; a second click on
// the same row puts the other record in focus.
// A row is two controls side by side: the connection, and the circle that marks its record as listened (trane-a119).
// On a phone the sheet rises in two steps: first the head and the two actions, so the board stays in sight; a tap on
// "Connections" opens it higher.

import { Component, ElementRef, afterRenderEffect, computed, effect, inject, input, output, resource, signal, untracked } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { ListenedComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { InlinePipe } from '../shared/md';
import { DuoDirective } from './duo';
import { HeardDirective } from './heard';
import { recordLists, rowLead, slugOf } from './pure';
import { V2DataService } from './v2-data.service';
import type { V2Connection, V2RecordLine } from './types';

@Component({
  selector: 'app-board-sheet',
  imports: [CoverDirective, DuoDirective, HeardDirective, InlinePipe, ListenedComponent],
  template: `
    @if (rec(); as r) {
      <button type="button" class="x" (click)="close.emit()">Close ✕</button>
      <div class="hero">
        <span class="cov" [appDuo]="true" [appHeard]="r.id"><img [appCover]="r.id" [size]="190" alt=""></span>
        <div><h2>{{ r.title }}</h2><div class="who">{{ r.artist }}</div>
          <div class="meta">{{ r.year }}@if (r.label) { · {{ r.label }}} · {{ r.tracks }} {{ r.tracks === 1 ? 'track' : 'tracks' }}</div></div>
      </div>
      <div class="act">
        @if (r.featured) {<button type="button" [class.on]="playing()" [attr.aria-label]="playing() ? 'Pause the featured track' : 'Play the featured track'" (click)="play()">{{ playing() ? '❚❚' : '▶' }} &nbsp;Featured track</button>}
        <app-listened kind="record" [id]="r.id" look="cell"/>
        <a class="go" [href]="'#/v2/record/' + r.id">Open the record →</a>
      </div>
      @if (lists(); as l) {
        <button type="button" class="grip" [attr.aria-expanded]="full()" (click)="full.set(!full())"><span>Connections</span><em>{{ l.alike.length }} alike · {{ l.apart.length }} apart &nbsp;{{ full() ? '▾' : '▴' }}</em></button>
        <section>
          <h3><span class="plate">Alike</span><em>{{ l.alike.length }}</em></h3>
          @for (c of l.alike; track c.other) {
            <div class="con" (pointerenter)="hot.emit(c.other)" (pointerleave)="hot.emit(null)">
              <button type="button" class="to live" (click)="tap(c.other)">
              <span class="cov" appDuo [appHeard]="c.other"><img [appCover]="c.other" [size]="62" alt="" loading="lazy"></span>
              <span><span class="p" [innerHTML]="c.line | inline"></span><b>{{ c.title }}</b><span class="a">{{ c.artist }} · <span class="num">{{ c.year }}</span></span>@if (c.memory) {<span class="plate plain">Proposed from memory</span>}</span>
              </button>
              <app-listened kind="record" [id]="c.other" look="ring" [name]="c.title"/>
            </div>
          } @empty {<div class="cut">None yet.</div>}
        </section>
        <section>
          <h3><span class="plate ink">Apart</span><em>{{ l.apart.length }}</em></h3>
          @for (c of l.apart; track c.other) {
            <div class="con" (pointerenter)="hot.emit(c.other)" (pointerleave)="hot.emit(null)">
              <button type="button" class="to live" (click)="tap(c.other)">
              <span class="cov" appDuo [appHeard]="c.other"><img [appCover]="c.other" [size]="62" alt="" loading="lazy"></span>
              <span><span class="p" [innerHTML]="c.line | inline"></span><b>{{ c.title }}</b><span class="a">{{ c.artist }} · <span class="num">{{ c.year }}</span></span>@if (c.memory) {<span class="plate plain">Proposed from memory</span>}</span>
              </button>
              <app-listened kind="record" [id]="c.other" look="ring" [name]="c.title"/>
            </div>
          } @empty {<div class="cut">None yet.</div>}
        </section>
        @if (l.same || l.also) {<section>
          @if (l.same) {<a class="cut" [href]="'#/v2/record/' + r.id">{{ l.same }} more by {{ r.artist }} →</a>}
          @if (l.also) {<a class="cut" [href]="'#/v2/record/' + r.id">{{ l.also }} also computed, on the page of the record →</a>}
        </section>}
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
    .act > * { flex: 1 1 auto; padding: 13px 16px 11px; border: 0; background: none; color: var(--ink); cursor: pointer; text-align: left; text-decoration: none; white-space: nowrap; font: 400 13px "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; }
    .act .on { background: var(--cyan); color: var(--on-cyan); }
    .act .go { background: var(--ink); color: var(--paper); text-align: right; border-left: 1.5px solid var(--paper); }
    .grip { display: none; }
    section { padding: 16px 22px 4px; }
    h3 { font: 500 13px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; display: flex; gap: 10px; align-items: baseline; margin: 0 0 8px; }
    h3 em { font-style: normal; color: var(--muted); letter-spacing: .08em; }
    .con { display: flex; align-items: center; gap: 6px; border-top: 1px solid var(--rule); }
    .to { flex: 1; min-width: 0; display: grid; grid-template-columns: 62px 1fr; gap: 12px; padding: 9px 0; border: 0; background: none; color: inherit; cursor: pointer; text-align: left; font: inherit; }
    .con .cov { width: 62px; height: 62px; }
    .con b { font: 600 16px/1.1 "Oswald", sans-serif; letter-spacing: .02em; text-transform: uppercase; display: block; }
    .con .a { font-size: 13.5px; color: var(--muted); display: block; }
    .con .p { display: block; margin: 3px 0 0; font-size: 15.5px; line-height: 1.3; }
    .con .plate { margin-top: 5px; }
    @media (hover: hover) { .to:hover b { color: var(--cyan-deep); } }
    .to:focus-visible b { color: var(--cyan-deep); }
    .cut { display: block; font-size: 13px; color: var(--muted); border-top: 1px solid var(--rule); padding: 8px 0 12px; text-decoration: none; }
    /* A phone: the sheet rises from the bottom, in two steps. */
    @media (max-width: 720px) {
      :host { left: 0; top: auto; width: auto; max-height: 74dvh; border-left: 0; border-top: 2px solid var(--ink); transform: translateY(102%); }
      .x { top: 8px; right: 10px; }
      .hero { grid-template-columns: 84px 1fr; gap: 14px; padding: 14px 14px 12px; align-items: center; }
      .hero .cov { width: 84px; height: 84px; }
      h2 { font-size: 22px; padding-right: 64px; } .who { font-size: 15px; margin-top: 4px; } .meta { font-size: 11px; }
      .act > * { padding: 13px 10px 11px 14px; font-size: 12px; }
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
    const g = recordLists(file.records), by = this.byId();
    const row = (apart: boolean) => (c: V2Connection) => {
      const o = by.get(c.other);
      return o ? [{ other: o.id, title: o.title, artist: o.artist, year: o.year, line: rowLead(c, apart), memory: c.curated?.basis === 'memory' }] : [];
    };
    return { alike: g.alike.flatMap(row(false)), apart: g.apart.flatMap(row(true)), same: g.same.length, also: g.also.length };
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
