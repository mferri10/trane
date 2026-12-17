// The list of records of the new version at `#/v2` (trane-a97): where the "New" door lands. A plain list in recording
// order: the cover, the title, the artist and the year. The search and the map of trane-a98 replace it.

import { Component, inject, resource, computed } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { MarksService } from '../core/marks.service';
import { DoneComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { V2HeadComponent } from './head';
import { V2DataService } from './v2-data.service';

@Component({
  selector: 'app-v2-records',
  imports: [CoverDirective, DoneComponent, V2HeadComponent],
  template: `
    <app-v2-head here="records"/>
    @if (list(); as rs) {
      <ul class="rlist">
        @for (r of rs; track r.id) {
          <li><a class="rrow" [href]="'#/v2/record/' + r.id">
            <img class="cov" [appCover]="r.id" [size]="64" alt="" loading="lazy">
            <span class="who"><b>{{ r.title }}<app-done [on]="marks.has('record', r.id)"/></b><span class="sub">{{ r.artist }} · <span class="num">{{ r.year }}</span></span></span>
          </a></li>
        }
      </ul>
    } @else if (load.error()) {<div class="loading">The records of the new version are not here yet.</div>} @else {<div class="loading caps">Loading…</div>}
  `,
  styles: `
    :host { display: block; max-width: 760px; margin: 0 auto; padding: 20px 20px 64px; }
    .rlist { list-style: none; margin: 8px 0 0; padding: 0; }
    .rrow { display: grid; grid-template-columns: 64px minmax(0, 1fr); gap: 14px; align-items: center; padding: 10px 0; border-bottom: 1px solid var(--rule); text-decoration: none; }
    .cov { width: 64px; height: 64px; border-radius: 3px; object-fit: cover; background: var(--rule); display: block; }
    .who { display: grid; min-width: 0; }
    .who b { font: 600 22px/1.1 "Oswald", sans-serif; text-transform: uppercase; }
    .rrow:hover b { color: var(--accent); }
    .sub { font-size: 15px; color: var(--muted); }
    @media (max-width: 679px) { :host { padding: 16px 16px 48px; } .rrow { grid-template-columns: 48px minmax(0, 1fr); } .cov { width: 48px; height: 48px; } .who b { font-size: 18px; } }
  `,
})
export class V2RecordsComponent {
  private readonly v2 = inject(V2DataService);
  readonly marks = inject(MarksService);
  readonly load = resource({ loader: () => this.v2.records() });
  readonly list = computed(() => (this.load.hasValue() ? this.load.value() : null));

  constructor() { inject(Title).setTitle('Records · Trane'); }
}
