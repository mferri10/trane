// A concept or Ask more, asked for from anywhere (a chip, the glossary tip, the form panel, the Ask button). Every
// route has the panel since trane-a64 (the page, the Threads tab, the album page), so both open as its panes. The
// bottom sheet that held them on the track page is gone with that page.

import { Injectable, inject } from '@angular/core';
import { PanelService } from '../panel/panel.service';
import { RouteService } from './route.service';
import type { AskContext } from './types';

/** Two legacy concepts name a style, not a term: the import made them style tags (`LEGACY_STYLES` in
 * `trane/v2/import_legacy.py`). */
const STYLE_CONCEPTS: Record<string, string> = { modal: 'style:modal-jazz', stride: 'style:stride' };

@Injectable({ providedIn: 'root' })
export class SheetService {
  private readonly panel = inject(PanelService);
  private readonly route = inject(RouteService);

  /** A glossary term or a concept chip. On a page of the new version it opens the tag of the term (trane-a97): the
   * legacy concepts are its `term` tags, with the same texts, and the tag pane leads on inside the new version. */
  openConcept(id: string): void {
    if (this.route.parts().parts[0] === 'v2') this.panel.open({ kind: 'tag', id: STYLE_CONCEPTS[id] || `term:${id}` });
    else this.panel.open({ kind: 'concept', id });
  }
  /** The Ask pane reads what is on screen itself; the context is the caller's view of it. */
  openAsk(_ctx: AskContext): void { this.panel.open({ kind: 'ask' }); }
}
