// Concept chips, the "hear it" button and the heard mark.

import { Component, computed, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { GlossaryService } from '../core/glossary.service';
import { SheetService } from '../core/sheet.service';
import { IconComponent } from './icon';
import type { Concept } from '../core/types';

/** Chips for concept ids. A tap opens the concept pane. */
@Component({
  selector: 'app-chips',
  template: `@for (c of concepts(); track c.id) {<button type="button" class="chip" (click)="sheet.openConcept(c.id)">{{ c.name }}</button>}`,
  host: { class: 'chips', '[hidden]': '!concepts().length' },
})
export class ChipsComponent {
  private readonly data = inject(DataService);
  readonly sheet = inject(SheetService);
  readonly ids = input<(string | undefined)[] | null | undefined>();
  readonly concepts = computed(() => (this.ids() || []).map((id) => this.data.concept(id)).filter((c): c is Concept => !!c));
}

/** "Hear it": the concept's clip through the one player. Nothing when the concept has no clip. */
@Component({
  selector: 'app-hear',
  imports: [IconComponent],
  template: `@if (concept()?.clip; as clip) {
    <button type="button" class="hear" (click)="glossary.hear(concept() ?? null)"><app-icon name="play"/><span>Hear it</span><small>{{ clip.label || '' }}</small></button>
  }`,
  host: { style: 'display: contents' },
})
export class HearComponent {
  readonly glossary = inject(GlossaryService);
  readonly concept = input<Concept | null | undefined>();
}

/** A plain mark for a heard track or record. Nothing is counted. */
@Component({
  selector: 'app-heard',
  template: `@if (on()) {{{ ' ' }}<span class="tl-heard" title="Heard">●</span>}`,
  host: { style: 'display: contents' },
})
export class HeardComponent {
  readonly on = input<unknown>();
}
