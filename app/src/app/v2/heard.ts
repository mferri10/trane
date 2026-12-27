// The mark of a listened record (trane-a119; docs/ux-map.md, "The cut corner"): the top right corner of its cover is
// clipped, with a line of ink along the cut. Marco chose it over two others, on a mock-up.
// The directive takes the id of the record and stands on the element that holds the cover, or on the whole card of the
// board. It puts one class there; the styles are global (`styles.css`, `.heard`). No screen draws the corner itself.
// The overlay (`duo.ts`) is another state: a cover can wear both. `on` gives a screen the same fact for its words.

import { Directive, computed, inject, input } from '@angular/core';
import { MarksService } from '../core/marks.service';

@Directive({
  selector: '[appHeard]',
  exportAs: 'appHeard',
  host: { '[class.heard]': 'on()' },
})
export class HeardDirective {
  private readonly marks = inject(MarksService);
  /** The id of a record. */
  readonly appHeard = input.required<string>();
  readonly on = computed(() => this.marks.has('record', this.appHeard()));
}
