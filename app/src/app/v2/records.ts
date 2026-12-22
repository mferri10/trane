// The list of the records of the new version (trane-a97): a plain list in recording order: the cover, the title, the
// artist and the year. It is the "List" arrangement of the home screen (`home.ts`), which loads the records, and the
// first arrangement on a phone (trane-a109, pre-brief q1 B). The overlay is a state here too: while the search holds
// text, a record it did not find wears the overlay. The list keeps the ✓ of a record the user marked.

import { Component, inject, input } from '@angular/core';
import { MarksService } from '../core/marks.service';
import { DoneComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { DuoDirective } from './duo';
import type { V2RecordLine } from './types';

@Component({
  selector: 'app-v2-records',
  imports: [CoverDirective, DoneComponent, DuoDirective],
  template: `
    <ul class="rlist">
      @for (r of list(); track r.id) {
        <li><a class="rrow" [href]="'#/v2/record/' + r.id" [class.far]="!!hits() && !hits()!.has(r.id)">
          <span class="cov" [appDuo]="!hits() || hits()!.has(r.id)"><img [appCover]="r.id" [size]="64" alt="" loading="lazy"></span>
          <span class="who"><b>{{ r.title }}<app-done [on]="marks.has('record', r.id)"/></b><span class="sub">{{ r.artist }} · <span class="num">{{ r.year }}</span></span></span>
        </a></li>
      }
    </ul>
  `,
  styles: `
    :host { display: block; max-width: 760px; margin: 0 auto; }
    .rlist { list-style: none; margin: 0; padding: 0; }
    .rrow { display: grid; grid-template-columns: 64px minmax(0, 1fr); gap: 14px; align-items: center; padding: 10px 0; border-bottom: 1px solid var(--rule); text-decoration: none; }
    .cov { width: 64px; height: 64px; box-shadow: 0 0 0 1.5px var(--ink); }
    .who { display: grid; min-width: 0; }
    .who b { font: 600 22px/1.08 "Oswald", sans-serif; letter-spacing: .01em; text-transform: uppercase; }
    .rrow.far b { color: var(--muted); }
    @media (hover: hover) { .rrow:hover b { color: var(--cyan-deep); } }
    .sub { font-size: 15px; color: var(--muted); }
    @media (max-width: 720px) { .rrow { grid-template-columns: 52px minmax(0, 1fr); gap: 12px; } .cov { width: 52px; height: 52px; } .who b { font-size: 18px; } }
  `,
})
export class V2RecordsComponent {
  readonly marks = inject(MarksService);
  readonly list = input.required<V2RecordLine[]>();
  /** The records the search found: the others wear the overlay. Null: no search. */
  readonly hits = input<Set<string> | null>(null);
}
