// The tab bar under the brand: Stops | Threads | Albums (trane-a71) | About (trane-a84). The tab in view is lit; the album page lights Albums. It is the second switch for the move the rail
// makes with the heading of its closed group.

import { Component, inject, input } from '@angular/core';
import { MarksService } from '../core/marks.service';

export type Tab = 'stops' | 'threads' | 'albums' | 'about';

@Component({
  selector: 'app-tabs',
  template: `<a href="#/stops" [class.on]="tab() === 'stops'" [attr.aria-current]="tab() === 'stops' ? 'page' : null">Stops</a><a href="#/threads" [class.on]="tab() === 'threads'" [attr.aria-current]="tab() === 'threads' ? 'page' : null">Threads</a><a href="#/albums" [class.on]="tab() === 'albums'" [attr.aria-current]="tab() === 'albums' ? 'page' : null">Albums</a><a href="#/about" [class.on]="tab() === 'about'" [attr.aria-current]="tab() === 'about' ? 'page' : null">About</a>@if (me()) {<a class="out" href="/logout" title="Logged in as {{ me() }}">Log out</a>}`,
  styles: `
    :host { display: flex; gap: 24px; border-bottom: 1px solid var(--rule); }
    a { padding: 8px 0 10px; text-decoration: none; color: var(--muted); font: 500 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; border-bottom: 2px solid transparent; margin-bottom: -1px; }
    a.on { color: var(--ink); border-bottom-color: var(--ink); }
    a.out { margin-left: auto; font-size: 12px; color: var(--faint); }
  `,
  host: { role: 'navigation', 'aria-label': 'Tabs' },
})
export class TabsComponent {
  readonly tab = input.required<Tab>();
  // The logged-in name; null when the login is off (the home service) or not known yet.
  readonly me = inject(MarksService).loggedIn;
}
