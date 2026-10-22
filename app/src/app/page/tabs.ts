// The tab bar under the brand: Stops | Threads. The tab in view is lit. It is the second switch for the move the rail
// makes with the heading of its closed group.

import { Component, input } from '@angular/core';

export type Tab = 'stops' | 'threads';

@Component({
  selector: 'app-tabs',
  template: `<a href="#/stops" [class.on]="tab() === 'stops'" [attr.aria-current]="tab() === 'stops' ? 'page' : null">Stops</a><a href="#/threads" [class.on]="tab() === 'threads'" [attr.aria-current]="tab() === 'threads' ? 'page' : null">Threads</a>`,
  styles: `
    :host { display: flex; gap: 24px; border-bottom: 1px solid var(--rule); }
    a { padding: 8px 0 10px; text-decoration: none; color: var(--muted); font: 500 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; border-bottom: 2px solid transparent; margin-bottom: -1px; }
    a.on { color: var(--ink); border-bottom-color: var(--ink); }
  `,
  host: { role: 'navigation', 'aria-label': 'Tabs' },
})
export class TabsComponent {
  readonly tab = input.required<Tab>();
}
