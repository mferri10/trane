import { Component, computed, input } from '@angular/core';
import { ICON } from '../core/util';

/** One icon from the 24 × 24 set. It fills with the parent's `color`; sizing comes from global rules on `<parent> svg`
 *  (`styles.css`), since a parent component's scoped styles never reach this template. */
@Component({
  selector: 'app-icon',
  template: `<svg viewBox="0 0 24 24" aria-hidden="true"><path [attr.d]="d()"/></svg>`,
  styles: `svg { fill: currentColor; }`,
  host: { style: 'display: contents' },
})
export class IconComponent {
  readonly name = input.required<string>();
  readonly d = computed(() => ICON[this.name()] || '');
}
