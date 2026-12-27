// The eras at `#/v2/eras` and `#/v2/eras/<id>`, the second mode of Paths (trane-a122; docs/ux-map.md, "The eras").
// Marco: "record-based listening paths based on classic periodization (which we will need to problematize via the
// literature)". Every record has one home. The eras stand on one line of years, one row each: a bar over the years of
// the era, and under it one small box per record at its year, filled when the user marked the record. The bars overlap
// because the styles did. The order is the year. No bar fills up, and nothing says what comes next (principle 11).
// A click opens the era in its row (`era.ts`); one is open at a time, and its address names it (pre-brief q2 A). The row
// stays under the pointer when an era above it closes. On a narrow page there is no axis: a row shows its boxes in order.

import { Component, afterRenderEffect, computed, effect, inject, input, resource, signal, untracked } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { MarksService } from '../core/marks.service';
import { PlayerService } from '../core/player.service';
import { V2EraComponent } from './era';
import { eraCount, eraLine, eraRunKey, eraSpan } from './era-pure';
import { V2HeadComponent } from './head';
import { PathsModeComponent } from './paths-mode';
import { V2DataService } from './v2-data.service';
import type { V2Eras, V2RecordLine } from './types';

@Component({
  selector: 'app-v2-eras',
  imports: [PathsModeComponent, V2EraComponent, V2HeadComponent],
  template: `
    <div class="page">
      <app-v2-head here="paths"/>
      <div class="wide">
        <div class="headline">
          <h1>Paths</h1>
          <app-paths-mode here="eras"/>
          <p>Each record has one home, by its style. The bars overlap because the styles did. One small box is one record{{ marks.user() ? ', filled when you have listened to it' : '' }}.</p>
        </div>
        @if (data(); as d) {
          @if (unknown()) {<p class="none muted">No such era. Pick one on the line.</p>}
          <div class="chart" [style.--years]="line().years">
            <div class="axis" aria-hidden="true"><span></span><div class="ticks">@for (t of line().ticks; track t.year) {<span [style.left.%]="t.x">{{ t.year }}</span>}</div></div>
            @for (r of line().rows; track r.era.id) {
              <section [class.open]="r.era.id === id()">
                <a class="row" [id]="'era-' + r.era.id" [href]="r.era.id === id() ? '#/v2/eras' : '#/v2/eras/' + r.era.id" [attr.aria-expanded]="r.era.id === id()" (click)="hold($event, r.era.id)">
                  <span class="l"><h2>{{ r.era.name }}</h2><span class="num"><span class="yrs">{{ span(r.era) }} · </span>{{ count(r.era.records) }}</span></span>
                  <span class="lane" [style.--deep]="r.deep" aria-hidden="true">
                    @for (t of line().ticks; track t.year) {<i class="rule" [style.left.%]="t.x"></i>}
                    <i class="bar" [style.left.%]="r.left" [style.width.%]="r.width"></i>
                    <em class="num" [style.left.%]="r.flip ? null : r.left + r.width" [style.right.%]="r.flip ? 100 - r.left : null">{{ span(r.era) }}</em>
                    @for (b of r.boxes; track b.id) {<i class="box" [class.on]="marks.has('record', b.id)" [style.left.%]="b.x" [style.--row]="b.row" [title]="d.records.get(b.id)?.title + ' · ' + b.year"></i>}
                  </span>
                </a>
                @if (r.era.id === id()) {<app-v2-era [era]="r.era" [homes]="d.eras.records" [records]="d.records"/>}
              </section>
            }
          </div>
          @if (d.eras.unfiled.length; as n) {<p class="muted">{{ n }} {{ n === 1 ? 'record has' : 'records have' }} no era yet.</p>}
        } @else if (load.error() || load.hasValue()) {
          <p class="none muted">{{ load.error() ? 'The eras did not load' : 'The eras come with the next build of the data' }}</p>
        } @else {
          <p class="none muted caps">Loading…</p>
        }
      </div>
    </div>
  `,
  styles: `
    :host { display: block; }
    .page { min-width: 0; padding-bottom: 90px; container: eras / inline-size; }
    app-v2-head { padding: 16px 28px 12px; }
    .wide { max-width: 1640px; margin: 0 auto; padding: 0 28px; }
    .headline { display: flex; align-items: end; flex-wrap: wrap; gap: 14px 30px; margin: 28px 0 20px; }
    h1 { font: 600 92px/.95 "Oswald", sans-serif; letter-spacing: -.01em; text-transform: uppercase; margin: 0; }
    .headline p { margin: 0 0 6px; max-width: 54ch; flex: 1 1 340px; font-size: 17px; line-height: 1.4; color: var(--muted); }
    .none { padding: 40px 0; text-align: center; }

    .chart { --names: 330px; --box: 8px; border-block: 2px solid var(--ink); overflow-anchor: none; }
    .axis { position: sticky; top: var(--bar-h, 0px); z-index: 5; display: grid; grid-template-columns: var(--names) minmax(0, 1fr); background: var(--paper); border-bottom: 1px solid var(--ink); }
    /* The years stay in sight over the line, but not over the text of an open era. */
    .chart:has(.open) .axis { position: static; } .chart .open .row { scroll-margin-top: var(--bar-h, 0px); }
    .ticks { position: relative; height: 34px; }
    .ticks span { position: absolute; bottom: 5px; transform: translateX(-50%); font: 500 15px "Oswald", sans-serif; letter-spacing: .04em; }
    section + section { border-top: 1px solid var(--rule); } .axis + section { border-top: 0; }
    .row { display: grid; grid-template-columns: var(--names) minmax(0, 1fr); align-items: center; min-height: 78px; color: inherit; text-decoration: none; scroll-margin-top: calc(var(--bar-h, 0px) + 36px); }
    .l { padding: 9px 18px 8px 14px; }
    h2 { margin: 0; font: 600 20px/1.1 "Oswald", sans-serif; text-transform: uppercase; }
    .l > span { display: block; margin-top: 4px; font: 500 13px "Oswald", sans-serif; letter-spacing: .06em; color: var(--muted); } .yrs { display: none; }
    .lane { position: relative; display: block; align-self: stretch; min-height: calc(44px + var(--deep) * (var(--box) + 2px)); container-type: inline-size; }
    .rule { position: absolute; top: 0; bottom: 0; border-left: 1px solid var(--rule); }
    .bar { position: absolute; top: 14px; height: 16px; background: var(--cyan); box-shadow: inset 0 0 0 1.5px var(--ink); }
    .lane em { position: absolute; top: 14px; padding: 0 8px; font: 500 13px/16px "Oswald", sans-serif; letter-spacing: .04em; white-space: nowrap; }
    .box { --w: clamp(4px, calc(100cqi / var(--years) - 2px), var(--box)); position: absolute; top: calc(36px + var(--row) * (var(--box) + 2px)); width: var(--w); height: var(--box); margin-left: calc(var(--w) / -2); background: var(--paper); box-shadow: inset 0 0 0 1.5px var(--ink); }
    .box.on { background: var(--ink); }
    .open .row { background: color-mix(in srgb, var(--cyan) 18%, var(--paper)); box-shadow: inset 5px 0 0 0 var(--ink); }
    @media (hover: hover) { .row:hover { background: color-mix(in srgb, var(--cyan) 18%, var(--paper)); } }

    @container eras (max-width: 1399px) { .chart { --names: 270px; } h2 { font-size: 18px; } }
    /* No room for the axis: the years in words, and the boxes in a row. */
    @container eras (max-width: 1049px) {
      .axis, .rule, .bar, .lane em { display: none; }
      .chart { --box: 11px; }
      .row { display: block; padding: 12px 0 14px; min-height: 0; scroll-margin-top: calc(var(--bar-h, 0px) + 4px); }
      .open .row { box-shadow: -10px 0 0 0 color-mix(in srgb, var(--cyan) 18%, var(--paper)), 10px 0 0 0 color-mix(in srgb, var(--cyan) 18%, var(--paper)), -14px 0 0 0 var(--ink); }
      .l { display: block; padding: 0; } .yrs { display: inline; }
      .lane { display: flex; flex-wrap: wrap; gap: 4px; min-height: 0; margin-top: 9px; }
      .box { position: static; width: var(--box); margin: 0; }
    }
    @container eras (max-width: 719px) {
      app-v2-head { padding: 12px 16px 10px; }
      .wide { padding: 0 16px; } .headline { margin: 20px 0 16px; } h1 { font-size: 60px; } .headline p { font-size: 16px; }
    }
  `,
  host: { '(document:keydown)': 'onKey($event)' },
})
export class V2ErasComponent {
  private readonly v2 = inject(V2DataService);
  private readonly title = inject(Title);
  private readonly player = inject(PlayerService);
  readonly marks = inject(MarksService);

