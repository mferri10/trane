// The focus panel's state: a stack of panes, in the URL as `p=stop,theory,excerpt:lit-42`.
// The panel itself is trane-a46. Until it lands, the board shows the text panes and opens the stop page for a stop.

import { Injectable, signal } from '@angular/core';

export type PaneKind = 'stop' | 'theory' | 'excerpt' | 'concept' | 'text' | 'ask';
export interface Pane { kind: PaneKind; id?: string }

const KINDS: PaneKind[] = ['stop', 'theory', 'excerpt', 'concept', 'text', 'ask'];

export function parsePanes(p: string[]): Pane[] {
  return p.map((s) => { const [kind, id] = s.split(':'); return { kind: kind as PaneKind, id }; })
    .filter((x) => KINDS.includes(x.kind));
}

export const formatPane = (x: Pane): string => (x.id ? `${x.kind}:${x.id}` : x.kind);

@Injectable({ providedIn: 'root' })
export class PanelService {
  readonly stack = signal<Pane[]>([]);

  /** Push a pane. The same pane on top is left alone. */
  open(pane: Pane): void {
    const s = this.stack(), top = s[s.length - 1];
    if (top && top.kind === pane.kind && top.id === pane.id) return;
    this.stack.set([...s, pane]);
  }

  pop(): void { this.stack.set(this.stack().slice(0, -1)); }
  clear(): void { if (this.stack().length) this.stack.set([]); }
}
