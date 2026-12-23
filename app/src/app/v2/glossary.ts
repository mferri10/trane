// The glossary at `#/v2/glossary` (trane-a112; docs/ux-map.md, "The glossary"). One of two ways in beside the board: by
// the words. The styles and the eras stand as cards, the terms by letter in columns; each gives its short text and the
// number of records that carry it. Only a tag that stands on a record is here. The box finds a word in the names, the
// other names and the short texts; the rail of letters goes to a letter. A click opens the tag pane, with its "Hear it"
// clip. The terms that open from inside a text (`shared/md`) lead to the same panes: this page is a second door.

import { Component, ElementRef, computed, effect, inject, input, resource, signal } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { PanelComponent } from '../panel/panel';
import { PanelService } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { InlinePipe } from '../shared/md';
import { V2HeadComponent } from './head';
import { glossaryOf } from './pure';
import { V2DataService } from './v2-data.service';
import type { V2TagLine } from './types';

const LETTERS = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'];

@Component({
  selector: 'app-v2-glossary',
  imports: [InlinePipe, PanelComponent, V2HeadComponent],
  template: `
    <div class="page">
      <app-v2-head here="glossary"/>
      <div class="wide">
        <header class="headline"><h1>Glossary</h1><p>Every style, era and term that stands on a record here. Open one for its text and, for most, a clip to hear.</p></header>
        @if (tags()) {
          <div class="tools">
            <input type="search" #box [value]="query()" (input)="query.set(box.value)" placeholder="A term, a style" aria-label="Find a word" autocomplete="off" spellcheck="false">
            <nav class="rail" aria-label="The letters">@for (l of rail(); track l) {<button type="button" [disabled]="!has(l)" (click)="go(l)">{{ l }}</button>}</nav>
            <span class="n num" aria-live="polite">{{ count() }}</span>
          </div>
          @if (g().named.length) {
            <h2>Styles and eras</h2>
            <div class="named">
              @for (t of g().named; track t.id) {
                <button type="button" class="nm" [class.at]="open() === t.id" [attr.data-pane]="'tag:' + t.id">
                  <span class="k"><span class="plate" [class.ink]="t.type === 'era'">{{ t.type === 'era' ? 'Era' : 'Style' }}</span><span class="num">{{ on(t) }}</span></span>
                  <b>{{ t.name }}</b>
                  @if (t.short) {<span class="sh" [innerHTML]="t.short | inline"></span>}
                </button>
              }
            </div>
          }
          @if (g().letters.length) {
            <h2>Terms</h2>
            <div class="gl">
              @for (l of g().letters; track l.letter) {
                @for (t of l.terms; track t.id; let first = $first) {
                  <div class="row">
                    @if (first) {<div class="let" [id]="anchor(l.letter)">{{ l.letter }}</div>}
                    <button type="button" class="term" [class.at]="open() === t.id" [attr.data-pane]="'tag:' + t.id">
                      <b>{{ t.name }}</b> <i class="num">{{ on(t) }}</i>
                      @if (t.short) {<span class="sh" [innerHTML]="t.short | inline"></span>}
                    </button>
                  </div>
                }
              }
            </div>
          }
          @if (!g().n) {<p class="muted none">No word here matches “{{ query() }}”.</p>}
        } @else if (load.error()) {
          <div class="loading">The glossary did not load</div>
        } @else {
          <div class="loading caps">Loading…</div>
        }
      </div>
    </div>
    <app-panel/>
  `,
  styles: `
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "page panel"; align-items: start; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    .page { grid-area: page; min-width: 0; padding-bottom: 72px; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    app-v2-head { padding: 16px 28px 12px; }
    .wide { max-width: 1640px; margin: 0 auto; padding: 0 28px; }
    .headline { display: flex; align-items: end; flex-wrap: wrap; gap: 10px 30px; margin: 26px 0 0; border-bottom: 2px solid var(--ink); padding-bottom: 14px; }
    h1 { font: 600 clamp(52px, 8vw, 96px)/.95 "Oswald", sans-serif; letter-spacing: -.01em; text-transform: uppercase; margin: 0; }
    .headline p { margin: 0 0 8px; max-width: 48ch; color: var(--muted); }
    .tools { position: sticky; top: var(--bar-h, 0px); z-index: 5; background: var(--paper); display: flex; flex-wrap: wrap; gap: 8px 18px; align-items: center; padding: 12px 0; border-bottom: 1px solid var(--rule); }
    input { font: 400 18px "Newsreader", serif; width: 300px; max-width: 100%; box-sizing: border-box; padding: 8px 12px 7px; background: var(--face); color: var(--ink); border: 2px solid var(--ink); border-radius: 0; outline: none; box-shadow: 4px 4px 0 0 var(--cyan); appearance: none; }
    input:focus-visible { box-shadow: 4px 4px 0 0 var(--cyan-deep); }
    input::placeholder { color: var(--muted); font-style: italic; }
    .rail { display: flex; flex-wrap: wrap; }
    .rail button { border: 0; background: none; padding: 0; width: 29px; height: 34px; font: 600 17px "Oswald", sans-serif; color: var(--ink); cursor: pointer; }
    .rail button:disabled { color: var(--faint); font-weight: 400; cursor: default; }
    @media (hover: hover) { .rail button:not(:disabled):hover { background: var(--cyan); } }
    .n { margin-left: auto; font: 400 11.5px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
    h2 { font: 600 30px/1 "Oswald", sans-serif; text-transform: uppercase; margin: 30px 0 14px; }
    .named { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 280px), 1fr)); gap: 14px; }
    .nm { display: flex; flex-direction: column; align-items: stretch; text-align: left; border: 0; cursor: pointer; color: var(--ink); background: var(--face); box-shadow: 0 0 0 2px var(--ink); padding: 12px 14px 12px; transition: box-shadow .15s, transform .15s; }
    .nm .k { display: flex; justify-content: space-between; align-items: baseline; font: 400 11.5px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
    .nm b { display: block; font: 600 22px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 8px 0 3px; }
    .sh { display: block; font: 400 15px/1.35 "Newsreader", serif; color: var(--muted); }
    .nm.at { box-shadow: 0 0 0 2px var(--ink), 6px 6px 0 0 var(--cyan); }
    @media (hover: hover) { .nm:hover { box-shadow: 0 0 0 2px var(--ink), 6px 6px 0 0 var(--cyan); transform: translate(-2px, -2px); } .term:hover b { color: var(--cyan-deep); } }
    .gl { columns: 4 290px; column-gap: 40px; }
    .row { break-inside: avoid; }
    .let { font: 600 64px/1 "Oswald", sans-serif; color: var(--cyan-deep); padding: 16px 0 4px; scroll-margin-top: calc(var(--bar-h, 0px) + 64px); }
    .term { display: block; width: 100%; text-align: left; border: 0; border-top: 1px solid var(--rule); background: none; color: var(--ink); cursor: pointer; padding: 9px 0 9px; }
    .term b { font: 600 17px "Oswald", sans-serif; letter-spacing: .02em; text-transform: uppercase; }
    .term i { font: 400 11.5px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); margin-left: 5px; }
    .term .sh { margin-top: 2px; }
    .term.at b { color: var(--cyan-deep); }
    .nm:focus-visible, .term:focus-visible, .rail button:focus-visible { outline: 3px solid var(--cyan-deep); outline-offset: 2px; }
    .none { padding: 40px 0; }
    @media (prefers-reduced-motion: reduce) { .nm { transition: none; } .nm:hover { transform: none; } }
    @media (max-width: 679px) {
      app-v2-head { padding: 12px 16px 10px; }
      .wide { padding: 0 16px; } .headline { margin-top: 18px; }
      .tools { gap: 8px; } input { flex: 1; width: 0; min-width: 150px; font-size: 17px; }
      .rail { order: 3; width: 100%; flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; } .rail button { flex: none; width: 32px; height: 36px; }
      .let { scroll-margin-top: calc(var(--bar-h, 0px) + 116px); font-size: 52px; }
    }
  `,
  host: { '(click)': 'panel.clicked($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class V2GlossaryComponent {
  private readonly v2 = inject(V2DataService);
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly panel = inject(PanelService);

  /** The pane stack in the URL. */
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  readonly load = resource({ params: () => this.v2.epoch(), loader: () => this.v2.tags() });
  readonly tags = signal<V2TagLine[] | null>(null);
  readonly query = signal('');
  private readonly all = computed(() => glossaryOf(this.tags() ?? [], ''));
  readonly g = computed(() => glossaryOf(this.tags() ?? [], this.query()));
  readonly open = computed(() => { const t = this.panel.top(); return t?.kind === 'tag' ? t.id : null; });
  readonly count = computed(() => {
    const a = this.all(), g = this.g();
    return this.query().trim() ? `${g.n} of ${a.n}` : `${a.named.length} styles and eras · ${a.n - a.named.length} terms`;
  });

  on(t: V2TagLine): string { return `${t.records} ${t.records === 1 ? 'record' : 'records'}`; }
  /** "#" holds the terms that start with a number; it shows only when there are some. */
  readonly rail = computed(() => (this.all().letters.some((l) => l.letter === '#') ? ['#', ...LETTERS] : LETTERS));
  anchor(letter: string): string { return `letter-${letter === '#' ? 'number' : letter}`; }
  has(letter: string): boolean { return this.g().letters.some((l) => l.letter === letter); }
  /** The route lives in the hash, so a letter is no link: the page scrolls. */
  go(letter: string): void { this.el.nativeElement.querySelector(`#${this.anchor(letter)}`)?.scrollIntoView({ block: 'start' }); }

  constructor() {
    inject(Title).setTitle('Glossary · Trane');
    effect(() => { if (this.load.hasValue()) this.tags.set(this.load.value()); });
  }
}
