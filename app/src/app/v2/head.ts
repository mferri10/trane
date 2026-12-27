// The head bar of the pages of the new version (trane-a97, trane-a109): the brand and "Board" lead to
// the home screen, "Paths" to the paths (trane-a99, trane-a111), "Players" and "Glossary" to the two ways in by the
// people and by the words (trane-a112), "About" to the method (trane-a114). "Legacy" at the right end is
// the one way into the first version (trane-a123); the brand of each legacy head leads back. The rail and the tab bar
// are legacy navigators and do not show here. On a phone the five links have a row of their own, so all are in sight.
// On a page with a column the bar closes with an ink rule. On the board the home screen sets it in its fixed top.

import { Component, inject, input } from '@angular/core';
import { MarksService } from '../core/marks.service';

@Component({
  selector: 'app-v2-head',
  template: `<a class="brand" href="#/v2" aria-label="Trane: the board">Tra<b>ne</b></a>
    <nav aria-label="The pages of the new version">
      <a href="#/v2" [class.here]="here() === 'board'" [attr.aria-current]="here() === 'board' ? 'page' : null">Board</a>
      <a href="#/v2/paths" [class.here]="here() === 'paths'" [attr.aria-current]="here() === 'paths' ? 'page' : null">Paths</a>
      <a href="#/v2/players" [class.here]="here() === 'players'" [attr.aria-current]="here() === 'players' ? 'page' : null">Players</a>
      <a href="#/v2/glossary" [class.here]="here() === 'glossary'" [attr.aria-current]="here() === 'glossary' ? 'page' : null">Glossary</a>
      <a href="#/v2/about" [class.here]="here() === 'about'" [attr.aria-current]="here() === 'about' ? 'page' : null">About</a>
    </nav>
    <span class="end"><a href="#/stops" title="The first version">Legacy</a>@if (me()) {<a href="/logout" title="Logged in as {{ me() }}">Log out</a>}</span>`,
  styles: `
    :host { display: flex; align-items: baseline; gap: 28px; border-bottom: 2px solid var(--ink); padding: 0 0 12px; }
    .brand { font: 600 30px/1 "Oswald", sans-serif; letter-spacing: .02em; text-transform: uppercase; text-decoration: none; }
    .brand b { color: var(--cyan-deep); font-weight: 600; }
    nav { display: flex; gap: 22px; min-width: 0; }
    nav a, .end a { font: 500 13px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; text-decoration: none; white-space: nowrap; }
    nav a { padding-bottom: 3px; border-bottom: 2px solid transparent; }
    nav a.here { border-color: var(--ink); }
    @media (hover: hover) { nav a:hover { border-color: var(--cyan); } }
    .end { display: flex; gap: 18px; margin-left: auto; }
    .end a { font-size: 11.5px; letter-spacing: .12em; color: var(--muted); }
    @media (hover: hover) { .end a:hover { color: var(--ink); } }
    @media (max-width: 720px) { :host { flex-wrap: wrap; gap: 8px 16px; } .brand { font-size: 24px; } nav { order: 1; flex: 0 0 100%; gap: 16px; overflow-x: auto; scrollbar-width: none; } nav a { font-size: 12px; letter-spacing: .1em; } }
  `,
})
export class V2HeadComponent {
  readonly here = input<'board' | 'record' | 'paths' | 'players' | 'glossary' | 'about'>('record');
  readonly me = inject(MarksService).loggedIn;
}
