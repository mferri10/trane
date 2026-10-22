// A concept or Ask more, asked for from anywhere (a chip, the glossary tip, the form panel, the Ask button). Every
// route has the panel since trane-a64 (the page, the Threads tab, the album page), so both open as its panes. The
// bottom sheet that held them on the track page is gone with that page.

import { Injectable, inject } from '@angular/core';
import { PanelService } from '../panel/panel.service';
import type { AskContext } from './types';

@Injectable({ providedIn: 'root' })
export class SheetService {
  private readonly panel = inject(PanelService);

  openConcept(id: string): void { this.panel.open({ kind: 'concept', id }); }
  /** The Ask pane reads what is on screen itself; the context is the caller's view of it. */
  openAsk(_ctx: AskContext): void { this.panel.open({ kind: 'ask' }); }
}
