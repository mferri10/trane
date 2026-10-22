// The one bottom sheet: a concept, or Ask more. One open at a time; a route change closes it.
// On the board, on the page and on the Threads tab both are panes of the panel instead, so nothing covers the surface.

import { Injectable, inject, signal } from '@angular/core';
import { NavigationStart, Router } from '@angular/router';
import { PanelService } from '../panel/panel.service';
import type { AskContext } from './types';

export type SheetState = { kind: 'concept'; id: string } | { kind: 'ask'; ctx: AskContext };

@Injectable({ providedIn: 'root' })
export class SheetService {
  private readonly router = inject(Router);
  private readonly panel = inject(PanelService);
  readonly state = signal<SheetState | null>(null);

  constructor() {
    this.router.events.subscribe((e) => { if (e instanceof NavigationStart) this.close(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') this.close(); });
  }

  private inPanel(): boolean { const u = this.router.url; return u.startsWith('/board') || u.startsWith('/stops') || u.startsWith('/threads'); }

  openConcept(id: string): void {
    if (this.inPanel()) this.panel.open({ kind: 'concept', id });
    else this.state.set({ kind: 'concept', id });
  }
  openAsk(ctx: AskContext): void {
    if (this.inPanel()) this.panel.open({ kind: 'ask' });
    else this.state.set({ kind: 'ask', ctx });
  }
  close(): void { this.state.set(null); }
}
