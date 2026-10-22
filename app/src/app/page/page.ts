// The page: one vertical surface at `#/`, `#/stops` and `#/stops/<id>` (docs/ux-map.md, "The path"). The manifesto is its
// head; the twelve stops follow in recording order, one block each, with an era header where an era begins. The
// split pane docks beside the page on a desktop (sticky under the player bar) and is the bottom sheet on a phone; it
// holds every long text. The document scrolls. The URL follows the scroll: the block that holds the point a third
// down the viewport names it (`#/stops/<id>`, replacing the entry); a link to `#/stops/<id>` scrolls to its block. The
// pane stack is `?p=`. `?open=` lists the unfolded record cards (trane-a56): the blocks read it, a
// toggle on a card pushes an entry with the new list, so back folds the card. The intro essay
// opens in the pane from one line in the head (op1 A: the essay stays, read from the pane, the head is the
// manifesto alone). Each manifesto section has its picture above the words (trane-a61, `manifesto-pictures.ts`). A return scrolls up to the earlier block and pushes its URL (op3 A). The rail (trane-a57) is
// the column left of the page on a wide window and one sticky line under the bar below 900 px; the tab bar under
// the brand switches to the Threads tab.

import { Component, DestroyRef, ElementRef, afterNextRender, afterRenderEffect, computed, effect, inject, input, resource, untracked } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { ActivatedRoute, Router } from '@angular/router';
import { DataService } from '../core/data.service';
import { TraceService } from '../core/trace.service';
import { MdComponent } from '../shared/md';
import { PanelComponent } from '../panel/panel';
import { PanelService, parsePane } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { splitAt } from '../shared/at';
import { PageService } from './page.service';
import { LandingPairComponent, LandingStripComponent, LandingThreadComponent, StopsMiniComponent } from './manifesto-pictures';
import { RailComponent } from './rail';
import { StopBlockComponent } from './stop-block';
import { TabsComponent } from './tabs';
import { currentBlock, formatOpen, pageItems, pageUrl, parseOpen, stopOf, toggleOpen, type BlockRect } from './pure';
import type { Stop } from '../core/types';