  /** The URL: the open era. */
  readonly id = input<string>();

  readonly load = resource({
    params: () => this.v2.epoch(),
    loader: async () => {
      const [eras, records] = await Promise.all([this.v2.eras(), this.v2.records()]);
      return eras && { eras, records: new Map<string, V2RecordLine>(records.map((r) => [r.id, r])) };
    },
  });
  /** The last list stays in sight while a new bundle loads. */
  readonly data = signal<{ eras: V2Eras; records: Map<string, V2RecordLine> } | null>(null);
  readonly line = computed(() => { const d = this.data(); return eraLine(d?.eras.eras ?? [], (r) => d?.records.get(r)?.year ?? null); });
  private readonly open = computed(() => this.data()?.eras.eras.find((e) => e.id === this.id()) ?? null);
  readonly unknown = computed(() => !!this.id() && !this.open());

  readonly span = eraSpan;
  count(records: string[]): string { return eraCount(records.length, this.marks.user() ? records.filter((r) => this.marks.has('record', r)).length : null); }

  /** The row that the user clicked, and where it stood in the window. */
  private held: { id: string; top: number } | null = null;
  /** False until the page showed its first state: a link to an era lands on it. */
  private entered = false;

  constructor() {
    effect(() => { if (this.load.hasValue() && this.load.value()) this.data.set(this.load.value()!); });
    effect(() => { const e = this.open(); this.title.setTitle(`${e ? `${e.name} · ` : ''}Eras · Trane`); });
    afterRenderEffect(() => {
      this.id();
      if (!this.data()) return;
      untracked(() => {
        const held = this.held, first = !this.entered;
        this.held = null;
        this.entered = true;
        if (held) window.scrollBy({ top: (row(held.id)?.getBoundingClientRect().top ?? held.top) - held.top, behavior: 'instant' });
        else if (first && this.open()) row(this.open()!.id)?.scrollIntoView({ block: 'start', behavior: 'instant' });
        else if (first) window.scrollTo({ top: 0, behavior: 'instant' });
      });
    });
  }

  hold(e: MouseEvent, id: string): void {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    this.held = { id, top: (e.currentTarget as HTMLElement).getBoundingClientRect().top };
  }

  /** Space plays or pauses the player while it runs a dispute of the open era. */
  onKey(e: KeyboardEvent): void {
    const era = this.open();
    if (e.code !== 'Space' || e.target !== document.body || !era) return;
    if (!era.text?.disputes.some((_, n) => eraRunKey(era.id, n) === this.player.run()?.key)) return;
    e.preventDefault();
    this.player.toggle();
  }
}

const row = (id: string): HTMLElement | null => document.getElementById(`era-${id}`);
