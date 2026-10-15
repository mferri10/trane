// The focus line's pane segments and the small text helpers the panes share. Pure, tested.

import { formatPane, type Pane, type PaneKind } from './panel.service';

export interface PaneCrumb { label: string; i: number; on: boolean }

/** What a pane is called before its data names it. */
export const KIND_LABEL: Record<PaneKind, string> = {
  stop: 'The stop', theory: 'Theory', excerpt: 'Excerpt', concept: 'Concept', text: 'Era', ask: 'Ask more', thread: 'Thread', pair: 'Pairing',
};

/** One segment per pane in the stack. A stop pane on the focused record reads "The stop"; any other stop pane names its record. */
export function paneCrumbs(stack: Pane[], labels: Record<string, string>, focusRecord: string | null): PaneCrumb[] {
  return stack.map((p, i) => {
    const named = labels[formatPane(p)];
    const label = p.kind === 'stop' && p.id === focusRecord ? KIND_LABEL.stop : named || KIND_LABEL[p.kind];
    return { label, i, on: i === stack.length - 1 };
  });
}

/** "Gioia 2011" from a citation line: the surname of the first author (the last of several) and the first year. */
export function shortCite(cite: string): string {
  const first = cite.split(',')[0].replace(/[*_“”"]/g, '').trim();
  const words = first.split(/\s+/).filter(Boolean);
  const name = words.length > 6 ? first : words[words.length - 1] || '';
  // The year of the work stands alone between commas or closes a parenthesis; a year inside a title does not.
  const year = /(?:^|[,(])\s*((?:1[89]|20)\d\d)\s*(?:[,)]|$)/.exec(cite)?.[1] || /\b((?:1[89]|20)\d\d)\b/.exec(cite)?.[1];
  return [name, year].filter(Boolean).join(' ');
}

/** The gap between a cousin and its classic, in years, as one line. */
export function gapLabel(years: number): string {
  const n = Math.abs(years);
  if (n === 0) return 'The same year';
  const span = n === 1 ? 'A year' : `${n} years`;
  return `${span} ${years > 0 ? 'later' : 'earlier'}`;
}
