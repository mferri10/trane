// A record's cover from the bundle. `src` and `srcset` come from the library's `covers` map (three WebP widths,
// content-hashed, cached for a year); a record with no bundled cover yet gets the live `/api/cover/<id>`, which
// fetches and caches it, so the next bundle carries it. `size` is the CSS width the picture is drawn at, in px, or
// a full `sizes` string with media queries: the browser picks the width for its pixel ratio from it.

import { Directive, computed, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';

@Directive({
  selector: 'img[appCover]',
  host: { '[attr.src]': 'src()', '[attr.srcset]': 'srcset()', '[attr.sizes]': 'sizes()' },
})
export class CoverDirective {
  readonly appCover = input.required<string>();
  readonly size = input<number | string>(128);
  private readonly data = inject(DataService);
  readonly src = computed(() => this.data.coverUrl(this.appCover(), '320'));
  readonly srcset = computed(() => this.data.coverSet(this.appCover()));
  readonly sizes = computed(() => (this.srcset() ? (typeof this.size() === 'number' ? `${this.size()}px` : String(this.size())) : null));
}
