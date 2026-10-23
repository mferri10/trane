// The pane stack and the `p` query of the host route stay in step, both ways. The page and the Threads tab each call this
// once in their constructor; the effects die with the component, so only the active route runs them.

import { effect, inject, untracked } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { PanelService, formatPanes, parsePanes } from './panel.service';

export interface PaneSync {
  /** The host wrote this stack to the URL itself, in one entry with something else: the effect does not write it again. */
  wrote(stack: string): void;
}

/** `p` is the host's `p` query input. */
export function syncPanes(p: () => string | undefined): PaneSync {
  const router = inject(Router), route = inject(ActivatedRoute), panel = inject(PanelService);
  let written: string | null = null;
  // The URL names the stack.
  effect(() => {
    const s = p() || '';
    untracked(() => { written = null; if (formatPanes(panel.stack()) !== s) panel.stack.set(parsePanes(s.split(',').filter(Boolean))); });
  });
  // The stack names the URL: every push and pop is an entry.
  effect(() => {
    const s = formatPanes(panel.stack());
    untracked(() => {
      const u = p() || '';
      if (u === s || s === written) return;
      // The URL only differs by entries the codec drops (an old `stop:` or `theory:` pane): replace, not a new entry.
      const dropped = formatPanes(parsePanes(u.split(',').filter(Boolean))) === s;
      void router.navigate([], { relativeTo: route, queryParams: { p: s || null }, queryParamsHandling: 'merge', replaceUrl: dropped });
    });
  });
  return { wrote: (s) => { written = s; } };
}
