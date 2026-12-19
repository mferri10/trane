// The small head of the pages of the new version (trane-a97): the brand leads to the two doors, "Records" to the home
// screen, "Paths" to the list of the paths (trane-a99).
// The rail and the tab bar are legacy navigators and do not show here.

import { Component, inject, input } from '@angular/core';
import { MarksService } from '../core/marks.service';

@Component({
  selector: 'app-v2-head',
  template: `<a class="brand" href="#/" aria-label="Trane: the two doors">Tra<span>ne</span></a>
    <a class="nav" href="#/v2" [class.on]="here() === 'records'" [attr.aria-current]="here() === 'records' ? 'page' : null">Records</a>
    <a class="nav" href="#/v2/paths" [class.on]="here() === 'paths'" [attr.aria-current]="here() === 'paths' ? 'page' : null">Paths</a>
    @if (me()) {<a class="out" href="/logout" title="Logged in as {{ me() }}">Log out</a>}`,
  styles: `
    :host { display: flex; align-items: baseline; gap: 22px; border-bottom: 1px solid var(--rule); padding: 0 0 8px; }
    .brand { font: 600 28px/1 "Oswald", sans-serif; text-transform: uppercase; text-decoration: none; }
    .brand span { color: var(--accent); }
    .nav, .out { text-decoration: none; color: var(--muted); font: 500 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; padding: 8px 0; }
    .nav.on { color: var(--ink); }
    .out { margin-left: auto; font-size: 12px; color: var(--faint); }
  `,
  host: { role: 'navigation', 'aria-label': 'The new version' },
})
export class V2HeadComponent {
  readonly here = input<'records' | 'record' | 'paths' | 'path'>('record');
  readonly me = inject(MarksService).loggedIn;
}
