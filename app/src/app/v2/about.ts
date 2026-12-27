// The About page of the new version at `#/v2/about` (trane-a114; docs/ux-map.md, "The About page"). Marco: "We are
// missing an "about" page in the new version that explains methodology etc." It states the method in eight short
// parts: what this is, how a record comes in, how the app hears, how it reads, how connections are made, what a model
// may say, the other ways in, the numbers of today. Marco read the text at the pre-brief (2026-12-23): 600 words at
// most over the whole page, in the dry voice of docs/writing-guide.md. A model has the name of its role here (the
// reader, the hearing model, the curator, the writer), never a product name. The page gives no cost.
// Each part has one picture made from real data. `about.json` gives the numbers and names the examples
// (`trane/v2/build.py`, `_about`): the build picks them again when the store changes, so the picture of the memory
// mark always shows a marked sentence. A bundle with no `about.json` shows the text alone.
// The page describes the present (standing rule 2): a change of the method changes this text in the same action.

import { Component, computed, inject, input, resource } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { PlayerService } from '../core/player.service';
import { fmt } from '../core/util';
import { PanelComponent } from '../panel/panel';
import { PanelService } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { CoverDirective } from '../shared/cover';
import { InlinePipe } from '../shared/md';
import { cameWords, keptRows, miniBoard, shareWords, stageView, stanceWords } from './about-pure';
import { DuoDirective } from './duo';
import { FootComponent } from './foot';
import { V2HeadComponent } from './head';
import { STEMS } from './pure';
import { V2StripComponent } from './strip';
import { V2DataService } from './v2-data.service';
import type { V2About, V2RecordLine } from './types';

