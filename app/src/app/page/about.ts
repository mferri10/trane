// The About tab at `#/about?p=<panes>` (docs/ux-map.md, "The About tab"; trane-a84). A short head (the brand, the tab
// bar, one line), then two parts. The manifesto: the lead and its four sections, open, each with its picture
// (`manifesto-pictures.ts`; on the page head until trane-a84). How a track is annotated: the lead and one step per
// section of `content/about.md`, from the recording to the note, each with a picture drawn from the evidence of the
// one track the file names (`about-pictures.ts`). The rail and the panel dock beside it as on the other tabs.

import { Component, DestroyRef, computed, inject, input, resource } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { DataService } from '../core/data.service';
import { MdComponent } from '../shared/md';
import { PanelComponent } from '../panel/panel';
import { PanelService, parsePane } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { AboutPicComponent, type AboutTrack } from './about-pictures';
import { LandingPairComponent, LandingStripComponent, LandingThreadComponent, StopsMiniComponent } from './manifesto-pictures';
import { RailComponent } from './rail';
import { TabsComponent } from './tabs';

@Component({
  selector: 'app-about',
  imports: [AboutPicComponent, LandingPairComponent, LandingStripComponent, LandingThreadComponent, MdComponent, PanelComponent, RailComponent, StopsMiniComponent, TabsComponent],
  template: `
    <app-rail tab="about"/>
    <div class="page">
      @if (v(); as v) {
        <header class="head">
          <a class="brand" href="#/" aria-label="Trane: the new version">Tra<span>ne</span></a>
          <app-tabs tab="about"/>
          <p class="lead">What Trane is for, and how its notes are made.</p>
        </header>
        <section class="part manifesto" aria-labelledby="about-manifesto">
          <h1 id="about-manifesto">The manifesto</h1>
          <app-md class="part-lead" [text]="v.L.lead"/>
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
        </section>
        <section class="part annotate" aria-labelledby="about-annotate">
          <h1 id="about-annotate">How a track is annotated</h1>
          <app-md class="part-lead" [text]="v.A.lead"/>
          <ol class="steps">
            @for (s of v.A.steps; track s.id; let i = $index) {
              <li class="step" [attr.data-step]="s.id">
                <span class="stop num" aria-hidden="true">{{ i + 1 }}</span>
                <div class="words">
                  <h2>{{ s.title }}</h2>
                  <app-md class="body" [text]="s.body"/>
                </div>
                <div class="pic">
                  @if (track(); as t) {<app-about-pic [step]="s.id" [v]="t"/>}
                  @else if (trackLoad.error()) {<div class="muted small">The evidence of this track is not here.</div>}
                  @else {<div class="muted small caps">Loading…</div>}
                </div>
              </li>
            }
          </ol>
        </section>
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
    .page { grid-area: page; display: grid; gap: 22px; max-width: 1100px; margin: 0 auto; padding: 20px 28px 120px; min-width: 0; box-sizing: border-box; width: 100%; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    .head { display: grid; gap: 14px; padding: 8px 0 6px; }
    .brand { font: 600 44px/1 "Oswald", sans-serif; text-transform: uppercase; text-decoration: none; }
    .brand span { color: var(--accent); }
    .lead { font-size: 19px; line-height: 1.4; max-width: 60ch; margin: 0; }
    .part { display: grid; gap: 14px; min-width: 0; }
    .part h1 { font: 600 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; margin: 18px 0 0; padding-bottom: 8px; border-bottom: 1px solid var(--rule); color: var(--ink); }
    .part-lead { font-size: 18px; line-height: 1.45; max-width: 62ch; }
    /* The manifesto's four sections as cards: picture, heading, words; two by two, one column on a phone. */
    .sections { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
    .pane { display: grid; grid-template-rows: auto auto 1fr; gap: 6px; min-width: 0; padding: 16px 18px; background: var(--surface); border: 1px solid var(--rule); border-radius: 8px; box-shadow: var(--shadow); }
    .pane .pic { min-width: 0; display: grid; align-content: center; overflow: hidden; }
    h2 { font: 600 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; margin: 8px 0 0; color: var(--ink); }
    .body { font-size: 16px; line-height: 1.45; color: var(--muted); }
    /* The steps: a route of numbered stops down the left, the words, then the picture beside them. */
    .steps { list-style: none; margin: 0; padding: 0; display: grid; gap: 0; position: relative; }
    .steps::before { content: ""; position: absolute; left: 15px; top: 16px; bottom: 16px; width: 2px; background: var(--accent); opacity: .45; }
    .step { position: relative; display: grid; grid-template-columns: 32px minmax(0, 5fr) minmax(0, 7fr); gap: 4px 20px; align-items: start; padding: 14px 0 22px; }
    .stop { position: relative; z-index: 1; width: 32px; height: 32px; border-radius: 50%; display: grid; place-items: center; background: var(--bg); border: 2px solid var(--accent); color: var(--accent); font: 600 14px "Oswald", sans-serif; box-sizing: border-box; }
    .words { min-width: 0; }
    .words h2 { margin-top: 6px; }
    .words .body { margin-top: 6px; }
    .step .pic { min-width: 0; padding: 12px 14px; background: var(--surface); border: 1px solid var(--rule); border-radius: 8px; box-shadow: var(--shadow); }
    /* The digest is wide: on a wide window its picture runs under the words, across both columns. */
    @media (min-width: 900px) { .step[data-step="reading"] .pic { grid-column: 2 / 4; margin-top: 10px; } }
    .small { font-size: 13px; }
    @media (max-width: 899px) {
      .step { grid-template-columns: 32px minmax(0, 1fr); }
      .step .pic { grid-column: 2; }
    }
    @media (max-width: 679px) {
      :host, :host(.panel-open) { grid-template-columns: minmax(0, 1fr) 0; }
      .page { padding: 16px 16px 120px; gap: 16px; }
      .brand { font-size: 36px; }
      .lead { font-size: 17px; }
      .part-lead { font-size: 16px; }
      .sections { grid-template-columns: 1fr; gap: 14px; }
      .pane { padding: 14px; }
      .step { gap: 4px 12px; }
      .step .pic { padding: 10px; }
    }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }
  `,
  host: { '(click)': 'onClick($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class AboutComponent {
  private readonly data = inject(DataService);
  private readonly router = inject(Router);
  readonly panel = inject(PanelService);

  /** The pane stack. */
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  readonly load = resource({
    loader: async () => {
      const [L, T, A] = await Promise.all([this.data.landing(), this.data.timeline(), this.data.about()]);
      return { L, T, A };
    },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));

  /** The one track of the steps' pictures: the album, its analysis and evidence, the note and the excerpt. */
  readonly trackLoad = resource({
    params: () => this.v()?.A,
    loader: async ({ params: about }): Promise<AboutTrack> => {
      if (!about.album || !about.track) throw new Error('no track');
      const a = await this.data.album(about.album);
      const t = a.tracks.find((x) => x.id === about.track);
      if (!t) throw new Error(`no such track ${about.album}/${about.track}`);
      const [an, ev] = await Promise.all([this.data.analysis(a.id, t.id), this.data.evidence(a.id, t.id)]);
      return { about, a, t, an, ev, n: t.notes.find((x) => x.id === about.note) ?? null, ex: a.literature?.find((x) => x.id === about.excerpt) ?? null };
    },
  });
  readonly track = computed(() => (this.trackLoad.hasValue() ? this.trackLoad.value() : null));

  constructor() {
    const title = inject(Title);
    title.setTitle('About · Trane');
    // RouteService keeps this tab's scroll (a pane written to the URL must not move it): the entry starts at the top.
    window.scrollTo({ top: 0, behavior: 'instant' });
    inject(DestroyRef).onDestroy(() => title.setTitle('Trane'));
  }

  /** A stop cover of the manifesto (`data-go`) opens its block on the page; a pane link opens the pane. */
  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-go],[data-pane],[data-pop]');
    if (!el) return;
    const go = el.dataset['go'], pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'];
    if (go) { e.preventDefault(); void this.router.navigate(['/stops', go]); }
    else if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }
}
