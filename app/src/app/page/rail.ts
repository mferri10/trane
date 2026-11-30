// The rail: the navigator (docs/ux-map.md, "The rail"). On a wide window a sticky column left of the page: the
// user's overall % (trane-a76), the twelve stops (year, title), the six threads (title) and every record (year, title;
// trane-a71). The tab in view holds the open group, its heading with the tab's tally ("Stops 3/12"); the others are
// their headings alone, and a heading switches the tab. The current row is lit; a stop or an album the user marked as
// listened carries a ✓, a thread its clips marked ("2/7") and a ✓ when all are. Under 900 px it is one sticky line under
// the player bar ("1956 · Saxophone Colossus ▾") that opens the same lists as a sheet; a row closes it.
// No streak, no score, no "next" (pedagogy 11).

import { Component, computed, inject, input, signal } from '@angular/core';
import { Router } from '@angular/router';
import { DataService } from '../core/data.service';
import { MarksService } from '../core/marks.service';
import { DoneComponent } from '../shared/chips';
import { useProgress } from '../shared/progress';
import { PageService } from './page.service';
import { albumOrder, threadTally } from './pure';
import type { Tab } from './tabs';

@Component({
  selector: 'app-rail',
  imports: [DoneComponent],
  template: `
    <button type="button" class="line" (click)="open.set(!open())" [attr.aria-expanded]="open()">
      <span class="where">{{ where() }}</span><span class="caret" aria-hidden="true">▾</span>
    </button>
    <div class="lists" [class.sheet]="open()">
      @if (p(); as p) {<div class="last">Listened: <b class="num">{{ p.pct }}%</b> of Trane</div>}
      @if (tab() === 'stops') {
        <div class="group-head">Stops@if (p(); as p) {<span class="num cnt">{{ p.stops.n }}/{{ p.stops.of }}</span>}</div>
        <ol class="rows stops">
          @for (r of stops(); track r.id) {
            <li><a [href]="'#/stops/' + r.id" [attr.data-stop]="r.id" [class.on]="r.id === current()" [attr.aria-current]="r.id === current() ? 'true' : null">
              <span class="num year">{{ r.year }}</span><span class="t">{{ r.title }}<app-done [on]="marks.has('stop', r.id)"/></span></a></li>
          }
        </ol>
      } @else {<a class="group-head other" href="#/stops">Stops →</a>}
      @if (tab() === 'threads') {
        <div class="group-head">Threads@if (p(); as p) {<span class="num cnt">{{ p.clips.n }}/{{ p.clips.of }}</span>}</div>
        <ol class="rows threads">
          @for (t of threads(); track t.id) {
            <li><a [href]="'#/threads/' + t.id" [class.on]="t.id === current()" [attr.aria-current]="t.id === current() ? 'true' : null">
              <span class="t">{{ t.title }}<app-done [on]="t.done"/></span>@if (t.n && !t.done) {<span class="num cnt">{{ t.n }}/{{ t.of }}</span>}</a></li>
          }
        </ol>
      } @else {<a class="group-head other" href="#/threads">Threads →</a>}
      @if (tab() === 'albums') {
        <div class="group-head">Albums@if (p(); as p) {<span class="num cnt">{{ p.albums.n }}/{{ p.albums.of }}</span>}</div>
        <ol class="rows albums">
          @for (r of albums(); track r.id) {
            <li>@if (r.album) {<a [href]="'#/album/' + r.album" [class.on]="r.id === current()" [attr.aria-current]="r.id === current() ? 'true' : null">
              <span class="num year">{{ r.year }}</span><span class="t">{{ r.title }}<app-done [on]="marks.has('album', r.album)"/></span></a>}
              @else {<span class="row off"><span class="num year">{{ r.year }}</span><span class="t">{{ r.title }}</span></span>}</li>
          }
        </ol>
      } @else {<a class="group-head other" href="#/albums">Albums →</a>}
    </div>`,
  styles: `
    :host { display: block; min-width: 0; }
    .line { display: none; }
    .lists { font-size: 14px; }
    .last { font-size: 12px; color: var(--muted); line-height: 1.35; padding: 0 0 12px; }
    .last b { font-weight: 600; color: var(--ink); }
    .group-head { display: block; font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--muted); padding: 10px 0 6px; text-decoration: none; }
    .group-head.other { color: var(--accent); margin-top: 4px; }
    .cnt { margin-left: auto; padding-left: 8px; font-size: 11px; letter-spacing: 0; color: var(--faint); }
    .group-head { display: flex; align-items: baseline; }
    .rows { list-style: none; margin: 0; padding: 0; }
    .rows a, .rows .off { display: flex; gap: 8px; align-items: baseline; padding: 6px 8px 6px 10px; margin-left: -10px; border-left: 2px solid transparent; text-decoration: none; color: var(--muted); line-height: 1.25; }
    .rows a:hover { color: var(--ink); }
    .rows .off { color: var(--faint); }
    .rows a.on { color: var(--ink); border-left-color: var(--accent); }
    .year { font-size: 12px; flex: none; width: 32px; }
    .t { min-width: 0; }
    /* The column: sticky under the player bar, scrolling on its own when the window is short. */
    @media (min-width: 900px) {
      :host { position: sticky; top: var(--bar-h, 0px); max-height: calc(100dvh - var(--bar-h, 0px)); overflow: auto; overscroll-behavior: contain; padding: 24px 12px 24px 20px; }
    }
    /* The line: one sticky row under the bar; a tap opens the lists as a sheet. */
    @media (max-width: 899px) {
      :host { position: sticky; top: var(--bar-h, 0px); z-index: 6; height: 44px; }
      .line { display: flex; align-items: center; justify-content: space-between; gap: 10px; width: 100%; height: 44px; padding: 0 16px; border: 0; border-bottom: 1px solid var(--rule); background: var(--bg); cursor: pointer; text-align: left; font: 500 13px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--ink); }
      .where { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .caret { color: var(--muted); flex: none; }
      .lists { display: none; }
      .lists.sheet { display: block; position: fixed; left: 0; right: 0; top: calc(var(--bar-h, 0px) + 44px); bottom: 0; z-index: 29; overflow: auto; overscroll-behavior: contain; background: var(--bg); padding: 12px 16px 48px; font-size: 16px; }
      .lists.sheet .rows a, .lists.sheet .rows .off { padding: 10px 8px 10px 10px; }
      .lists.sheet .year { font-size: 14px; width: 40px; }
    }
  `,
  host: { '(click)': 'onClick($event)', '[class.open]': 'open()' },
})
export class RailComponent {
  private readonly data = inject(DataService);
  private readonly page = inject(PageService);
  private readonly router = inject(Router);
  readonly marks = inject(MarksService);
  readonly p = useProgress();
  /** The tab in view, and the current row: the block in view on the page, the open thread on the Threads tab, the
   * album's record on the album page. */
  readonly tab = input.required<Tab>();
  readonly current = input<string | null>(null);
  /** The rail sits on the page, so a stop row scrolls there. On the album page (trane-a64) a row is a plain link. */
  readonly here = input(true);
  /** The sheet on a narrow window. */
  readonly open = signal(false);

