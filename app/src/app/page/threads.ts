// The Threads tab at `#/threads` and `#/threads/<id>?p=<panes>` (docs/ux-map.md, "The Threads tab"). A short head
// (the brand, the tab bar, the manifesto's thread line: pre-brief q1 B), then the six threads as a list: title,
// concept chip, clip count, intro. `#/threads/<id>` unfolds that thread in place to its clips; the others fold; back
// folds it, since the URL drives the fold. The rail and the panel dock beside it as on the page. The pane stack is
// `?p=`, as on the page. The document title is the open thread's.

import { Component, DestroyRef, ElementRef, afterRenderEffect, computed, effect, inject, input, resource, untracked } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { DataService } from '../core/data.service';
import { MarksService } from '../core/marks.service';
import { ChipsComponent, DoneComponent } from '../shared/chips';
import { MdComponent } from '../shared/md';
import { PanelComponent } from '../panel/panel';
import { PanelService, parsePane } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { threadTally } from './pure';
import { ProgressComponent } from '../shared/progress';
import { RailComponent } from './rail';
import { TabsComponent } from './tabs';
import { ThreadClipsComponent } from './thread-clips';

@Component({
  selector: 'app-threads',
  imports: [ChipsComponent, DoneComponent, MdComponent, PanelComponent, ProgressComponent, RailComponent, TabsComponent, ThreadClipsComponent],
  template: `
    <app-rail tab="threads" [current]="id() || null"/>
    <div class="page">
      @if (v(); as v) {
        <header class="head">
          <a class="brand" href="#/" aria-label="Trane: the new version">Tra<span>ne</span></a>
          <app-tabs tab="threads"/>
          @if (v.line) {<p class="lead">{{ v.line }}</p>}
          <app-progress tab="threads"/>
        </header>
        <ol class="list">
          @for (t of threads(); track t.id) {
            <li class="thread-row" [attr.data-id]="t.id" [class.open]="t.id === id()">
              <a class="row-head" [href]="t.id === id() ? '#/threads' : '#/threads/' + t.id" [attr.aria-expanded]="t.id === id()">
                <h2>{{ t.title }}<app-done [on]="t.done"/></h2>
                <span class="meta caps muted">@if (t.n) {<span class="num">{{ t.n }}</span> of }{{ t.clips.length }} clips@if (t.n) { listened}</span>
              </a>
              <app-chips [ids]="[t.concept]"/>
              @if (t.intro) {<app-md class="intro" [text]="t.intro"/>}
              @if (t.id === id()) {<app-thread-clips [id]="t.id"/>}
            </li>
          }
        </ol>
      } @else if (load.error(); as err) {
        <div class="loading">Something went wrong: {{ err }}</div>
      } @else {
        <div class="loading caps">Loading…</div>
      }
    </div>
    <app-panel/>
  `,
  styles: `
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "rail panel" "page panel"; grid-template-rows: auto minmax(0, 1fr); align-items: start; --rail-h: 44px; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    @media (min-width: 900px) {
      :host { grid-template-columns: 168px minmax(0, 1fr) 0; grid-template-areas: "rail page panel"; grid-template-rows: minmax(0, 1fr); --rail-h: 0px; }
      :host(.panel-open) { grid-template-columns: 168px minmax(0, 1fr) var(--panel-w, 33%); }
    }
    app-rail { grid-area: rail; }
    .page { grid-area: page; display: grid; gap: 18px; max-width: 900px; margin: 0 auto; padding: 20px 28px 120px; min-width: 0; box-sizing: border-box; width: 100%; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    .head { display: grid; gap: 14px; padding: 8px 0 6px; }
    .brand { font: 600 44px/1 "Oswald", sans-serif; text-transform: uppercase; text-decoration: none; }
    .brand span { color: var(--accent); }
    .lead { font-size: 19px; line-height: 1.4; max-width: 60ch; margin: 0; }
    .list { list-style: none; margin: 0; padding: 0; display: grid; gap: 14px; }
    .thread-row { padding: 20px 28px 24px; border: 1px solid var(--rule); border-radius: 10px; background: var(--surface); box-shadow: var(--shadow); scroll-margin-top: calc(var(--bar-h, 0px) + var(--rail-h, 0px) + 16px); }
    .thread-row.open { border-color: color-mix(in srgb, var(--accent) 55%, var(--rule)); }
    .row-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px 16px; text-decoration: none; color: inherit; }
    .row-head h2 { font: 600 28px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 0; }
    .meta { font-size: 12px; }
    app-chips { margin-top: 10px; }
    .intro { margin-top: 10px; color: var(--muted); font-size: 16px; }
    .thread-row.open .intro { color: var(--ink); }
    app-thread-clips { display: block; margin-top: 8px; }
    @media (max-width: 679px) {
      :host, :host(.panel-open) { grid-template-columns: minmax(0, 1fr) 0; }
      .page { padding: 16px 16px 120px; gap: 14px; }
      .brand { font-size: 36px; }
      .lead { font-size: 17px; }
      .thread-row { padding: 16px 16px 20px; border-radius: 8px; }
    }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }
  `,
  host: { '(click)': 'onClick($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class ThreadsComponent {
  private readonly data = inject(DataService);
  private readonly marks = inject(MarksService);
  readonly panel = inject(PanelService);
  private readonly title = inject(Title);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  /** The URL: the open thread, the pane stack. */
  readonly id = input<string>();
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  // The library, the timeline (the stops behind the clips, the rail's rows) and the manifesto's thread line, once.
  readonly load = resource({
    loader: async () => {
      const [lib, , L] = await Promise.all([this.data.loadLibrary(), this.data.timeline(), this.data.landing()]);
      return { lib, line: L.panes.find((s) => s.id === 'thread')?.body || '' };
    },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly threads = computed(() => { const m = this.marks.marks(); return (this.v()?.lib.threads || []).map((th) => { const t = threadTally(th, m); return { ...th, n: t.n, done: !!t.of && t.n === t.of }; }); });

  private entered = false;

  constructor() {
    // The URL names a thread: scroll its row into view once it is rendered. Instant on entry, smooth within the tab.
    afterRenderEffect(() => {
      const id = this.id() || null, v = this.v();
      untracked(() => {
        if (!v) return;
        const first = !this.entered;
        this.entered = true;
        if (!id) return;
        const el = this.host.nativeElement.querySelector<HTMLElement>(`.thread-row[data-id="${CSS.escape(id)}"]`);
        if (el) el.scrollIntoView({ behavior: first ? 'instant' : 'smooth', block: 'start' });
      });
    });
    effect(() => {
      const id = this.id(), th = id ? this.v()?.lib.threads.find((x) => x.id === id) : null;
      this.title.setTitle(th ? `${th.title} · Trane` : 'Threads · Trane');
    });
    inject(DestroyRef).onDestroy(() => this.title.setTitle('Trane'));
  }

  /** The pane links: a concept chip goes through the sheet service; anything with `data-pane` or `data-pop` is the panel's. */
  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-pane],[data-pop]');
    if (!el) return;
    const pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'];
    if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }
}
