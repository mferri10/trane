// What the books say about a tag (trane-a107): who was first, who broke with what, whose music came out of whose. A claim
// is what a source says, never a fact of the store, so every line stands with its words and its source. Eight show; the
// rest open on a tap, under one head per kind of claim.

import { Component, computed, inject, input, linkedSignal } from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { claimHeads } from './pure';
import { V2DataService } from './v2-data.service';
import type { V2Claim, V2TagFile } from './types';

const STEP = 20;

@Component({
  selector: 'app-claims',
  imports: [NgTemplateOutlet],
  template: `@if (of()?.count) {
    <div class="h2">What the books say</div>
    @if (all(); as list) {
      @for (h of heads(); track h.name) {
        <h3>{{ h.name }} <span class="num">{{ h.claims.length }}</span></h3>
        <ul>@for (c of h.claims.slice(0, shown()[h.name] || step); track c.id) {<ng-container [ngTemplateOutlet]="one" [ngTemplateOutletContext]="{ $implicit: c }"/>}</ul>
        @if (h.claims.length > (shown()[h.name] || step)) {<button type="button" class="chip" (click)="more(h.name)">+ {{ h.claims.length - (shown()[h.name] || step) }} more</button>}
      }
    } @else {
      <ul>@for (c of of()!.top; track c.id) {<ng-container [ngTemplateOutlet]="one" [ngTemplateOutletContext]="{ $implicit: c }"/>}</ul>
      @if (of()!.count > of()!.top.length) {<button type="button" class="chip" [disabled]="busy()" (click)="open()">{{ failed() ? 'Did not load. Try again' : 'All ' + of()!.count + ' claims' }}</button>}
    }
  }
  <ng-template #one let-c>
    <li>
      <p class="line">{{ c.line }}</p>
      @if (c.voices > 1) {<div class="caps mark">{{ c.voices }} voices say so</div>}
      @for (s of c.said.slice(0, 3); track $index) {
        <div class="said">@if (marked(s.quote)) {<i>{{ s.quote }}</i>} @else {<q>{{ s.quote }}</q>}{{ ' ' }}<span class="who">{{ s.speaker ? s.speaker + ', in ' : '' }}@if (s.href) {<a [href]="s.href" target="_blank" rel="noopener" [title]="s.cite">{{ s.short }} ↗</a>} @else {<span [title]="s.cite">{{ s.short }}</span>}</span></div>
      }
      @if (c.said.length > 3) {<div class="said">+ {{ c.said.length - 3 }} more {{ c.said.length === 4 ? 'passage' : 'passages' }}</div>}
      @for (o of (c.against || []).slice(0, 2); track $index) {
        <div class="other"><div class="caps mark">Disputed</div><b>{{ o.point }}.</b>{{ ' ' }}{{ o.line }}{{ ' ' }}<span class="who">{{ o.said[0]?.speaker || '' }}{{ o.said[0]?.speaker ? ', in ' : '' }}<span [title]="o.said[0]?.cite">{{ o.said[0]?.short }}</span></span></div>
      }
      @if ((c.against?.length || 0) > 2) {<div class="other">{{ c.against.length - 2 }} more {{ c.against.length === 3 ? 'dispute' : 'disputes' }} about this point</div>}
    </li>
  </ng-template>`,
  styles: `
    ul { list-style: none; margin: 0; padding: 0; }
    li { padding: 12px 0; border-bottom: 1px solid var(--rule); }
    h3 { font: 600 13px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; margin: 24px 0 0; }
    h3 .num { color: var(--muted); font-weight: 400; }
    .line { margin: 0; font-size: 17px; }
    .mark { font-size: 11px; color: var(--accent); }
    .said, .other { font-size: 14.5px; color: var(--muted); margin-top: 5px; }
    .said q { font-style: italic; }
    .who { white-space: normal; }
    .who a { color: var(--accent); text-decoration: none; }
    .chip { margin-top: 12px; }
  `,
})
export class ClaimsComponent {
  private readonly v2 = inject(V2DataService);
  /** `<type>:<slug>`. */
  readonly tag = input.required<string>();
  readonly of = input<V2TagFile['claims']>();
  readonly step = STEP;
  /** The words carry quotation marks of their own at one end: no second pair around them. */
  readonly marked = (q: string): boolean => /^["“‘']|["”]\.?$/.test(q);

  readonly all = linkedSignal<string, V2Claim[] | null>({ source: this.tag, computation: () => null });
  readonly shown = linkedSignal<string, Record<string, number>>({ source: this.tag, computation: () => ({}) });
  readonly busy = linkedSignal<string, boolean>({ source: this.tag, computation: () => false });
  readonly failed = linkedSignal<string, boolean>({ source: this.tag, computation: () => false });
  readonly heads = computed(() => claimHeads(this.all() || [], this.tag()));

  more(name: string): void { this.shown.update((s) => ({ ...s, [name]: (s[name] || STEP) + 3 * STEP })); }

  async open(): Promise<void> {
    const id = this.tag();
    this.busy.set(true);
    this.failed.set(false);
    try {
      const got = (await this.v2.claims(id)).claims;
      if (this.tag() === id) this.all.set(got);
    } catch {
      if (this.tag() === id) this.failed.set(true);
    } finally {
      if (this.tag() === id) this.busy.set(false);
    }
  }
}
