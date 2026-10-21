// Where the page is: the block in view, for the parts of the shell outside the page (Ask more, the rail of trane-a57).
// `goTo` asks the page to scroll to a block; the page answers while it is on screen.

import { Injectable, signal } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class PageService {
  /** The classic whose block is current, or null at the head. */
  readonly current = signal<string | null>(null);
  /** A block someone asked for (the rail, a return). The page scrolls there and pushes its URL. */
  readonly wanted = signal<{ id: string; n: number } | null>(null);
  private n = 0;

  goTo(id: string): void { this.wanted.set({ id, n: ++this.n }); }
}
