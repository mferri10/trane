// A person's portrait from the bundle (trane-a112): two WebP widths, already cut to 4 by 5. `size` is the CSS width it
// is drawn at, in px, or a full `sizes` string. The files carry a hash in their name, as the covers.

import { Directive, computed, input } from '@angular/core';
import type { V2Portrait } from './types';

const ROOT = '/content/v2/';

@Directive({
  selector: 'img[appPortrait]',
  host: { '[attr.srcset]': 'set()', '[attr.sizes]': 'sizes()', '[attr.src]': 'src()' },
})
export class PortraitDirective {
  readonly appPortrait = input.required<V2Portrait>();
  readonly size = input<number | string>(240);
  readonly src = computed(() => ROOT + this.appPortrait()['240']);
  readonly set = computed(() => `${ROOT}${this.appPortrait()['240']} 240w, ${ROOT}${this.appPortrait()['560']} 560w`);
  readonly sizes = computed(() => (typeof this.size() === 'number' ? `${this.size()}px` : String(this.size())));
}
