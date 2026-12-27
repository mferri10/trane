// Concept chips, the "hear it" button, the listened toggle and the listened mark (trane-a76).

import { Component, computed, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { MarksService } from '../core/marks.service';
import { fmtDay } from '../page/pure';
import { GlossaryService } from '../core/glossary.service';
import { SheetService } from '../core/sheet.service';
import { IconComponent } from './icon';
import type { Concept, MarkKind } from '../core/types';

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

/** The ✓ after a title the user marked as listened. A mark, set by the user's own tap. */
@Component({
  selector: 'app-done',
  template: `@if (on()) {{{ ' ' }}<span class="tl-done" title="Listened" aria-label="Listened">✓</span>}`,
  host: { style: 'display: contents' },
})
export class DoneComponent {
  readonly on = input<unknown>();
}

/** "Listened": the user's toggle for a stop, a clip, an album or a record. Nothing shows when nobody can mark.
 * `look`: a pill; a cell of a row of actions (`cell`); a small circle with no word (`ring`), which needs `name`. */
@Component({
  selector: 'app-listened',
  template: `@if (marks.user()) {
    <button type="button" [class]="'listened ' + look()" [class.on]="on()" [attr.aria-pressed]="on()" [attr.aria-label]="name() ? 'Listened: ' + name() : null" [title]="title()" (click)="toggle($event)">
      <span class="box" aria-hidden="true">{{ on() ? '✓' : look() === 'ring' ? '' : '○' }}</span>@if (look() !== 'ring') {<span>Listened</span>}
    </button>
  }`,
  host: { style: 'display: contents' },
})
export class ListenedComponent {
  readonly marks = inject(MarksService);
  readonly kind = input.required<MarkKind>();
  readonly id = input.required<string>();
  readonly look = input<'' | 'cell' | 'ring'>('');
  /** What the mark is for, for a screen reader, where several toggles stand together. */
  readonly name = input('');
  readonly on = computed(() => this.marks.has(this.kind(), this.id()));
  readonly title = computed(() => { const d = this.marks.marks()[this.kind()][this.id()]; return d ? `Listened on ${fmtDay(d)}. Tap to take the mark off` : 'Mark as listened'; });
  toggle(e: Event): void { e.preventDefault(); e.stopPropagation(); void this.marks.toggle(this.kind(), this.id()); }
}
