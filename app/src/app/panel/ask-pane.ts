// Ask more as a pane: the same form, chips, stream and cites as the sheet, about what is under the pane on the board.

import { Component, computed, inject } from '@angular/core';
import { AskService } from '../core/ask.service';
import { AskComponent } from '../shared/ask';
import type { AskContext } from '../core/types';

@Component({
  selector: 'app-ask-pane',
  imports: [AskComponent],
  template: `<app-ask [ctx]="ctx()"/>`,
})
export class AskPaneComponent {
  private readonly ask = inject(AskService);
  /** The board's subject, read once when the pane opens; the player's position goes with the question. */
  readonly ctx = computed<AskContext>(() => this.ask.screen() ?? { route: 'stop', player: this.ask.playing() });
}
