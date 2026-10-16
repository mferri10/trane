// The board in miniature: one SVG from the board's own geometry (`layout`, `threadLines`), at the decade zoom, fitted
// to its box; sizes are in board units, so the picture is a map, not a counter-scaled board. The era bands, every
// cover in its column, the thread line. Not the BoardComponent: that one owns gestures and writes the URL. A tap on a cell opens the board on that record; a tap on a band, on that era.

import { Component, computed, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { TOP, UNIT, layout, threadLines, type Line, type Node } from '../board/layout';
import type { Thread, Timeline } from '../core/types';

@Component({
  selector: 'app-board-mini',
  template: `@if (L(); as L) {
    <svg [attr.viewBox]="vb()" preserveAspectRatio="xMidYMid meet">
      @for (b of L.bands; track b.era.id) {
        <a [attr.href]="'#/board?z=decade&at=' + b.era.id"><rect class="band" [class.empty]="b.empty" [attr.x]="b.x * U" [attr.y]="TOP * U" [attr.width]="b.w * U" [attr.height]="L.height * U" stroke-width="1"/>
        @if (!b.empty && b.w >= 1.4) {<text class="era" [attr.x]="b.x * U + 8" [attr.y]="TOP * U + 24" font-size="15" [attr.textLength]="b.w * U - 16 < b.era.title.length * 8 ? b.w * U - 16 : null" lengthAdjust="spacingAndGlyphs">{{ b.era.title }}</text>}</a>
      }
      @for (t of L.ticks; track t.year) {
        @if (t.label) {<text class="tick" [attr.x]="t.x * U" [attr.y]="(TOP + 0.5) * U" font-size="12" text-anchor="middle">{{ t.year }}</text>}
      }
      @for (n of L.nodes; track n.id) {
        <a [attr.href]="hrefOf(n)">
          <rect class="cell" [class.intro]="n.kind === 'intro'" [class.avant]="n.r?.role === 'avant'" [attr.x]="n.x * U" [attr.y]="n.y * U" [attr.width]="n.w * U" [attr.height]="n.h * U" [attr.rx]="6" stroke-width="1"/>
          @if (n.r) {
            @if (covers()) {<image [attr.href]="data.coverUrl(n.id, '160')" [attr.x]="n.x * U + 6" [attr.y]="n.y * U + 6" [attr.width]="n.w * U - 12" [attr.height]="n.w * U - 12" preserveAspectRatio="xMidYMid slice"/>}
            @else {<rect class="box" [class.classic]="n.r.role === 'classic'" [attr.x]="n.x * U + 6" [attr.y]="n.y * U + 6" [attr.width]="n.w * U - 12" [attr.height]="n.w * U - 12" rx="3"/>}
            <text class="year" [attr.x]="n.x * U + 6" [attr.y]="(n.y + n.w) * U + 14" font-size="13">{{ n.r.year }}</text>
          } @else {
            <text class="brand" [attr.x]="(n.x + n.w / 2) * U" [attr.y]="(n.y + n.h / 2) * U" font-size="24" text-anchor="middle" dominant-baseline="middle">TRANE</text>
          }
        </a>
      }
      @for (l of lines(); track l.thread.id) {
        <path class="thread" [attr.d]="pathOf(l)" stroke-width="3"/>
        @for (p of l.points; track p.i) {<circle class="knot" [attr.cx]="p.x * U" [attr.cy]="(p.y - 0.05) * U" r="7" stroke-width="2"/>}
      }
    </svg>
  }`,
  styles: `
    :host { display: block; width: 100%; }
    svg { display: block; width: 100%; height: auto; }
    .band { fill: color-mix(in srgb, var(--rule) 22%, transparent); stroke: var(--rule); }
    .band.empty { fill: color-mix(in srgb, var(--rule) 40%, transparent); }
    .era { fill: var(--muted); font-family: "Oswald", sans-serif; text-transform: uppercase; letter-spacing: .08em; }
    .tick { fill: var(--muted); font-family: "Oswald", sans-serif; }
    .cell { fill: var(--surface); stroke: var(--rule); }
    .cell.avant { stroke: var(--accent); }
    .cell.intro { fill: var(--ink); stroke: var(--ink); }
    .box { fill: var(--rule); }
    .box.classic { fill: var(--faint); }
    .year { fill: var(--muted); font-family: "Oswald", sans-serif; }
    .brand { fill: var(--bg); font-family: "Oswald", sans-serif; font-weight: 600; }
    .thread { fill: none; stroke: var(--accent); stroke-linejoin: round; opacity: .55; }
    .knot { fill: var(--bg); stroke: var(--accent); }
    a { cursor: pointer; }
  `,
})
export class BoardMiniComponent {
  readonly data = inject(DataService);
  readonly T = input.required<Timeline>();
  readonly threads = input<Thread[]>([]);
  /** Real covers, or plain boxes. */
  readonly covers = input(true);
  readonly U = UNIT;
  readonly TOP = TOP;

  readonly L = computed(() => layout(this.T()));
  readonly lines = computed<Line[]>(() => threadLines(this.threads(), this.L()));
  readonly vb = computed(() => { const L = this.L(); return `0 ${TOP * UNIT} ${L.width * UNIT} ${L.height * UNIT}`; });
  hrefOf(n: Node): string { return `#/board?z=stop&at=${n.kind === 'intro' ? 'intro' : n.id}`; }
  pathOf(l: Line): string { return l.points.map((p, i) => `${i ? 'L' : 'M'}${p.x * UNIT} ${(p.y - 0.05) * UNIT}`).join(''); }
}
