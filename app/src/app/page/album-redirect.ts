// `#/album/<id>`: the album page is gone (trane-a56); the album is its record card, unfolded, in the block of its stop.
// Angular's `redirectTo` cannot wait for a load, so this component reads `record/<id>.json` and goes to
// `#/stops/<stop>?open=<record>`, replacing the entry. No stop (none today) → `#/stops`; no such album → `#/`.
// `#/album/<id>/<track>` stays the track page.

import { Component, effect, inject, input } from '@angular/core';
import { Router } from '@angular/router';
import { DataService } from '../core/data.service';

@Component({
  selector: 'app-album-redirect',
  template: `<div class="wrap loading caps">Loading…</div>`,
})
export class AlbumRedirectComponent {
  private readonly data = inject(DataService);
  private readonly router = inject(Router);
  readonly album = input.required<string>();

  constructor() {
    effect(() => {
      const id = this.album();
      void this.data.album(id).then(
        (a) => this.router.navigate(a.stop ? ['/stops', a.stop] : ['/stops'], { queryParams: { open: a.record || null }, replaceUrl: true }),
        () => this.router.navigateByUrl('/', { replaceUrl: true }),
      );
    });
  }
}
