// The list of the records of the new version (trane-a97): a plain list in recording order: the cover, the title, the
// artist and the year. Since trane-a98 it is the "List" view of the home screen (`home.ts`), which loads the records.

import { Component, inject, input } from '@angular/core';
import { MarksService } from '../core/marks.service';
import { DoneComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import type { V2RecordLine } from './types';

@Component({
  selector: 'app-v2-records',
  imports: [CoverDirective, DoneComponent],
  template: `
    <ul class="rlist">
      @for (r of list(); track r.id) {
        <li><a class="rrow" [href]="'#/v2/record/' + r.id">
          <img class="cov" [appCover]="r.id" [size]="64" alt="" loading="lazy">
          <span class="who"><b>{{ r.title }}<app-done [on]="marks.has('record', r.id)"/></b><span class="sub">{{ r.artist }} · <span class="num">{{ r.year }}</span></span></span>
        </a></li>
      }
    </ul>
  `,
  styles: `
    :host { display: block; max-width: 760px; }
    .rlist { list-style: none; margin: 0; padding: 0; }
    .rrow { display: grid; grid-template-columns: 64px minmax(0, 1fr); gap: 14px; align-items: center; padding: 10px 0; border-bottom: 1px solid var(--rule); text-decoration: none; }
    .cov { width: 64px; height: 64px; border-radius: 3px; object-fit: cover; background: var(--rule); display: block; }
    .who { display: grid; min-width: 0; }
    .who b { font: 600 22px/1.1 "Oswald", sans-serif; text-transform: uppercase; }
    .rrow:hover b { color: var(--accent); }
    .sub { font-size: 15px; color: var(--muted); }
    @media (max-width: 679px) { .rrow { grid-template-columns: 48px minmax(0, 1fr); } .cov { width: 48px; height: 48px; } .who b { font-size: 18px; } }
  `,
})
export class V2RecordsComponent {
  readonly marks = inject(MarksService);
  readonly list = input.required<V2RecordLine[]>();
}
