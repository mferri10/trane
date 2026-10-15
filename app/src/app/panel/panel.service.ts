// The focus panel's state: a stack of panes, in the URL as `p=stop:kind-of-blue,theory:kind-of-blue,excerpt:kind-of-blue:evans-sowhat-form`.
// Only the top pane shows. Back pops one. The board keeps the stack and the `p` query in step; the panel renders the top.

import { Injectable, computed, signal } from '@angular/core';
import { store } from '../core/util';

export type PaneKind = 'stop' | 'theory' | 'excerpt' | 'concept' | 'text' | 'ask' | 'thread' | 'pair';
export interface Pane { kind: PaneKind; id?: string }

const KINDS: PaneKind[] = ['stop', 'theory', 'excerpt', 'concept', 'text', 'ask', 'thread', 'pair'];

/** `kind:id`; the id may hold a colon itself (`excerpt:<album>:<excerpt>`), so only the first one splits. */
export function parsePane(s: string): Pane | null {
  const i = s.indexOf(':');
  const kind = (i < 0 ? s : s.slice(0, i)) as PaneKind, id = i < 0 ? undefined : s.slice(i + 1);
  return KINDS.includes(kind) ? (id ? { kind, id } : { kind }) : null;
}

export const parsePanes = (p: string[]): Pane[] => p.map(parsePane).filter((x): x is Pane => !!x);
export const formatPane = (x: Pane): string => (x.id ? `${x.kind}:${x.id}` : x.kind);
export const formatPanes = (s: Pane[]): string => s.map(formatPane).join(',');
export const samePane = (a: Pane | undefined, b: Pane | undefined): boolean => !!a && !!b && a.kind === b.kind && a.id === b.id;

const MIN_W = 320;

@Injectable({ providedIn: 'root' })
export class PanelService {
  readonly stack = signal<Pane[]>([]);
  readonly top = computed(() => { const s = this.stack(); return s[s.length - 1] ?? null; });
  readonly isOpen = computed(() => this.stack().length > 0);
  /** What each pane calls itself once its data is in, by `formatPane` key. The focus line reads it. */
  readonly labels = signal<Record<string, string>>({});

  /** A phone: the panel is a bottom sheet. */
  readonly narrow = signal(window.matchMedia('(max-width: 679px)').matches);
  /** The sheet on a phone: full, or half so the board shows above it. */
  readonly full = signal(true);
  /** The dock's width on a desktop, in px. Kept across visits. */
  readonly width = signal(this.clampW(parseInt(store.get('trane-panel-w') || '', 10) || Math.round(window.innerWidth / 3)));

  constructor() {
    const mq = window.matchMedia('(max-width: 679px)');
    mq.addEventListener('change', () => this.narrow.set(mq.matches));
  }

  /** Push a pane. The same pane on top is left alone; a pane already in the stack pops back to it. */
  open(pane: Pane): void {
    const s = this.stack(), i = s.findIndex((x) => samePane(x, pane));
    if (i >= 0) { this.popTo(i); return; }
    this.stack.set([...s, pane]);
    if (this.narrow()) this.full.set(true);
  }

  pop(): void { this.stack.set(this.stack().slice(0, -1)); }
  /** Pop down to the pane at index i. */
  popTo(i: number): void { if (i < this.stack().length - 1) this.stack.set(this.stack().slice(0, i + 1)); }
  clear(): void { if (this.stack().length) this.stack.set([]); }

  setLabel(pane: Pane, label: string): void {
    const k = formatPane(pane);
    if (this.labels()[k] !== label) this.labels.update((m) => ({ ...m, [k]: label }));
  }

  resize(w: number): void { const c = this.clampW(w); this.width.set(c); store.set('trane-panel-w', String(c)); }
  private clampW(w: number): number { return Math.max(MIN_W, Math.min(Math.round(window.innerWidth * 0.6), w)); }
}
