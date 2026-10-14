import { Component, computed, input } from '@angular/core';
import { ICON } from '../core/util';

/** One icon from the 24 × 24 set. Sizing comes from the parent's rules on `svg`. */
@Component({
  selector: 'app-icon',
  template: `<svg viewBox="0 0 24 24" aria-hidden="true"><path [attr.d]="d()"/></svg>`,
  host: { style: 'display: contents' },
})
export class IconComponent {
  readonly name = input.required<string>();
  readonly d = computed(() => ICON[this.name()] || '');
}
