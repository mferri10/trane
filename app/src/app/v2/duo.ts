// A cover or a portrait under the overlay of the new version (trane-a109): the picture in grey, printed over cyan.
// The overlay is a state: `[appDuo]="true"` shows the picture in full colour (in focus, a neighbour, matched by the
// search); false leaves it under the overlay (out of focus, not matched, still ahead in a path). `live` shows the
// full colour under the pointer. The element holds one `<img>`; the styles are global (`styles.css`, `.duo`).

import { Directive, input } from '@angular/core';

@Directive({
  selector: '[appDuo]',
  host: { class: 'duo', '[class.on]': '!!appDuo()', '[class.live]': 'live()' },
})
export class DuoDirective {
  readonly appDuo = input<boolean | ''>(false);
  readonly live = input(false);
}
