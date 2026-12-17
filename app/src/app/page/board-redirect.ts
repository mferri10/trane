// `#/board?at=…&k=…&open=…&on=…&p=…`: the board is gone (trane-a58); every old board URL, in content, in an old Ask
// answer or in a bookmark, lands on the page or the Threads tab. `at=<record>` or `<record>:<track>` is the block of the
// record's stop (its card leads to the album page); `at=thread:<id>` the thread unfolded on its tab; `at=<era>` and
// `at=intro` the page with the era or the intro in the pane; no `at`, the page. `p` carries over without the stop
// panes the board had; `open`, `k` and `on` drop (the unfold of trane-a56 is gone since trane-a64). `redirectTo`
// cannot wait for the timeline, so this component loads it and replaces the entry.

import { Component, effect, inject, input } from '@angular/core';
import { Router } from '@angular/router';
import { DataService } from '../core/data.service';
import { splitAt } from '../shared/at';
import { stopOf } from './pure';
import type { Timeline } from '../core/types';

export interface BoardTarget { commands: string[]; queryParams: Record<string, string | null> }

/** The page or Threads URL for an old board query. Pure. */
export function boardTarget(q: { at?: string | null; open?: string | null; p?: string | null }, T: Timeline): BoardTarget {
  const panes = (q.p || '').split(',').filter((x) => x && x !== 'stop' && !x.startsWith('stop:'));
  const p = (xs: string[]) => (xs.length ? xs.join(',') : null);
  const at = q.at || null;
  if (at?.startsWith('thread:')) return { commands: ['/threads', at.slice('thread:'.length)], queryParams: { p: p(panes) } };
  if (at === 'intro' || T.eras.some((e) => e.id === at)) return { commands: ['/stops'], queryParams: { open: null, p: p([`text:${at}`, ...panes]) } };
  const stop = at ? stopOf(T.records, splitAt(at).record || '') : null;
  return { commands: stop ? ['/stops', stop] : ['/stops'], queryParams: { open: null, p: p(panes) } };
}

@Component({
  selector: 'app-board-redirect',
  template: `<div class="wrap loading caps">Loading…</div>`,
})
export class BoardRedirectComponent {
  private readonly data = inject(DataService);
  private readonly router = inject(Router);
  readonly at = input<string>();
  readonly open = input<string>();
  readonly p = input<string>();

  constructor() {
    effect(() => {
      const q = { at: this.at(), open: this.open(), p: this.p() };
      void this.data.timeline().then(
        (T) => { const t = boardTarget(q, T); return this.router.navigate(t.commands, { queryParams: t.queryParams, replaceUrl: true }); },
        () => this.router.navigateByUrl('/stops', { replaceUrl: true }),
      );
    });
  }
}
