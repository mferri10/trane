// The shell: the sticky player bar, the routed view, the glossary tooltip and the Ask button.
// Clicks on content the markdown renders (time links, note markers, glossary terms) are handled here.

import { Component, inject } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { GlossaryService } from './core/glossary.service';
import { PlayerService } from './core/player.service';
import { RouteService } from './core/route.service';
import { AskButtonComponent } from './shared/ask';
import { PlayerBarComponent } from './shared/bar';
import { GlossaryTipComponent } from './shared/tip';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, PlayerBarComponent, GlossaryTipComponent, AskButtonComponent],
  template: `<app-player-bar/><main id="app"><router-outlet/></main><app-glossary-tip/><app-ask-button/>`,
  host: {
    '(document:click)': 'onClick($event)',
    '(document:keydown)': 'onKey($event)',
    '(document:mouseover)': 'glossary.hover($event.target)',
    '(window:resize)': 'glossary.place()',
  },
})
export class App {
  readonly glossary = inject(GlossaryService);
  private readonly player = inject(PlayerService);
  /** The route service scopes the look of the new version: it must live from the first route. */
  private readonly route = inject(RouteService);

  onClick(e: MouseEvent): void {
    const t = e.target as HTMLElement;
    // A time link in a text plays its moment in place. The full track keeps playing after it.
    const at = t.closest<HTMLElement>('[data-play]');
    if (at) { const [album, track, s] = at.dataset['play']!.split('/'); void this.player.play({ album, track, at: parseFloat(s) }); }
    // A note marker or its back link scrolls in place. Its #hash would re-route.
    const f = t.closest<HTMLElement>('[data-fn]');
    if (f) { e.preventDefault(); document.getElementById(f.dataset['fn']!)?.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' }); }
    const term = t.closest<HTMLElement>('dfn[data-term]');
    if (term) { e.preventDefault(); this.glossary.termClick(term); return; }
    if (!t.closest('.tip')) this.glossary.hideTip();
  }

  onKey(e: KeyboardEvent): void {
    const term = (e.target as HTMLElement).closest?.('dfn[data-term]') as HTMLElement | null;
    if (term && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); this.glossary.termKey(term); }
  }
}