@Component({
  selector: 'app-page',
  imports: [LandingPairComponent, LandingStripComponent, LandingThreadComponent, MdComponent, PanelComponent, RailComponent, StopBlockComponent, StopsMiniComponent, TabsComponent],
  template: `
    <app-rail tab="stops" [current]="page.current()"/>
    <div class="page">
      @if (v(); as v) {
        <header class="head">
          <div class="brand">Tra<span>ne</span></div>
          <app-tabs tab="stops"/>
          <app-md class="lead" [text]="v.L.lead"/>
          <div class="sections">
            @for (s of v.L.panes; track s.id) {
              <section class="pane" [attr.data-section]="s.id">
                <div class="pic">
                  @switch (s.id) {
                    @case ('pairing') {@if (v.L.pairing) {<app-landing-pair [id]="v.L.pairing"/>}}
                    @case ('strip') {@if (v.L.strip) {<app-landing-strip [s]="v.L.strip"/>}}
                    @case ('thread') {@if (v.L.thread) {<app-landing-thread [id]="v.L.thread"/>}}
                    @case ('page') {<app-stops-mini [records]="v.T.records" [eras]="v.T.eras"/>}
                  }
                </div>
                <h2>{{ s.title }}</h2>
                <app-md class="body" [text]="s.body"/>
              </section>
            }
          </div>
          <button type="button" class="intro" data-pane="text:intro">Read the intro →</button>
        </header>
        @for (it of items(); track it.kind === 'era' ? 'era:' + it.era.id : it.r.id) {
          @if (it.kind === 'era') {
            <button type="button" class="era" [class.empty]="it.empty" [attr.data-pane]="'text:' + it.era.id">
              <span class="num">{{ it.era.from }}@if (it.era.to !== it.era.from) {–{{ it.era.to ?? '' }}}</span> {{ it.era.title }}@if (it.empty) { <span class="muted">· no stop yet</span>}
            </button>
          } @else {
            <app-stop-block class="block" [attr.data-id]="it.r.id" [v]="v.stops.get(it.r.id)!" [heard]="heard()" [byId]="byId()" [current]="it.r.id === page.current()" [open]="openSet()"/>
          }
        }
      } @else if (load.error(); as err) {
        <div class="loading">Something went wrong: {{ err }}</div>
      } @else {
        <div class="loading caps">Loading…</div>
      }
    </div>
    <app-panel/>
  `,
  styles: `
    /* Three columns on a wide window: the rail, the page, the panel. Below 900 px the rail is a line over the page
       (--rail-h: the sticky era headers and the blocks' scroll margin sit under it). */
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "rail panel" "page panel"; grid-template-rows: auto minmax(0, 1fr); align-items: start; --rail-h: 44px; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    @media (min-width: 900px) {
      :host { grid-template-columns: 168px minmax(0, 1fr) 0; grid-template-areas: "rail page panel"; grid-template-rows: minmax(0, 1fr); --rail-h: 0px; }
      :host(.panel-open) { grid-template-columns: 168px minmax(0, 1fr) var(--panel-w, 33%); }
    }
    app-rail { grid-area: rail; }
    .page { grid-area: page; display: grid; gap: 22px; max-width: 1100px; margin: 0 auto; padding: 20px 28px 120px; min-width: 0; box-sizing: border-box; width: 100%; }
    app-panel { grid-area: panel; }
    /* The pane: a sticky dock beside the page on a desktop; on a phone the panel's own rule makes it the bottom sheet. */
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    .head { display: grid; gap: 14px; padding: 8px 0 18px; }
    .brand { font: 600 44px/1 "Oswald", sans-serif; text-transform: uppercase; }
    .brand span { color: var(--accent); }
    .lead { font-size: 19px; line-height: 1.4; max-width: 60ch; }
    /* The four sections as the landing's cards (trane-a48): picture, heading, words; two by two, one column on a phone. */
    .sections { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
    .pane { display: grid; grid-template-rows: auto auto 1fr; gap: 6px; min-width: 0; padding: 16px 18px; background: var(--surface); border: 1px solid var(--rule); border-radius: 8px; box-shadow: var(--shadow); }
    .pic { min-width: 0; display: grid; align-content: center; overflow: hidden; }
    .pane h2 { font: 600 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; margin: 8px 0 0; color: var(--ink); }
    .pane .body { font-size: 16px; line-height: 1.45; color: var(--muted); }
    .intro { justify-self: start; border: 0; background: none; padding: 6px 0; cursor: pointer; color: var(--accent); font: 500 13px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; }
    .era { position: sticky; top: calc(var(--bar-h, 0px) + var(--rail-h, 0px)); z-index: 3; text-align: left; border: 0; border-bottom: 1px solid var(--rule); background: var(--bg); padding: 14px 0 8px; margin-top: 18px; cursor: pointer; font: 500 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--ink); }
    .era .num { color: var(--muted); margin-right: 10px; }
    .era.empty { color: var(--muted); }
    @media (max-width: 679px) {
      :host, :host(.panel-open) { grid-template-columns: minmax(0, 1fr) 0; }
      .page { padding: 16px 16px 120px; gap: 16px; }
      .brand { font-size: 36px; }
      .lead { font-size: 17px; }
      .sections { grid-template-columns: 1fr; gap: 14px; }
      .pane { padding: 14px; }
    }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }
  `,
  host: { '(click)': 'onClick($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()', '(window:scroll)': 'onScroll()', '(window:resize)': 'onScroll()' },
})
export class PageComponent {
  private readonly data = inject(DataService);
  private readonly trace = inject(TraceService);
  readonly panel = inject(PanelService);
  readonly page = inject(PageService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly title = inject(Title);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  /** The URL: the stop in view, the unfolded records (trane-a56), the pane stack. */
  readonly id = input<string>();
  readonly open = input<string>();
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());
  readonly openSet = computed(() => new Set(parseOpen(this.open())));

