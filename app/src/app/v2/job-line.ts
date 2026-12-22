// One ingest job as a line of the home screen (trane-a98): the stages, the time, the cost so far and the limit.
// A job that is done turns into a link to the record; nothing moves by itself (pre-brief q4 A: a job takes about
// half an hour, and a page that changes by itself after that time takes the listener away from what they read or
// play). A job that failed or stopped says why, with the last lines of its log on demand. Only the user who may
// ingest sees a line, so only that user sees a cost. The line wears the look of the new version (trane-a109): a
// white card with an ink outline, and the state on a cyan plate.

import { Component, computed, inject, input, signal } from '@angular/core';
import { IngestService } from './ingest.service';
import { jobView } from './pure';
import type { IngestRequest } from './types';

const WORD = { queued: 'Waiting', running: 'Ingesting', done: 'Ingested', failed: 'Failed', stopped: 'Stopped' } as const;

@Component({
  selector: 'app-job-line',
  template: `
    <div class="top">
      <span class="k">{{ word() }}</span>
      <span class="t">{{ r().title }}</span>
      <span class="sub">{{ r().artist }}</span>
      @if (v().time) {<span class="m num">{{ v().time }} · {{ v().cost }}</span>}
      @if (ended()) {<button type="button" class="x" aria-label="Take this line away" title="Take this line away" (click)="ingest.dismiss(r().id)">×</button>}
    </div>
    @if (v().stages.length && !v().record) {
      <ol class="stages" aria-label="The stages of the job">
        @for (s of v().stages; track s.name) {<li [class]="s.state" [attr.aria-current]="s.state === 'now' ? 'step' : null">{{ s.name }}</li>}
      </ol>
    }
    @switch (v().state) {
      @case ('queued') {<p class="say">The worker at home takes the request within a minute.</p>}
      @case ('running') {@if (ingest.away()) {<p class="say">Home does not answer now. The job goes on there.</p>}}
      @case ('done') {<p class="say"><a class="open" [href]="'#/v2/record/' + v().record">Open the record →</a></p>}
      @default {
        <p class="say">{{ v().error }}</p>
        <details (toggle)="log($event)"><summary>The last lines of the log</summary>
          <pre>{{ lines() ?? 'Loading…' }}</pre>
        </details>
      }
    }
  `,
  styles: `
    :host { display: block; position: relative; border: 1.5px solid var(--ink); background: var(--face); padding: 9px 14px; margin: 0 0 8px; }
    :host(.ended) { padding-right: 44px; }
    .top { display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: baseline; }
    .k { font: 500 11.5px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; background: var(--cyan); color: var(--on-cyan); padding: 3px 8px 2px; }
    .t { font: 600 18px/1.1 "Oswald", sans-serif; text-transform: uppercase; }
    .sub { color: var(--muted); font-size: 15px; }
    .m { margin-left: auto; font-size: 14px; color: var(--muted); }
    .x { position: absolute; top: 2px; right: 2px; border: 0; background: none; color: var(--muted); font-size: 22px; line-height: 1; cursor: pointer; width: 40px; height: 40px; }
    .stages { display: flex; flex-wrap: wrap; gap: 4px; margin: 8px 0 0; padding: 0; list-style: none; }
    .stages li { font: 500 11px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); border: 1px solid var(--rule); padding: 2px 7px; opacity: .6; }
    .stages li.done { border-color: var(--faint); opacity: 1; }
    .stages li.done::before { content: "✓ "; }
    .stages li.now { color: var(--bg); background: var(--ink); border-color: var(--ink); opacity: 1; }
    .say { margin: 8px 0 0; font-size: 15px; }
    .open { color: var(--accent); text-decoration: none; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
    details { margin-top: 6px; font-size: 14px; color: var(--muted); }
    summary { cursor: pointer; }
    pre { white-space: pre-wrap; word-break: break-word; font-size: 12px; margin: 6px 0 0; max-height: 220px; overflow: auto; }
  `,
  host: { '[class.ended]': 'ended()' },
})
export class JobLineComponent {
  readonly ingest = inject(IngestService);
  readonly r = input.required<IngestRequest>();
  readonly v = computed(() => jobView(this.r()));
  readonly word = computed(() => WORD[this.v().state]);
  readonly ended = computed(() => ['done', 'failed', 'stopped'].includes(this.v().state));
  readonly lines = signal<string | null>(null);

  /** The log comes on demand: the list of requests carries none. */
  log(e: Event): void {
    if (!(e.target as HTMLDetailsElement).open || this.lines() !== null) return;
    const has = this.r().job?.log;
    if (has?.length) { this.lines.set(has.join('\n')); return; }
    void this.ingest.detail(this.r().id).then((d) => this.lines.set(d?.job?.log?.join('\n') || 'No log line.'));
  }
}
