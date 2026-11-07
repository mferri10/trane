// One stop as a block of the page (docs/ux-map.md, "The block"). It reads top to bottom: the years and the user's
// "Listened" toggle for the stop (trane-a76); the question and its two
// clips; "The two records", the relation, right under them (trane-a67); the classic card and the cousin card as two
// columns (one on a narrow column), the gap line under both; "Also hear"; the further answers as small cards; "What
// was written", the stop's essay, folded (trane-a68: it was a pane); the "Also asked" chips; "Heard before", each a
// return that scrolls the page up to the earlier block (op3 A); "On threads", each a link to the Threads tab at that
// thread; "Find more" and the sources, both folded (trane-a67; the canon line is not shown). Nothing is locked. An
// empty field hides its section. The data comes down from the page: the block never fetches.
import { Component, computed, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { PlayerService, type PlayReq } from '../core/player.service';
import { IconComponent } from '../shared/icon';
import { FmtPipe, InlinePipe, MdComponent } from '../shared/md';
import { gapLabel } from '../shared/labels';
import { StopCardComponent, offDrive } from './stop-card';
import { ListenedComponent } from '../shared/chips';
import type { Stop, StopRecord, TimelineRecord } from '../core/types';

@Component({
  selector: 'app-stop-block',
  imports: [StopCardComponent, IconComponent, ListenedComponent, FmtPipe, InlinePipe, MdComponent],
  template: `
    <section class="q0">
      <div class="top"><div class="caps muted small">{{ v().classic.year }}@if (v().cousin; as c) { · {{ c.year }}}</div><app-listened kind="stop" [id]="v().classic.id"/></div>
      @if (v().classic.question) {<p class="question" [innerHTML]="v().classic.question | inline"></p>} @else {<h2>{{ v().classic.title }}</h2>}
      @if (sides(); as sides) {
        <div class="q-clips">
          @for (s of sides; track $index; let i = $index) {
            <button type="button" class="q-clip" [class.playing]="on(i)" (click)="toggle(i)">
              <span class="tbtn play"><app-icon [name]="on(i) ? 'pause' : 'play'"/></span>
              <span><span class="letter">{{ 'AB'[i] }}</span> {{ s.label }}<small class="num">{{ s.start | fmt }}–{{ s.end | fmt }}</small></span>
            </button>
          }
        </div>
      } @else if (v().classic.question && !v().classic.album) {<p class="muted">{{ offDrive(v().classic) }} The clips cannot play.</p>}
    </section>
    @if (v().cousin?.relation; as rel) {<section class="rel"><h4 class="caps">The two records</h4><app-md [text]="rel"/></section>}

    <div class="two" [class.alone]="!v().cousin">
      <app-stop-card class="a" [r]="v().classic" [v]="v()" label="Classic"/>
      @if (v().cousin; as c) {
        <div class="gap caps">{{ gap(c.year - v().classic.year) }}</div>
        <app-stop-card class="b" [r]="c" [v]="v()" label="Avant cousin"/>
      } @else {<p class="muted b">No avant cousin chosen yet.</p>}
    </div>
    @if (also().length) {
      <h4 class="caps">Also hear</h4>
      <ul class="also">@for (h of also(); track h.id) {<li><b>{{ h.title }}</b>{{ ' ' }}<span class="muted">{{ h.artist }} · <span class="num">{{ h.year }}</span></span>@if (h.why) {<app-md [text]="h.why"/>}</li>}</ul>
    }

    @if (v().others.length) {
      <h4 class="caps">Another answer</h4>
      <div class="others">@for (r of v().others; track r.id) {<app-stop-card [r]="r" [v]="v()" [label]="gap(r.year - v().classic.year)" [small]="true"/>}</div>
    }

    @if (v().classic.essay) {
      <details class="written" [open]="written()"><summary class="caps">What was written</summary>
        <app-md class="essay" [text]="v().classic.essay"/>
        @if (essayRefs().length) {
          <ol class="essay-refs">@for (s of essayRefs(); track $index) {<li><span [innerHTML]="s.cite | inline"></span>@if (s.href) { · <a [href]="s.href" target="_blank" rel="noopener">Source ↗</a>}</li>}</ol>
        }
      </details>
    }
    @if (alsoAsked().length) {
      <div class="deeper">
        <div class="asked"><span class="caps muted small">Also asked</span>
          <div class="chips">@for (x of alsoAsked(); track x.id) {<button type="button" class="chip" [attr.data-pane]="'pair:' + x.id">{{ x.title }}</button>}</div>
        </div>
      </div>
    }

    @if (returns().length) {
      <div class="h2">Heard before</div>
      <ul class="tl-links returns">@for (x of returns(); track x.id) {<li><button type="button" class="link" [attr.data-go]="x.id">↑ {{ x.title }}</button>@if (x.why) { · <span [innerHTML]="x.why | inline"></span>}</li>}</ul>
    }

    @if (threads().length) {
      <div class="h2">On threads</div>
      <ul class="tl-links threads">@for (t of threads(); track t.id) {<li><a class="link" [href]="'#/threads/' + t.id">{{ t.title }}</a><span class="muted"> · {{ t.clips.length }} clips</span></li>}</ul>
    }

    @if (links().length) {
      <details class="more"><summary class="caps">Find more</summary>
        <ul class="tl-links">@for (l of links(); track $index) {<li><a [href]="l.url" target="_blank" rel="noopener">{{ l.label }} ↗</a><span class="muted"> · {{ l.rec }}@if (l.kind) { · {{ l.kind }}}</span></li>}</ul>
      </details>
    }
    @if (refs().length) {
      <details class="refs"><summary class="caps">Sources</summary>
        <ol>@for (s of refs(); track $index) {<li><span [innerHTML]="s.cite | inline"></span>@if (s.href) { · <a [href]="s.href" target="_blank" rel="noopener">Source ↗</a>}</li>}</ol>
      </details>
    }`,
  styles: `
    :host { display: block; container-type: inline-size; padding: 28px 28px 32px; border: 1px solid var(--rule); border-radius: 10px; background: var(--surface); box-shadow: var(--shadow); scroll-margin-top: calc(var(--bar-h, 0px) + var(--rail-h, 0px) + 16px); }
    :host(.current) { border-color: color-mix(in srgb, var(--accent) 55%, var(--rule)); }
    .small { font-size: 12px; }
    .q0 { gap: 10px; }
    .top { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
    .q0 .question { font-size: 24px; }
    .q-clips { grid-template-columns: 1fr 1fr; }
    h2 { font: 600 30px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 0; }
    h4 { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; color: var(--accent); margin: 22px 0 4px; }
    /* The two cards side by side, the gap line under them; A over B with the gap between on a narrow column. */
    .two { display: grid; grid-template-columns: 1fr 1fr; grid-template-areas: "a b" "g g"; column-gap: 32px; align-items: start; }
    .two.alone { grid-template-columns: 1fr; grid-template-areas: "a" "b"; }
    .two .a { grid-area: a; } .two .b { grid-area: b; } .two .gap { grid-area: g; }
    .gap { font-size: 12px; color: var(--muted); margin-top: 24px; padding-top: 10px; border-top: 1px dashed var(--rule); text-align: center; }
    .others { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 20px 28px; margin-top: 8px; }
    .also { list-style: none; margin: 0; padding: 0; }
    .also li { padding: 8px 0; border-bottom: 1px solid var(--rule); }
    .also .md { font-size: 15px; margin-top: 2px; }
    .deeper { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 28px; margin-top: 24px; }
    .asked { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; }
    .link { border: 0; background: none; padding: 0; cursor: pointer; font: 600 17px "Newsreader", serif; color: var(--accent); text-align: left; }
    .tl-links a { color: var(--accent); }
    .h2 { margin-top: 36px; }
    /* "What was written": the stop's essay on both records, folded in the block (trane-a68; it was a pane). */
    .written { margin-top: 32px; border-top: 1px solid var(--rule); border-bottom: 1px solid var(--rule); }
    .written summary { cursor: pointer; padding: 12px 0; font: 500 14px "Oswald", sans-serif; letter-spacing: .14em; color: var(--accent); }
    .written .essay { font-size: 17px; padding-bottom: 16px; }
    .essay-refs { font-size: 14px; color: var(--muted); padding-left: 22px; }
    /* "Find more" folds like the sources; its summary reads as a section heading (trane-a67). */
    .more { margin-top: 36px; }
    .more summary { cursor: pointer; font: 600 14px "Oswald", sans-serif; letter-spacing: .16em; border-bottom: 2px solid var(--ink); padding-bottom: 6px; margin-bottom: 6px; }
    @container (max-width: 719px) {
      .two { grid-template-columns: 1fr; grid-template-areas: "a" "g" "b"; }
      .q-clips { grid-template-columns: 1fr; }
    }
    @media (max-width: 679px) { :host { padding: 18px 16px 24px; border-radius: 8px; } }
  `,
  host: { '[class.current]': 'current()' },
})
export class StopBlockComponent {
  private readonly data = inject(DataService);
  readonly player = inject(PlayerService);
  readonly v = input.required<Stop>();
  /** The timeline's records by id: the names of the returns and "Also hear". */
  readonly byId = input.required<Map<string, TimelineRecord>>();
  readonly current = input(false);
  /** An old link to the "What was written" pane (`?p=theory:<id>`) lands here with the fold open (trane-a68). */
  readonly written = input(false);
  gap = gapLabel;
  offDrive = offDrive;

  readonly records = computed(() => { const v = this.v(); return [v.classic, v.cousin, ...v.others].filter((r): r is StopRecord => !!r); });
  readonly p = computed(() => this.v().pairing ?? null);
  readonly sides = computed(() => { const p = this.p(); return p?.a && p.b && this.v().classic.album ? [p.a, p.b] : null; });

  readonly also = computed(() => (this.v().classic.also_hear || []).map((h) => ({ ...h, ...this.byId().get(h.id) })).filter((h) => h.title));
  readonly returns = computed(() => (this.v().classic.returns || [])
    .map((x) => (typeof x === 'string' ? { id: x, why: '' } : x))
    .map((x) => ({ ...x, title: this.byId().get(x.id)?.title || '' })).filter((x) => x.title));

  private readonly albums = computed(() => new Set<string | null | undefined>(this.records().map((r) => r.album)));
  /** The essay's own sources, when it names any. */
  readonly essayRefs = computed(() => { const v = this.v(); return v.classic.essay_refs.map((i) => v.sources[i]).filter(Boolean); });
  /** The other pairings of these albums: each a chip, each a pane. */
  readonly alsoAsked = computed(() => { const p = this.p(), albums = this.albums(); return (this.data.lib()?.pairings || []).filter((x) => x !== p && x.id !== p?.id && (albums.has(x.a?.album) || albums.has(x.b?.album))); });
  readonly threads = computed(() => { const albums = this.albums(); return (this.data.lib()?.threads || []).filter((t) => t.clips.some((c) => albums.has(c.album))); });
  readonly links = computed(() => this.records().flatMap((r) => r.links.filter((l) => l.url).map((l) => ({ ...l, rec: r.title }))));
  readonly refs = computed(() => { const v = this.v(), ids = [...new Set(this.records().flatMap((r) => r.refs))]; return ids.map((i) => v.sources[i]).filter(Boolean); });

  // Layer 0: each clip plays through the one player, with the pairing's keys, so a pair pane shows the same clip playing.
  private clipOf(i: number): PlayReq {
    const p = this.p()!, s = [p.a!, p.b!][i];
    return { album: s.album, track: s.track, clip: { key: `pair:${p.id}:${i}`, start: s.start, end: s.end, label: `${'AB'[i]} · ${s.label}` } };
  }
  readonly active = computed(() => { const k = this.player.clip()?.key, p = this.p(); return p && k === `pair:${p.id}:0` ? 0 : p && k === `pair:${p.id}:1` ? 1 : -1; });
  on(i: number): boolean { return this.active() === i && !this.player.paused(); }
  toggle(i: number): void { this.active() === i ? this.player.toggle() : void this.player.play(this.clipOf(i)); }
}
