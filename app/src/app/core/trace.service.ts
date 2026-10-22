// The trace in one place: what was heard, for the page, the rail and the Threads tab. It loads once and again after
// every full track heard (`PlayerService.heard`), so the marks follow the listening. Nothing is counted.

import { Injectable, computed, inject, resource } from '@angular/core';
import { DataService } from './data.service';
import { PlayerService } from './player.service';

@Injectable({ providedIn: 'root' })
export class TraceService {
  private readonly data = inject(DataService);
  private readonly player = inject(PlayerService);

  private readonly res = resource({ params: () => this.player.heard(), loader: () => this.data.trace() });
  /** The trace, or null until it is in. */
  readonly heard = computed(() => (this.res.hasValue() ? this.res.value() : null));
}
