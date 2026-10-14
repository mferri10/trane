// The one bottom sheet: a concept, or Ask more. One open at a time; a route change closes it.

import { Injectable, inject, signal } from '@angular/core';
import { NavigationStart, Router } from '@angular/router';
import type { AskContext } from './types';

export type SheetState = { kind: 'concept'; id: string } | { kind: 'ask'; ctx: AskContext };

@Injectable({ providedIn: 'root' })
export class SheetService {
  readonly state = signal<SheetState | null>(null);

  constructor() {
    inject(Router).events.subscribe((e) => { if (e instanceof NavigationStart) this.close(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') this.close(); });
  }

  openConcept(id: string): void { this.state.set({ kind: 'concept', id }); }
  openAsk(ctx: AskContext): void { this.state.set({ kind: 'ask', ctx }); }
  close(): void { this.state.set(null); }
}
