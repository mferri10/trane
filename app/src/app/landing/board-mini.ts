// The board in miniature: one SVG from the board's own geometry (`layout`), fitted to its box; sizes are in board
// units, so the picture is a map, not a counter-scaled board. The era tints, the twelve clusters with their covers
// and spines, the title strip, the thread shelf. No thread is drawn: the board at rest. Not the BoardComponent: that
// one owns gestures and writes the URL. A tap on a record opens the board on it; on a tint, on that era.

import { Component, computed, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { UNIT, edgePath, layout, type Node } from '../board/layout';
import type { Thread, Timeline } from '../core/types';

@Component({
  selector: 'app-board-mini',
  template: `@if (L(); as L) {
    <svg [attr.viewBox]="vb()" preserveAspectRatio="xMidYMid meet">
      @for (b of L.bands; track b.era.id + ':' + $index) {
        @if (!b.empty) {<a [attr.href]="'#/board?at=' + b.era.id"><rect class="band" [attr.x]="b.x * U" [attr.y]="b.y * U" [attr.width]="b.w * U" [attr.height]="b.h * U" rx="10"/>
          <text class="era" [attr.x]="(b.x + 0.2) * U" [attr.y]="(b.y + 0.3) * U" font-size="22">{{ b.era.title }}</text></a>}
      }
      @for (e of L.edges; track e.kind + e.from + e.to) {<path class="edge" [attr.d]="edgePath(e, L.byId)" stroke-width="3"/>}
      @for (n of L.nodes; track n.id) {
        <a [attr.href]="hrefOf(n)">
          <rect [class]="'node ' + n.kind" [class.avant]="n.r?.role === 'avant' && n.kind === 'record'" [attr.x]="n.x * U" [attr.y]="n.y * U" [attr.width]="n.w * U" [attr.height]="n.h * U" rx="6" stroke-width="2"/>
          @if (n.kind === 'record' && n.r) {
            @if (covers()) {<image [attr.href]="data.coverUrl(n.id, '160')" [attr.x]="(n.x + 0.07) * U" [attr.y]="(n.y + 0.07) * U" [attr.width]="(n.h - 0.14) * U" [attr.height]="(n.h - 0.14) * U" preserveAspectRatio="xMidYMid slice"/>}
            @else {<rect class="box" [class.classic]="n.r.role === 'classic'" [attr.x]="(n.x + 0.07) * U" [attr.y]="(n.y + 0.07) * U" [attr.width]="(n.h - 0.14) * U" [attr.height]="(n.h - 0.14) * U" rx="3"/>}
            @if (!n.small) {<text class="year" [attr.x]="(n.x + n.h + 0.02) * U" [attr.y]="(n.y + 0.42) * U" font-size="26">{{ n.r.year }}</text>}
          } @else if (n.kind === 'intro') {
            <text class="brand" [attr.x]="(n.x + 0.2) * U" [attr.y]="(n.y + n.h / 2) * U" font-size="44" dominant-baseline="middle">TRANE</text>
          } @else if (n.kind === 'thread' && n.thread) {
            <circle class="knot" [attr.cx]="(n.x + 0.25) * U" [attr.cy]="(n.y + n.h / 2) * U" r="9" stroke-width="3"/>
          }
        </a>
      }
    </svg>
  }`,
  styles: `
    :host { display: block; width: 100%; }
    svg { display: block; width: 100%; height: auto; }
    .band { fill: color-mix(in srgb, var(--rule) 26%, transparent); }
    .era { fill: var(--muted); font-family: "Oswald", sans-serif; text-transform: uppercase; letter-spacing: .08em; }
    .edge { fill: none; stroke: var(--faint); }
    .node { fill: var(--surface); stroke: var(--rule); }
    .node.avant { stroke: var(--accent); }
    .node.intro { fill: var(--ink); stroke: var(--ink); }
    .node.pairing { fill: var(--bg); }
    .box { fill: var(--rule); }
    .box.classic { fill: var(--faint); }
    .year { fill: var(--muted); font-family: "Oswald", sans-serif; }
    .brand { fill: var(--bg); font-family: "Oswald", sans-serif; font-weight: 600; }
    .knot { fill: var(--surface); stroke: var(--accent); }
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
  readonly edgePath = edgePath;

  readonly L = computed(() => layout(this.T(), [], { pairings: this.data.lib()?.pairings || [], threads: this.threads() }));
  readonly vb = computed(() => { const L = this.L(); return `0 0 ${L.width * UNIT} ${L.height * UNIT}`; });
  hrefOf(n: Node): string { return n.kind === 'record' ? `#/board?at=${n.id}` : n.kind === 'thread' ? `#/board?at=thread:${n.thread!.id}&on=${n.thread!.id}` : n.kind === 'pairing' ? `#/board?at=${n.stop}` : '#/board'; }
}
