// The landing at `#/`: what the app is, in four pictures and under 120 words. Every visit starts here; no flag, no
// skip. The words come from `content/landing.md` (`landing.json` in the bundle). The pictures are the real
// components with real data, and they play. One button opens the board.

import { Component, computed, effect, inject, resource } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { DataService } from '../core/data.service';
import { MdComponent } from '../shared/md';
import { BoardMiniComponent } from './board-mini';
import { LandingPairComponent, LandingStripComponent, LandingThreadComponent } from './pictures';

@Component({
  selector: 'app-landing',
  imports: [MdComponent, BoardMiniComponent, LandingPairComponent, LandingStripComponent, LandingThreadComponent],
  template: `@if (page(); as v) {
    <div class="landing">
      <header>
        <div class="brand">Tra<span>ne</span></div>
        <app-md class="lead" [text]="v.L.lead"/>
      </header>
      <div class="panes">
        @for (p of v.L.panes; track p.id) {
          <section class="pane" [attr.data-pane]="p.id">
            <div class="pic">
              @switch (p.id) {
                @case ('pairing') {@if (v.L.pairing) {<app-landing-pair [id]="v.L.pairing"/>}}
                @case ('strip') {@if (v.L.strip) {<app-landing-strip [s]="v.L.strip"/>}}
                @case ('thread') {@if (v.L.thread) {<app-landing-thread [id]="v.L.thread"/>}}
                @case ('board') {<app-board-mini [T]="v.T" [threads]="threads()"/>}
              }
            </div>
            <h2>{{ p.title }}</h2>
            <app-md class="body" [text]="p.body"/>
          </section>
        }
      </div>
      <a class="open" id="open-board" href="#/board">Open the board</a>
      <a class="page-link" href="#/stops">The page →</a>
    </div>
  } @else if (load.error(); as err) {
    <div class="loading">Something went wrong: {{ err }}</div>
  } @else {
    <div class="loading caps">Loading…</div>
  }`,
  styles: `
    :host { display: block; }
    .landing { display: grid; grid-template-rows: auto minmax(0, 1fr) auto auto; gap: 20px; min-height: calc(100dvh - var(--bar-h, 0px)); max-width: 1320px; margin: 0 auto; padding: 20px 28px 24px; }
    header { display: flex; align-items: baseline; gap: 28px; flex-wrap: wrap; }
    .brand { font: 600 44px/1 "Oswald", sans-serif; text-transform: uppercase; flex: none; }
    .brand span { color: var(--accent); }
    .lead { font-size: 19px; line-height: 1.4; max-width: 60ch; }
    .panes { display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; gap: 20px; min-height: 0; }
    .pane { display: grid; grid-template-rows: minmax(0, 1fr) auto auto; gap: 6px; min-height: 0; min-width: 0; padding: 16px 18px; background: var(--surface); border: 1px solid var(--rule); border-radius: 8px; box-shadow: var(--shadow); }
    .pic { min-height: 0; min-width: 0; display: grid; align-content: center; overflow: hidden; }
    h2 { font: 600 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; margin: 8px 0 0; color: var(--ink); }
    .body { font-size: 16px; line-height: 1.45; color: var(--muted); }
    .open { justify-self: center; display: inline-flex; align-items: center; min-height: 56px; padding: 0 40px; border-radius: 999px; background: var(--ink); color: var(--bg); text-decoration: none;
      font: 600 16px "Oswald", sans-serif; letter-spacing: .16em; text-transform: uppercase; }
    .page-link { justify-self: center; margin-top: -8px; color: var(--muted); text-decoration: none; font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; }
    @media (max-width: 679px) {
      .landing { min-height: 0; padding: 16px 16px 24px; gap: 16px; }
      header { gap: 8px; }
      .brand { font-size: 36px; }
      .lead { font-size: 17px; }
      .panes { grid-template-columns: 1fr; grid-template-rows: none; gap: 14px; }
      .pane { padding: 14px; }
      .open { width: 100%; justify-content: center; }
    }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }
  `,
})
export class LandingComponent {
  private readonly data = inject(DataService);
  private readonly title = inject(Title);

  // The words and the board's index load together; the library is already in.
  readonly load = resource({ loader: async () => { const [L, T] = await Promise.all([this.data.landing(), this.data.timeline()]); return { L, T }; } });
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly threads = computed(() => this.data.lib()?.threads || []);

  constructor() {
    effect(() => { this.page(); this.title.setTitle('Trane'); });
  }
}