  readonly stops = computed(() => (this.data.tl()?.records || []).filter((r) => r.role === 'classic'));
  /** Every record, in the Albums tab's order (`albumOrder`, trane-a71); one without an album page is a row without a link. */
  readonly albums = computed(() => albumOrder(this.data.tl()?.records || []));
  readonly threads = computed(() => { const m = this.marks.marks(); return (this.data.lib()?.threads || []).map((th) => { const t = threadTally(th, m); return { id: th.id, title: th.title, ...t, done: !!t.of && t.n === t.of }; }); });
  /** The line's text: the current stop with its year, the open thread's title, or the tab's name. */
  readonly where = computed(() => {
    const id = this.current();
    if (this.tab() === 'stops') { const r = id ? this.stops().find((x) => x.id === id) : null; return r ? `${r.year} · ${r.title}` : 'Stops'; }
    if (this.tab() === 'albums') { const r = id ? this.albums().find((x) => x.id === id) : null; return r ? `${r.year} · ${r.title}` : 'Albums'; }
    if (this.tab() === 'about') return 'About';
    return (id && this.threads().find((x) => x.id === id)?.title) || 'Threads';
  });

  constructor() {
    // A navigation closes the sheet: a row that leaves the route, back, a tab switch.
    this.router.events.subscribe(() => { if (this.open()) this.open.set(false); });
  }

  /** A row on the page scrolls to its block with the panes kept; every other row is a plain link. */
  onClick(e: MouseEvent): void {
    const a = (e.target as HTMLElement).closest<HTMLElement>('a');
    if (!a) return;
    this.open.set(false);
    const stop = a.dataset['stop'];
    if (stop && this.tab() === 'stops' && this.here()) { e.preventDefault(); this.page.goTo(stop); }
  }
}
