// The user's completion (trane-a76): one line at the head of each tab, "3 of 12 stops listened · 25% of trane". The
// tab's own tally, then the overall % (`progress` in page/pure.ts: each tab weighs a third). Nothing shows when nobody
// can mark, or before the timeline and the library are in.

import { Component, computed, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { MarksService } from '../core/marks.service';
import { markTargets, progress, type Progress } from '../page/pure';
import type { Tab } from '../page/tabs';

/** The progress for the signals the app holds; null until the timeline and the library are in. */
export function useProgress(): () => Progress | null {
  const data = inject(DataService), marks = inject(MarksService);
  const targets = computed(() => { const tl = data.tl(), lib = data.lib(); return tl && lib ? markTargets(tl.records, lib.threads) : null; });
  return computed(() => { const t = targets(); return t && marks.user() ? progress(marks.marks(), t) : null; });
}

const WORD: Partial<Record<Tab, [keyof Omit<Progress, 'pct'>, string]>> = { stops: ['stops', 'stops'], threads: ['clips', 'thread clips'], albums: ['albums', 'albums'] };

@Component({
  selector: 'app-progress',
  template: `@if (line(); as l) {<p class="progress"><span class="num">{{ l.n }}</span> of <span class="num">{{ l.of }}</span> {{ l.word }} listened · <span class="num">{{ l.pct }}%</span> of Trane</p>}`,
  styles: `.progress { margin: 10px 0 0; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }`,
  host: { style: 'display: contents' },
})
export class ProgressComponent {
  readonly tab = input.required<Tab>();
  private readonly p = useProgress();
  readonly line = computed(() => { const p = this.p(), w = WORD[this.tab()]; if (!p || !w) return null; const [k, word] = w; return { ...p[k], word, pct: p.pct }; });
}
