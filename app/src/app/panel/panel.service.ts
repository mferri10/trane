// The focus panel's state: a stack of panes, in the URL as `p=concept:vamp,excerpt:kind-of-blue:evans-sowhat-form`.
// Only the top pane shows. Back pops one. The page and the Threads tab keep the stack and the `p` query in step; the panel renders the top.

import { Injectable, computed, signal } from '@angular/core';
import { store } from '../core/util';

export type PaneKind = 'excerpt' | 'concept' | 'text' | 'ask' | 'thread' | 'pair' | 'tag';
export interface Pane { kind: PaneKind; id?: string }

/** What a pane is called before its data names it. */
export const KIND_LABEL: Record<PaneKind, string> = { excerpt: 'Excerpt', concept: 'Concept', text: 'Era', ask: 'Ask more', thread: 'Thread', pair: 'Pairing', tag: 'Tag' };

/** `theory` (the "What was written" pane) is gone since trane-a68: the essay is a fold in the block. Its entries drop. */
/** `tag` is a tag of the new version (trane-a97): `tag:<type>:<slug>`. */
const KINDS: PaneKind[] = ['excerpt', 'concept', 'text', 'ask', 'thread', 'pair', 'tag'];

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

/** Where each pane's body was left, by `formatPane` key. It lives as long as the tab: back, or the same pane opened again
 *  after a close, returns to its place; a reload starts every pane at the top. */
export class Places {
  private readonly at = new Map<string, number>();
  keep(pane: Pane, y: number): void { this.at.set(formatPane(pane), Math.max(0, Math.round(y))); }
  of(pane: Pane): number { return this.at.get(formatPane(pane)) ?? 0; }
}

@Injectable({ providedIn: 'root' })
export class PanelService {
  readonly stack = signal<Pane[]>([]);
  readonly top = computed(() => { const s = this.stack(); return s[s.length - 1] ?? null; });
  readonly isOpen = computed(() => this.stack().length > 0);
  /** What each pane calls itself once its data is in, by `formatPane` key. The focus line reads it. */
  readonly labels = signal<Record<string, string>>({});
  /** The scroll place of each pane seen in this tab. The panel writes and reads it. */
  readonly places = new Places();

  /** A phone: the panel is a bottom sheet. */
  readonly narrow = signal(window.matchMedia('(max-width: 679px)').matches);
  /** The sheet on a phone: full, or half so the page shows above it. */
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

  /** A click on the wall of the players or in the glossary (trane-a112). A tile there starts a new stack: twenty faces
   * looked at in a row are not twenty steps back. Inside the panel a chip pushes, as everywhere. */
  clicked(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-pane]'), pane = el ? parsePane(el.dataset['pane']!) : null;
    if (!el || !pane) return;
    if (el.closest('app-panel')) { this.open(pane); return; }
    if (this.stack().length === 1 && samePane(this.top()!, pane)) return;
    this.stack.set([pane]);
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