@Component({
  selector: 'app-v2-about',
  imports: [CoverDirective, DuoDirective, FootComponent, InlinePipe, PanelComponent, V2HeadComponent, V2StripComponent],
  template: `
    <div class="page">
      <app-v2-head here="about"/>
      <div class="wide">
        <header class="headline"><h1>About</h1><p>How Trane works. Where a record comes from, how the app hears and reads, how records connect, what a model may say.</p></header>

        <section class="part" aria-labelledby="ab-1"><div class="n num" aria-hidden="true">1</div>
          <div class="words"><h2 id="ab-1">What this is</h2>
            <p>Trane is a way into jazz through records that connect. It is not a compendium. Each record leads to a few others, and each link says why.</p>
            <p>The board shows all of it: one card per record, one line per kept connection.</p></div>
          @if (board(); as b) {
            <div class="pic">
              <a class="mini" href="#/v2" [style.aspect-ratio]="b.ratio" aria-label="Open the board">
                <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">@for (d of b.curves; track $index) {<path [attr.d]="d"/>}</svg>
                @for (c of b.cards; track c.id) {<img [appCover]="c.id" [size]="48" alt="" loading="lazy" [style.left.%]="c.x" [style.top.%]="c.y" [style.width.%]="b.side">}
              </a>
              <div class="cap"><span class="num">{{ b.cards.length }} records · {{ b.curves.length }} kept connections</span><a href="#/v2">Open the board →</a></div>
            </div>
          }
        </section>

        <section class="part" aria-labelledby="ab-2"><div class="n num" aria-hidden="true">2</div>
          <div class="words"><h2 id="ab-2">How a record comes in</h2>
            <p>A record comes from the Jellyfin library. The search box lists its albums, and one click starts a job. A line on what brings the record in may go with it.</p>
            <p>The job runs at home with no person present. It takes the players, the dates and the tunes from MusicBrainz, a public discography. A model is called in the marked stages.</p></div>
          @if (about(); as a) {
            <div class="pic">
              @if (came().length) {
                <div class="came">
                  @for (r of came(); track r.id) {
                    <a class="c" [href]="'#/v2/record/' + r.id">
                      <span class="cov" [appDuo]="true"><img [appCover]="r.id" [size]="84" alt="" loading="lazy"></span>
                      <span><b>{{ r.title }}</b><span class="sub">{{ r.artist }}@if (r.year) {, <span class="num">{{ r.year }}</span>}</span>@if (r.seed) {<span class="seed">“{{ r.seed }}”</span>}</span>
                    </a>
                  }
                </div>
              }
              <ol class="stages" [class.top]="came().length">@for (s of stages(); track s.name) {<li [class.model]="s.model">{{ s.label }}</li>}</ol>
              <div class="cap"><span>{{ cameLine() }}</span><span><i class="key"></i>A model is called</span></div>
            </div>
          }
        </section>

        <section class="part" aria-labelledby="ab-3"><div class="n num" aria-hidden="true">3</div>
          <div class="words"><h2 id="ab-3">How the app hears</h2>
            <p>A model cannot hear. So code turns the audio into evidence first. A separator splits each track into stems. The page draws four lanes: horns, piano, bass and drums. All horns share one lane, with the voice and the guitar. It shows that a horn plays, not which one.</p>
            <p>Code then measures what a test proved it can measure. Examples: the tempo, the steadiness of the beat, the swing, the work of the bass. A measure ranks tracks. It is no transcription.</p>
            <p>A hearing model listens to each track with no title and no names. It says which instrument leads, and where the theme and the solos start. It says nothing about the bass, the drums or the beat: no test proved it there.</p></div>
          @if (strip(); as s) {
            <div class="pic">
              <div class="lanes">
                <div class="names">@for (l of s.lanes; track l.lane) {<div><b [style.color]="'var(' + l.color + ')'">{{ l.name }}</b><span>{{ l.who }}</span></div>}</div>
                <app-v2-strip [strip]="s.strip" [duration]="s.duration" [now]="now()" (seek)="play($event)"/>
              </div>
              <div class="cap"><span>“{{ s.title }}” · {{ s.record.title }} · <span class="num">{{ s.length }}</span>@if (s.share) { · {{ s.share }}}</span><a [href]="'#/v2/record/' + s.record.id + '/' + s.track">On its record →</a></div>
            </div>
          }
        </section>

        <section class="part" aria-labelledby="ab-4"><div class="n num" aria-hidden="true">4</div>
          <div class="words"><h2 id="ab-4">How it reads</h2>
            <p>For each record a job searches the web for reviews, liner notes and interviews. It keeps the texts that discuss the record.</p>
            <p>Each source has a stance: the school of criticism it speaks from.</p>
            <p>A reader model draws claims from the texts, each with a quote. Code looks for the quote in the stored text. A quote that is not there word for word is dropped. Two texts by one author count as one voice.</p></div>
          @if (quote(); as q) {
            <div class="pic quote">
              <blockquote [innerHTML]="q.quote | inline"></blockquote>
              <div class="cite">@if (q.href) {<a [href]="q.href" target="_blank" rel="noopener" [innerHTML]="q.cite | inline"></a>} @else {<span [innerHTML]="q.cite | inline"></span>}</div>
              <div class="facts">@if (q.stance) {<span class="plate">Stance: {{ q.stance }}</span>}<span class="ok">Found word for word in the stored text</span></div>
            </div>
          }
        </section>

        <section class="part" aria-labelledby="ab-5"><div class="n num" aria-hidden="true">5</div>
          <div class="words"><h2 id="ab-5">How connections are made</h2>
            <p>Code compares every two records on five layers: players, time, critics, sound and tunes. This is the scaffold. One shared player alone is not a connection. The scaffold tells no story.</p>
            <p>So a curator model reads the scaffold, the literature and the discography of one record. It keeps at most five records that are alike and two that stand apart. It states each reason as points with their grounds.</p>
            <p>A writer model turns the points into a text of 80 words at most. Code reads each sentence against its points.</p></div>
          @if (lists(); as l) {
            <div class="pic">
              <div class="lists">
                <a class="of" [href]="'#/v2/record/' + l.record.id">
                  <span class="cov" [appDuo]="true"><img [appCover]="l.record.id" [size]="132" alt="" loading="lazy"></span>
                  <span><b>{{ l.record.title }}</b><span class="sub">{{ l.record.artist }}@if (l.record.year) {, <span class="num">{{ l.record.year }}</span>}</span></span>
                </a>
                <ol>
                  @for (k of l.rows; track k.other) {
                    <li><a [href]="'#/v2/record/' + k.other">
                      <span class="plate" [class.alike]="k.list === 'alike'" [class.apart]="k.list === 'apart'">{{ k.list }}</span>
                      <span class="cov" [appDuo]="true"><img [appCover]="k.other" [size]="40" alt="" loading="lazy"></span>
                      <span><b [innerHTML]="k.head | inline"></b><span class="under">{{ k.title }}@if (k.year) {, <span class="num">{{ k.year }}</span>} · {{ k.layers.length ? k.layers.join(' · ') : 'outside the scaffold' }}</span></span>
                    </a></li>
                  }
                </ol>
              </div>
            </div>
          }
        </section>

        <section class="part" aria-labelledby="ab-6"><div class="n num" aria-hidden="true">6</div>
          <div class="words"><h2 id="ab-6">What a model may say</h2>
            <p>The rule: a name, a date or a credit stands on the discography or on a stored text. Code checks the names and the numbers of every sentence.</p>
            <p>The curator may use its memory of the history of jazz to propose a connection and to frame its story. Code cannot test whether such a sentence is true. So the page marks it with a dotted line.</p>
            @if (about(); as a) {@if (a.numbers.sentences) {<p>Today <span class="num">{{ n(a.numbers.memory) }} of {{ n(a.numbers.sentences) }}</span> sentences of these texts carry the mark.</p>}}</div>
          @if (story(); as s) {
            <div class="pic story">
              <div class="pair">
                <a [href]="'#/v2/record/' + s.a.id" [appDuo]="true" class="cov" [attr.aria-label]="s.a.title"><img [appCover]="s.a.id" [size]="64" alt="" loading="lazy"></a>
                <a [href]="'#/v2/record/' + s.b.id" [appDuo]="true" class="cov" [attr.aria-label]="s.b.title"><img [appCover]="s.b.id" [size]="64" alt="" loading="lazy"></a>
                <span class="plate" [class.alike]="s.list === 'alike'" [class.apart]="s.list === 'apart'">{{ s.list }}</span>
              </div>
              <h3 [innerHTML]="s.head | inline"></h3>
              <p class="txt">@for (x of s.sentences; track $index) {<span [class.mem]="x.memory" [innerHTML]="x.text | inline"></span>{{ ' ' }}}</p>
              <p class="legend"><span class="mem">Dotted</span>: from the model’s memory. No stored source carries this sentence.</p>
              <app-foot [of]="s"/>
            </div>
          }
        </section>

        <section class="part" aria-labelledby="ab-7"><div class="n num" aria-hidden="true">7</div>
          <div class="words"><h2 id="ab-7">More ways in</h2></div>
          <div class="pic">
            <ul class="ways">
              <li><b>Paths</b><span>A chain of clips that follows one player, one term or one measure across records.</span><a href="#/v2/paths">Paths →</a></li>
              @if (eras()) {<li><b>Eras</b><span>The records on one line of years, each in the style it belongs to, with what the books dispute about it.</span><a href="#/v2/eras">Eras →</a></li>}
              <li><b>Players</b><span>The people who lead a record or play on two.</span><a href="#/v2/players">Players →</a></li>
              <li><b>Glossary</b><span>Every style, era and term that stands on a record.</span><a href="#/v2/glossary">Glossary →</a></li>
              <li><b>Tags</b><span>A chip on a record, a track or a moment. A click opens its panel.</span>@if (about()?.examples?.tag; as t) {<button type="button" class="plate chip" [attr.data-pane]="'tag:' + t.id">{{ t.name }}</button>}</li>
            </ul>
          </div>
        </section>

        <section class="part" aria-labelledby="ab-8"><div class="n num" aria-hidden="true">8</div>
          <div class="words"><h2 id="ab-8">Today</h2><p>Read from the data at load.</p></div>
          @if (numbers(); as ns) {
            <div class="pic"><dl class="nums">@for (x of ns; track x[1]) {<div><dd class="num">{{ x[0] }}</dd><dt>{{ x[1] }}</dt></div>}</dl></div>
          } @else if (load.error() || (load.hasValue() && !about())) {
            <div class="pic"><p class="muted">The numbers and the pictures of this page come with the next build of the data.</p></div>
          }
        </section>

        <p class="legacy">The first version is still here, behind the word Legacy at the top of every page, with <a href="#/about">its own About page</a>.</p>
      </div>
    </div>
    <app-panel/>
  `,
  styles: `
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "page panel"; align-items: start; --o: "Oswald", sans-serif; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    .page { grid-area: page; min-width: 0; padding-bottom: 96px; container: about / inline-size; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    app-v2-head { padding: 16px 28px 12px; }
    .wide { max-width: 1280px; margin: 0 auto; padding: 0 28px; }
    .headline { display: flex; align-items: end; flex-wrap: wrap; gap: 10px 30px; margin-top: 26px; border-bottom: 2px solid var(--ink); padding-bottom: 14px; }
    h1 { font: 600 clamp(52px, 8vw, 96px)/.95 var(--o); letter-spacing: -.01em; text-transform: uppercase; margin: 0; }
    .headline p { margin: 0 0 8px; max-width: 52ch; color: var(--muted); }
    .part { display: grid; grid-template-columns: 56px minmax(0, 5fr) minmax(0, 7fr); gap: 6px 28px; align-items: start; padding: 34px 0 36px; border-bottom: 1px solid var(--rule); }
    .n { font: 600 44px/.9 var(--o); color: var(--cyan-deep); }
    h2 { font: 600 30px/1 var(--o); text-transform: uppercase; margin: 4px 0 12px; }
    .words p { margin: 0 0 10px; max-width: 56ch; font-size: 18px; }
    .pic { grid-column: 3; min-width: 0; background: var(--face); box-shadow: 0 0 0 2px var(--ink); padding: 14px 16px 12px; }
    /* The small capitals of the pictures. */
    .cap, .under, .ok, .names b, .nums dt, .stages li, .ways a { font: 400 11.5px var(--o); letter-spacing: .12em; text-transform: uppercase; }
    .cap, .under, .nums dt, .sub, .cite, .legend, .names span { color: var(--muted); }
    .cap { display: flex; flex-wrap: wrap; gap: 4px 16px; justify-content: space-between; margin-top: 10px; }
    .cap a, .ways a, .legacy a { color: var(--cyan-deep); }
    .pic a { text-decoration: none; }
    .cov { display: block; flex: none; box-shadow: 0 0 0 2px var(--ink); }
    .sub, .under, .names b, .names span, .lists b { display: block; }
    .sub { font-size: 15px; }
    /* 1 the board in small */
    .mini { display: block; position: relative; background: var(--paper); overflow: hidden; }
    .mini svg { position: absolute; inset: 0; width: 100%; height: 100%; }
    .mini path { fill: none; stroke: var(--cyan-deep); stroke-opacity: .5; vector-effect: non-scaling-stroke; }
    .mini img { position: absolute; aspect-ratio: 1; transform: translate(-50%, -50%); box-shadow: 0 0 0 1px var(--ink); }
    /* 2 the records that a job brought in, and the stages */
    .came { display: flex; flex-wrap: wrap; gap: 14px; }
    .c { display: flex; gap: 12px; align-items: center; flex: 1 1 220px; min-width: 0; }
    .c .cov { width: 84px; height: 84px; }
    .c b, .of b { display: block; font: 600 18px/1.05 var(--o); text-transform: uppercase; }
    .seed { display: block; font-style: italic; }
    .stages { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 8px 0; counter-reset: st; }
    .stages.top { margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--rule); }
    .stages li { counter-increment: st; display: flex; align-items: center; }
    .stages li::before, .ok::before { content: counter(st); display: inline-grid; place-items: center; width: 19px; height: 19px; margin-right: 6px; background: var(--ink); color: var(--paper); font-size: 11px; letter-spacing: 0; }
    .stages li:not(:last-child)::after { content: ""; width: 14px; height: 2px; background: var(--ink); margin: 0 6px; }
    .stages li.model::before, .key { background: var(--cyan); color: var(--on-cyan); }
    .key { display: inline-block; width: 10px; height: 10px; margin-right: 6px; }
    /* 3 the strip, with who sounds in each lane */
    .lanes { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 0 12px; }
    .names { display: grid; grid-template-rows: repeat(4, 26px); align-items: center; max-width: 290px; line-height: 1.05; }
    .names div { min-width: 0; }
    .names span { font-size: 12.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    /* 4 a quote */
    blockquote { margin: 0; font: italic 21px/1.35 "Newsreader", serif; }
    .cite { margin-top: 8px; font-size: 14px; }
    .facts { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--rule); }
    .ok::before { content: "✓"; }
    /* 5 the kept list of one record */
    .lists { display: grid; grid-template-columns: 132px minmax(0, 1fr); gap: 16px; }
    .of .cov { width: 132px; height: 132px; margin-bottom: 8px; }
    ol, ul, dl { list-style: none; margin: 0; padding: 0; }
    ol a { display: grid; grid-template-columns: 54px 40px minmax(0, 1fr); gap: 10px; align-items: center; padding: 6px 0; border-top: 1px solid var(--rule); }
    ol li:first-child a { border-top: 0; padding-top: 0; }
    ol .cov { width: 40px; height: 40px; box-shadow: 0 0 0 1px var(--ink); }
    ol .plate { text-align: center; padding-left: 0; padding-right: 0; }
    ol b { font-weight: 400; font-size: 16.5px; line-height: 1.2; }
    .under { font-size: 11px; }
    /* 6 the mark of memory: the global class "mem" of trane-a113 (styles.css) */
    .pair { display: flex; align-items: center; gap: 10px; }
    .pair .cov { width: 64px; height: 64px; }
    h3 { font: 600 24px/1.15 "Newsreader", serif; margin: 12px 0 8px; }
    .txt { margin: 0; font-size: 18px; line-height: 1.5; }
    .legend { margin: 12px 0 0; padding-top: 10px; border-top: 1px solid var(--rule); font-size: 14.5px; }
    /* 7 the other ways in */
    .ways li { display: grid; grid-template-columns: 110px minmax(0, 1fr) auto; gap: 14px; align-items: baseline; padding: 10px 0; border-top: 1px solid var(--rule); }
    .ways li:first-child { border-top: 0; padding-top: 2px; }
    .ways b { font: 600 17px var(--o); text-transform: uppercase; }
    .ways a { font-size: 12px; white-space: nowrap; }
    .ways li > :last-child { justify-self: end; }
    .chip { border: 0; cursor: pointer; font-family: var(--o); text-transform: uppercase; line-height: 1.5; }
    /* 8 the numbers */
    .nums { display: grid; grid-template-columns: repeat(auto-fit, minmax(112px, 1fr)); gap: 14px 0; }
    .nums div { border-left: 2px solid var(--ink); padding: 4px 8px 2px 12px; }
    dd { margin: 0; font: 600 38px/1 var(--o); }
    .legacy { margin: 28px 0 0; font-size: 18px; }
    @media (hover: hover) { .pic a:hover b, .cap a:hover, .ways a:hover { color: var(--cyan-deep); text-decoration: underline; } .chip:hover { background: var(--ink); color: var(--paper); } }
    a:focus-visible, .chip:focus-visible { outline: 3px solid var(--cyan-deep); outline-offset: 2px; }
    /* A narrow page (a phone, or an open panel): the picture goes under the words. */
    @container about (max-width: 899px) {
      .part { grid-template-columns: 40px minmax(0, 1fr); padding: 26px 0 28px; }
      .n { font-size: 34px; }
      h2 { font-size: 26px; }
      .pic { grid-column: 1 / -1; margin-top: 8px; }
    }
    @container about (max-width: 679px) {
      app-v2-head { padding: 12px 16px 10px; }
      .wide { padding: 0 16px; }
      .words p { font-size: 17px; }
      .lanes, .lists { grid-template-columns: minmax(0, 1fr); }
      .names { grid-template: none / 1fr 1fr; gap: 8px 10px; max-width: none; margin-bottom: 10px; }
      .names span { white-space: normal; }
      blockquote { font-size: 19px; }
      .of { display: flex; gap: 12px; align-items: center; } .of .cov { width: 72px; height: 72px; margin: 0; }
      .ways li { grid-template-columns: minmax(0, 1fr) auto; } .ways li span { grid-column: 1 / -1; grid-row: 2; }
    }
  `,
  host: { '(click)': 'panel.clicked($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class V2AboutComponent {
  private readonly v2 = inject(V2DataService);
  private readonly player = inject(PlayerService);
  readonly panel = inject(PanelService);

  /** The pane stack in the URL. */
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  /** The three files of the page itself. A new bundle loads them again; the last ones stay in sight until then. */
  readonly load = resource({
    params: () => this.v2.epoch(),
    loader: async () => {
      const [about, records, map, eras] = await Promise.all([this.v2.about(), this.v2.records(), this.v2.map(), this.v2.eras()]);
      return { about, records, map, eras: !!eras };
    },
  });
  private readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly about = computed<V2About | null>(() => this.v()?.about ?? null);
  readonly eras = computed(() => !!this.v()?.eras);
  private readonly byId = computed(() => new Map((this.v()?.records ?? []).map((r) => [r.id, r] as [string, V2RecordLine])));

  /** The files of the examples. One that does not load leaves its picture out. */
  readonly more = resource({
    params: () => this.about()?.examples,
    loader: async ({ params: e }) => {
      const quiet = <T>(p: Promise<T> | null): Promise<T | null> => (p ? p.catch(() => null) : Promise.resolve(null));
      const [stripRec, strips, quoteRec, lists, story] = await Promise.all([
        quiet(e.strip ? this.v2.record(e.strip.record) : null), quiet(e.strip ? this.v2.strips(e.strip.record) : null),
        quiet(e.quote ? this.v2.record(e.quote.record) : null), quiet(e.lists ? this.v2.connections(e.lists) : null),
        quiet(e.story ? this.v2.connections(e.story.a) : null),
      ]);
      return { e, stripRec, strips, quoteRec, lists, story };
    },
  });
  private readonly x = computed(() => (this.more.hasValue() ? this.more.value() : null));

  readonly board = computed(() => {
    const m = this.v()?.map;
    return m?.places ? miniBoard(m.places.wide, m.curated ?? m.lines, m.card?.w) : null;
  });

  readonly came = computed(() => (this.about()?.ingested.last ?? []).flatMap((c) => { const r = this.byId().get(c.id); return r ? [{ ...r, seed: c.seed }] : []; }));
  readonly cameLine = computed(() => { const a = this.about(); return a ? cameWords(a.ingested.count, a.numbers.records) : ''; });
  readonly stages = computed(() => stageView(this.about()?.stages ?? []));

  readonly strip = computed(() => {
    const x = this.x(), e = x?.e.strip, record = e && this.byId().get(e.record), t = e && x.stripRec?.tracks.find((t) => t.slug === e.track), strip = e && x.strips?.tracks[e.track];
    if (!e || !record || !t || !strip) return null;
    return {
      record, track: t.slug, title: t.title, duration: t.duration ?? 0, length: fmt(t.duration ?? 0), strip, share: shareWords(e.who.horn?.length ?? 0),
      lanes: STEMS.map(([lane, color, name]) => ({ lane, color, name, who: (e.who[lane] ?? []).join(', ') })),
    };
  });
  /** The play head, while the track of the strip is the one in the player. */
  readonly now = computed(() => { const s = this.strip(); return s && this.player.isLoaded(s.record.id, s.track) ? this.player.time() : null; });
  play(at: number): void { const s = this.strip(); if (s) void this.player.play({ album: s.record.id, track: s.track, at, v2: true }); }

  readonly quote = computed(() => {
    const x = this.x(), q = x?.e.quote && x.quoteRec?.quotes.find((q) => q.id === x.e.quote!.id);
    return q ? { quote: q.quote, cite: q.cite, href: q.href, stance: stanceWords(q.stance) } : null;
  });

  readonly lists = computed(() => {
    const x = this.x(), record = x?.e.lists ? this.byId().get(x.e.lists) : null, rows = keptRows(x?.lists?.records ?? [], this.byId());
    return record && rows.length ? { record, rows } : null;
  });

  readonly story = computed(() => {
    const x = this.x(), e = x?.e.story, a = e && this.byId().get(e.a), b = e && this.byId().get(e.b);
    const row = e && x.story?.records.find((r) => r.other === e.b);
    if (!a || !b || !row?.story || !row.curated) return null;
    return { a, b, list: row.curated.list, head: row.story.head, sentences: row.story.sentences, sources: row.story.sources };
  });

  readonly numbers = computed(() => {
    const ns = this.about()?.numbers;
    return ns ? ([[ns.records, 'Records'], [ns.tracks, 'Tracks'], [ns.sources, 'Stored texts'], [ns.connections, 'Kept connections'], [ns.paths, 'Paths']] as [number, string][])
      .map(([v, w]) => [this.n(v), w] as [string, string]) : null;
  });

  n(v: number): string { return v.toLocaleString('en-US'); }

  constructor() {
    inject(Title).setTitle('About · Trane');
    // RouteService keeps the scroll of this page (the chip of part 7 writes a pane to the URL): the entry starts at the top.
    window.scrollTo({ top: 0, behavior: 'instant' });
  }
}
