// An open era, inside its row at `#/v2/eras/<id>` (trane-a122; docs/ux-map.md, "The eras"). In this order: the usual
// story, the disputes, the records.
// A dispute is a question, its prose, and beside it "Hear it": the tracks that test the question by ear. They play whole,
// as one run of the player: after the first the second starts, then the music stops. The longer passages stand behind
// one control, with the words that the prose lifts from them marked.
// The mark of memory (`.mem`, global) is always in sight, with one line of legend. An era with no text shows its records.

import { NgTemplateOutlet } from '@angular/common';
import { Component, computed, inject, input, resource, signal } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { ListenedComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { InlinePipe } from '../shared/md';
import { DuoDirective } from './duo';
import { alsoLine, eraRunKey, hearItems, passagesOf } from './era-pure';
import { HeardDirective } from './heard';
import { recordOf } from './pure';
import { V2DataService } from './v2-data.service';
import type { V2Era, V2EraHome, V2RecordLine } from './types';

@Component({
  selector: 'app-v2-era',
  imports: [CoverDirective, DuoDirective, HeardDirective, IconComponent, InlinePipe, ListenedComponent, NgTemplateOutlet],
  template: `
    <ng-template #prose let-of>@for (s of of; track $index) {<span [class.mem]="s.memory" [innerHTML]="s.text | inline"></span>{{ ' ' }}}</ng-template>
    @if (era().text; as t) {
      <div class="story">
        <p><ng-container [ngTemplateOutlet]="prose" [ngTemplateOutletContext]="{ $implicit: t.story }"/></p>
        <p><ng-container [ngTemplateOutlet]="prose" [ngTemplateOutletContext]="{ $implicit: t.turn }"/></p>
        @if (memory()) {<p class="key"><span class="mem">Dotted</span>: from the model’s memory, with no stored source behind it.</p>}
      </div>
      @for (d of disputes(); track $index; let n = $index) {
        <article>
          <h3>{{ d.question }}</h3>
          <div class="said">
            <p><ng-container [ngTemplateOutlet]="prose" [ngTemplateOutletContext]="{ $implicit: d.sentences }"/></p>
            @if (d.count) {
              <details>
                <summary>{{ d.count === 1 ? 'Read the passage' : 'Read the ' + d.count + ' passages' }}</summary>
                @for (p of d.places; track $index) {
                  <figure>
                    <figcaption>@if (p.href) {<a [href]="p.href" target="_blank" rel="noopener" [innerHTML]="p.cite | inline"></a>} @else {<span [innerHTML]="p.cite | inline"></span>}</figcaption>
                    @for (w of p.words; track $index) {<blockquote>@for (x of w; track $index) {@if (x.on) {<mark>{{ x.text }}</mark>} @else {{{ x.text }}}}</blockquote>}
                  </figure>
                }
              </details>
            }
          </div>
          @if (d.hear; as h) {
            <aside aria-label="Hear it">
              <span class="lab">Hear it</span>
              <div class="tracks">
                @for (tr of h.tracks; track tr; let i = $index) {
                  <div class="tr">
                    <button type="button" [class.on]="playing(n, i)" [attr.aria-label]="(playing(n, i) ? 'Pause ' : 'Play ') + name(tr)" (click)="play(n, i)">
                      <span class="cov" [appDuo]="true" [appHeard]="rec(tr)"><img [appCover]="rec(tr)" [size]="116" alt="" loading="lazy"></span>
                      <i class="go" aria-hidden="true"><app-icon [name]="playing(n, i) ? 'pause' : 'play'"/></i>
                    </button>
                    <a [href]="'#/v2/record/' + tr">{{ name(tr) }}</a>
                    <span class="by">{{ records().get(rec(tr))?.artist }}</span>
                  </div>
                }
              </div>
              <h4>{{ h.head }}</h4>
              <p>{{ h.text }}</p>
            </aside>
          }
        </article>
      }
    }
    <h3 class="recs">The records</h3>
    <ul>
      @for (r of rows(); track r.id) {
        <li>
          <a class="to" [href]="'#/v2/record/' + r.id">
            <span class="cov" [appDuo]="true" [appHeard]="r.id" #h="appHeard"><img [appCover]="r.id" [size]="72" [alt]="h.on() ? 'Listened.' : ''" loading="lazy"></span>
            <span><b>{{ r.title }}</b><span class="by">{{ r.artist }}, <span class="num">{{ r.year }}</span></span>@if (r.also) {<span class="also">{{ r.also }}</span>}</span>
          </a>
          <app-listened kind="record" [id]="r.id" look="ring" [name]="r.title"/>
          @if (r.reason) {
            <div class="why">
              <button type="button" [attr.aria-expanded]="why().has(r.id)" [attr.aria-label]="'Why ' + r.title + ' is here'" (click)="ask(r.id)">{{ why().has(r.id) ? '−' : '+' }} Why here</button>
              @if (why().has(r.id)) {<p [title]="r.memory ? 'From the model’s memory, with no stored source behind it' : ''"><span [class.mem]="r.memory" [innerHTML]="r.reason | inline"></span></p>}
            </div>
          }
        </li>
      }
    </ul>
    @if (!era().text && memory()) {<p class="key"><span class="mem">Dotted</span>: from the model’s memory, with no stored source behind it.</p>}
  `,
  styles: `
    :host { display: block; padding: 20px 14px 44px; }
    .story { font-size: 19px; line-height: 1.55; max-width: 66ch; } .story p { margin: 0 0 .7em; }
    .key { font-size: 14px; line-height: 1.4; color: var(--muted); } .story .key { font-size: 14px; margin-bottom: 20px; }
    article { display: grid; grid-template-columns: minmax(0, 66ch) minmax(270px, 1fr); gap: 10px 56px; padding: 24px 0 22px; border-top: 1px solid var(--rule); }
    h3 { grid-column: 1 / -1; margin: 0; font: 600 25px/1.1 "Oswald", sans-serif; text-transform: uppercase; text-wrap: balance; }
    .said { font-size: 18.5px; line-height: 1.55; } .said > p { margin: 0 0 6px; }
    summary { display: inline-flex; align-items: center; gap: 9px; min-height: 44px; cursor: pointer; color: var(--accent); font: 500 13px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; }
    summary::-webkit-details-marker { display: none; } summary::before { content: '+'; width: 11px; font-size: 18px; } [open] > summary::before { content: '−'; }
    figure { margin: 4px 0 18px; padding-left: 20px; font-size: 16.5px; line-height: 1.48; }
    figcaption { font-size: 14.5px; line-height: 1.35; color: var(--muted); margin-bottom: 4px; } figcaption a { color: inherit; text-underline-offset: 3px; }
    blockquote { margin: 0 0 8px; padding-left: 14px; border-left: 3px solid var(--rule); } mark { background: var(--cyan-wash); color: inherit; box-shadow: 0 0 0 2px var(--cyan-wash); }
    .lab { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--muted); }
    .tracks { display: flex; flex-wrap: wrap; gap: 14px 18px; margin: 8px 0 14px; }
    .tr { width: 116px; font-size: 14.5px; line-height: 1.25; }
    .tr button { position: relative; display: block; width: 116px; height: 116px; padding: 0; border: 0; background: none; cursor: pointer; }
    .cov { box-shadow: 0 0 0 1.5px var(--ink); } .tr .cov { width: 116px; height: 116px; }
    .go { position: absolute; left: 0; bottom: 0; width: 40px; height: 40px; display: grid; place-items: center; background: var(--ink); color: var(--paper); } .go app-icon { display: block; width: 18px; height: 18px; }
    .on .go { background: var(--cyan); color: var(--on-cyan); }
    .tr a { display: block; margin-top: 8px; color: inherit; font: 600 15px/1.15 "Oswald", sans-serif; text-transform: uppercase; text-decoration: none; overflow-wrap: anywhere; }
    .by { display: block; margin-top: 2px; color: var(--muted); }
    h4 { margin: 0 0 4px; font: 600 16px/1.2 "Oswald", sans-serif; text-transform: uppercase; } aside p { margin: 0; font-size: 16.5px; line-height: 1.42; max-width: 48ch; }
    .recs { border-top: 2px solid var(--ink); padding: 18px 0 12px; font-size: 20px; }
    ul { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 350px), 1fr)); gap: 0 36px; }
    li { display: grid; grid-template-columns: minmax(0, 1fr) 44px; align-content: start; align-items: center; column-gap: 8px; border-top: 1px solid var(--rule); padding: 12px 0 4px; }
    .to { display: grid; grid-template-columns: 72px minmax(0, 1fr); gap: 16px; align-items: center; color: inherit; text-decoration: none; font-size: 15.5px; line-height: 1.3; }
    .to .cov { width: 72px; height: 72px; } .to b { display: block; font: 600 17px/1.12 "Oswald", sans-serif; text-transform: uppercase; overflow-wrap: anywhere; }
    .also { display: block; margin-top: 3px; color: var(--accent); }
    .why { grid-column: 1 / -1; padding-left: 88px; }
    .why button { min-height: 36px; padding: 0; border: 0; background: none; color: var(--accent); cursor: pointer; font: 500 12px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; }
    .why p { margin: 0 0 10px; font-size: 15.5px; line-height: 1.4; }
    @media (hover: hover) { .tr a:hover, .to:hover b { color: var(--accent); } .tr button:not(.on):hover .go { background: var(--cyan-deep); } }
    @container eras (max-width: 1049px) { article { grid-template-columns: minmax(0, 66ch); } aside { padding-top: 6px; } }
    @container eras (max-width: 719px) {
      :host { padding: 4px 0 32px; } .story { font-size: 18px; } .said { font-size: 17.5px; } h3 { font-size: 22px; } figure { padding-left: 0; }
      .why button { min-height: 44px; }
    }
  `,
})
export class V2EraComponent {
  private readonly v2 = inject(V2DataService);
  readonly player = inject(PlayerService);

  readonly era = input.required<V2Era>();
  readonly homes = input.required<Record<string, V2EraHome>>();
  readonly records = input.required<Map<string, V2RecordLine>>();

  readonly rec = recordOf;
  /** A dispute as the page shows it; "Hear it" keeps only the tracks whose record the bundle holds. */
  readonly disputes = computed(() => (this.era().text?.disputes ?? []).map((d) => {
    const tracks = d.hear?.tracks.filter((t) => this.records().has(recordOf(t))) ?? [];
    return { question: d.question, sentences: d.sentences, count: d.passages.length, places: passagesOf(d), hear: d.hear && tracks.length ? { ...d.hear, tracks } : null };
  }));
  readonly rows = computed(() => this.era().records.flatMap((id) => {
    const r = this.records().get(id), h = this.homes()[id];
    return r ? [{ id, title: r.title, artist: r.artist, year: r.year, reason: h?.reason ?? '', memory: !!h?.memory, also: alsoLine(h?.also ?? []) }] : [];
  }));
  /** Something on the page stands on memory: the legend shows. */
  readonly memory = computed(() => {
    const t = this.era().text;
    return [...(t?.story ?? []), ...(t?.turn ?? []), ...(t?.disputes ?? []).flatMap((d) => d.sentences)].some((s) => s.memory) || this.rows().some((r) => r.memory);
  });

  readonly why = signal<ReadonlySet<string>>(new Set());
  ask(id: string): void { this.why.update((w) => { const n = new Set(w); if (!n.delete(id)) n.add(id); return n; }); }

  /** The titles of the tracks to hear, from the files of their records. */
  private readonly titles = resource({
    params: () => [...new Set(this.disputes().flatMap((d) => d.hear?.tracks ?? []).map(recordOf))],
    loader: async ({ params }) => {
      const files = await Promise.all(params.map((r) => this.v2.record(r).catch(() => null)));
      return new Map(files.flatMap((f) => f?.tracks.map((t) => [t.id, t.title] as [string, string]) ?? []));
    },
  });
  name(track: string): string { return (this.titles.hasValue() ? this.titles.value().get(track) : null) ?? track.slice(track.indexOf('/') + 1).replace(/-/g, ' '); }

  /* ---------------- hear it ---------------- */

  private on(n: number, i: number): boolean { const r = this.player.run(); return r?.key === eraRunKey(this.era().id, n) && r.at === i; }
  playing(n: number, i: number): boolean { return this.on(n, i) && !this.player.paused(); }
  play(n: number, i: number): void {
    if (this.on(n, i)) { this.player.toggle(); return; }
    const e = this.era(), d = this.disputes()[n];
    this.player.playRun({ key: eraRunKey(e.id, n), what: 'Era', label: `${e.name}: ${d.question}`, href: `#/v2/eras/${e.id}`, items: hearItems(d.hear!.tracks) }, i);
  }
}
