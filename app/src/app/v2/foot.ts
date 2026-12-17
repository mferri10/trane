// The foot of a text of the new version: the sources it draws on, as author and year, each with its link out. A new
// text carries no citation inside a sentence (docs/pedagogy.md, "The texts of the new version"); the foot is where the
// listener checks.

import { Component, computed, input } from '@angular/core';
import { footOf } from './pure';
import type { V2Text } from './types';

@Component({
  selector: 'app-foot',
  template: `@if (items().length) {
    <span class="k">Sources</span>
    @for (s of items(); track $index; let last = $last) {
      @if (s.href) {<a [href]="s.href" target="_blank" rel="noopener" [title]="s.title">{{ s.label }} ↗</a>} @else {<span [title]="s.title">{{ s.label }}</span>}@if (!last) {<span class="sep">·</span>}
    }
  }`,
  styles: `
    :host { display: flex; flex-wrap: wrap; gap: 2px 8px; align-items: baseline; font-size: 14px; color: var(--muted); margin-top: 8px; }
    :host:empty { display: none; }
    .k { font: 500 11px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; }
    a { color: var(--accent); text-decoration: none; }
    .sep { color: var(--faint); }
  `,
})
export class FootComponent {
  readonly of = input<{ sources: V2Text['sources'] } | null | undefined>();
  readonly items = computed(() => footOf(this.of()));
}
