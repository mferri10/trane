// The landing at `#/` (trane-a97): two doors. Marco: "I don't want to throw the existing version in the trash. So the
// landing page of the app will be a screen where one could go on the "legacy" version or the "new" version."
// The legacy door opens `#/stops`, which was the same page as `#/` before: no legacy route moved (pre-brief q1 A).
// An old link to `#/` that carries a pane stack (`#/?p=text:intro`) is a link into the legacy page: it lands there.

import { Component, effect, inject, input } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { MarksService } from '../core/marks.service';

@Component({
  selector: 'app-landing',
  template: `
    <h1 class="brand">Tra<span>ne</span></h1>
    <nav class="doors" aria-label="The two versions">
      <a class="door" href="#/stops"><span class="k">Legacy</span><span class="go" aria-hidden="true">→</span></a>
      <a class="door" href="#/v2"><span class="k">New</span><span class="go" aria-hidden="true">→</span></a>
    </nav>
    @if (me()) {<a class="out" href="/logout" title="Logged in as {{ me() }}">Log out</a>}
  `,
  styles: `
    :host { display: grid; justify-items: center; align-content: center; gap: 36px; min-height: calc(100dvh - var(--bar-h, 0px)); padding: 32px 20px; box-sizing: border-box; }
    .brand { font: 600 clamp(64px, 18vw, 132px)/.9 "Oswald", sans-serif; text-transform: uppercase; margin: 0; }
    .brand span { color: var(--accent); }
    .doors { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; width: min(720px, 100%); }
    .door { display: flex; justify-content: space-between; align-items: flex-end; aspect-ratio: 4 / 3; padding: 20px 22px; border: 2px solid var(--ink); border-radius: 6px; background: var(--surface); text-decoration: none; box-shadow: var(--shadow); }
    .door:hover, .door:focus-visible { background: var(--ink); color: var(--bg); }
    .k { font: 600 clamp(28px, 6vw, 44px)/1 "Oswald", sans-serif; text-transform: uppercase; }
    .go { font: 400 28px/1 "Oswald", sans-serif; color: var(--accent); }
    .door:hover .go, .door:focus-visible .go { color: inherit; }
    .out { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--faint); text-decoration: none; }
    @media (max-width: 520px) { .doors { grid-template-columns: 1fr; } .door { aspect-ratio: 3 / 1; } }
  `,
})
export class LandingComponent {
  private readonly router = inject(Router);
  readonly me = inject(MarksService).loggedIn;
  /** A pane stack in the URL: the link is older than the doors and means the legacy page. */
  readonly p = input<string>();

  constructor() {
    inject(Title).setTitle('Trane');
    effect(() => { if (this.p()) void this.router.navigate(['/stops'], { queryParamsHandling: 'preserve', replaceUrl: true }); });
  }
}
