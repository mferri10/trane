// The switch at the head of Paths (trane-a122): "One thing followed" (`#/v2/paths`) and "Eras" (`#/v2/eras`). Two links,
// so each mode has its address and its place in the history. "Paths" in the head bar always opens the first one
// (pre-brief q1 A). A bundle with no eras has one mode and no switch.

import { Component, inject, input, resource } from '@angular/core';
import { V2DataService } from './v2-data.service';

@Component({
  selector: 'app-paths-mode',
  template: `@if (eras.hasValue() && eras.value()) {
    <nav aria-label="Two ways through the records">
      <a href="#/v2/paths" [attr.aria-current]="here() === 'paths' ? 'page' : null">One thing followed</a>
      <a href="#/v2/eras" [attr.aria-current]="here() === 'eras' ? 'page' : null">Eras</a>
    </nav>
  }`,
  styles: `
    :host { display: block; }
    :host:empty { display: none; }
    nav { display: inline-flex; margin-bottom: 8px; box-shadow: 0 0 0 2px var(--ink); }
    a { display: flex; align-items: center; min-height: 44px; padding: 0 16px; background: var(--card); color: var(--ink); text-decoration: none; white-space: nowrap; font: 500 14px/1 "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; }
    a[aria-current] { background: var(--ink); color: var(--paper); }
    @media (hover: hover) { a:not([aria-current]):hover { background: var(--face); } }
  `,
})
export class PathsModeComponent {
  private readonly v2 = inject(V2DataService);
  readonly here = input.required<'paths' | 'eras'>();
  readonly eras = resource({ params: () => this.v2.epoch(), loader: async () => !!(await this.v2.eras()) });
}