  // The manifesto, the timeline and every stop load together, once: the page renders whole, so a scroll is exact.
  readonly load = resource({
    loader: async () => {
      const [L, T] = await Promise.all([this.data.landing(), this.data.timeline()]);
      const classics = T.records.filter((r) => r.role === 'classic');
      const stops = new Map<string, Stop>((await Promise.all(classics.map((r) => this.data.stop(r.id)))).map((s) => [s.id, s]));
      return { L, T, stops };
    },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly items = computed(() => { const v = this.v(); return v ? pageItems(v.T.records, v.T.eras) : []; });
  readonly byId = computed(() => new Map((this.v()?.T.records || []).map((r) => [r.id, r])));
  // The trace: the shared service reloads it after every full track heard, so the marks follow the listening.
  readonly heard = this.trace.heard;

  /** The stops this page wrote to the URL itself (null: the head), still in flight: the URL effect does not scroll to
   * them. A fast scroll writes several before the router answers the first; the last one wins and clears the rest. */
  private readonly written = new Set<string | null>();
  private entered = false;
  private raf = 0;

  constructor() {
    // The URL names a block: scroll to it, once the blocks are rendered. Instant on entry, smooth within the page.
    afterRenderEffect(() => {
      const id = this.id() || null, v = this.v();
      untracked(() => {
        if (!v) return;
        if (this.written.has(id)) { this.written.clear(); return; }
        const first = !this.entered;
        this.entered = true;
        if (id) { this.page.current.set(id); this.scrollTo(id, !first); }
        else if (first) this.follow();
      });
    });
    // Someone outside asked for a block (a return, the rail of trane-a57): go there and push its URL.
    effect(() => {
      const w = this.page.wanted();
      untracked(() => { if (w && this.v()) this.go(w.id); });
    });
    effect(() => {
      const id = this.page.current(), v = this.v();
      this.title.setTitle(id && v ? `${v.stops.get(id)?.classic.title || id} · Trane` : 'Trane');
    });
    afterNextRender(() => this.ro.observe(this.host.nativeElement.querySelector('.page')!));
    inject(DestroyRef).onDestroy(() => { this.ro.disconnect(); if (this.raf) cancelAnimationFrame(this.raf); this.page.current.set(null); });
  }

  /* ---------------- scroll and URL ---------------- */

  onScroll(): void {
    if (this.raf || !this.v()) return;
    this.raf = requestAnimationFrame(() => { this.raf = 0; this.follow(); });
  }

  private rects(): BlockRect[] {
    return [...this.host.nativeElement.querySelectorAll<HTMLElement>('.block[data-id]')].map((el) => { const r = el.getBoundingClientRect(); return { id: el.dataset['id']!, top: r.top, bottom: r.bottom }; });
  }

  /** The block a third down the viewport is current; the URL follows, replacing the entry. */
  private follow(): void {
    const bar = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--bar-h')) || 0;
    const rects = this.rects(), id = currentBlock(rects, bar + (window.innerHeight - bar) / 3);
    this.anchor = id ? { id, top: rects.find((b) => b.id === id)!.top } : null;
    if (id === this.page.current()) return;
    this.page.current.set(id);
    if (id !== (this.id() || null)) this.navigate(id, true);
  }

  /** Where the current block's top was at the last scroll: the page column changes width (the pane opens, closes or
   * is resized) and everything above reflows, so the block is put back where it was. The reader does not lose the line. */
  private anchor: { id: string; top: number } | null = null;
  private pageW = 0;
  private readonly ro = new ResizeObserver((entries) => {
    const w = entries[0].contentRect.width;
    if (w === this.pageW) return;
    const was = this.pageW;
    this.pageW = w;
    const a = this.anchor;
    if (!was || !a) return;
    const el = this.host.nativeElement.querySelector<HTMLElement>(`.block[data-id="${CSS.escape(a.id)}"]`);
    if (el) { const dy = el.getBoundingClientRect().top - a.top; if (Math.abs(dy) > 1) window.scrollBy(0, dy); }
  });

  private navigate(id: string | null, replace: boolean, unfold: string[] = []): void {
    this.written.add(id);
    const open = parseOpen(this.open());
    const u = pageUrl(id, { open: formatOpen([...open, ...unfold.filter((x) => !open.includes(x))]), p: this.p() });
    void this.router.navigate(u.commands, { queryParams: u.queryParams, replaceUrl: replace });
  }

  private scrollTo(id: string, smooth: boolean): void {
    const el = this.host.nativeElement.querySelector<HTMLElement>(`.block[data-id="${CSS.escape(id)}"]`);
    if (el) el.scrollIntoView({ behavior: smooth ? 'smooth' : 'instant', block: 'start' });
  }

  /** Unfold or fold a record card: an entry in the history with the new `open` list; the stop in the URL stays. */
  toggleOpen(record: string): void {
    const u = pageUrl(this.id() || null, { open: formatOpen(toggleOpen(parseOpen(this.open()), record)), p: this.p() });
    void this.router.navigate(u.commands, { queryParams: u.queryParams });
  }

  /** Go to a block: an entry in the history, and the scroll. `unfold` names records to open on the way. */
  go(id: string, unfold: string[] = []): void {
    if (!this.v()?.stops.has(id)) return;
    this.page.current.set(id);
    this.navigate(id, false, unfold);
    this.scrollTo(id, true);
  }

  /* ---------------- taps ---------------- */

  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-go],[data-pane],[data-pop],[data-open],a,button');
    if (!el || (el.tagName === 'A' && !el.dataset['go'])) return;
    const go = el.dataset['go'], pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'], open = el.dataset['open'];
    if (open) { this.toggleOpen(open); return; }
    // A pane link names a record or a track (`<record>` or `<record>:<track>`): on the page it is the block of that
    // record's stop, with the panes kept. A link with an href ("In the stops →" on a thread card, a record line in a
    // pane) is taken here too; the records its `?open=` names unfold with the scroll.
    if (go) {
      e.preventDefault();
      const stop = stopOf(this.v()?.T.records || [], splitAt(go).record || '');
      const open = parseOpen(new URLSearchParams((el.getAttribute('href') || '').split('?')[1] || '').get('open'));
      if (stop) this.go(stop, open);
    }
    if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }
}
