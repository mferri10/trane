// The glossary: markdown with terms underlined, the tooltip on a term, "hear it". The sheet is SheetService.

import { Injectable, computed, inject, signal } from '@angular/core';
import { NavigationStart, Router } from '@angular/router';
import { DataService } from './data.service';
import { PlayerService } from './player.service';
import { SheetService } from './sheet.service';
import { buildMatcher, gloss as glossHtml, inline as inlineHtml, md as mdHtml } from './md';
import type { Concept } from './types';

export interface TipPlace { left: number; top: number; width: number }

@Injectable({ providedIn: 'root' })
export class GlossaryService {
  private readonly data = inject(DataService);
  private readonly player = inject(PlayerService);
  private readonly sheet = inject(SheetService);

  readonly matcher = computed(() => { const lib = this.data.lib(); return lib ? buildMatcher(lib.concepts) : null; });

  constructor() {
    inject(Router).events.subscribe((e) => { if (e instanceof NavigationStart) this.hideTip(); });
  }

  md(text: string | null | undefined, skip?: string | null): string { return mdHtml(text, this.matcher(), { skip }); }
  inline(text: string | null | undefined): string { return inlineHtml(text); }
  gloss(html: string, skip?: string | null): string { return glossHtml(html, this.matcher(), skip); }

  /** Play a concept's clip through the one player. */
  hear(c: Concept | null): void {
    const k = c?.clip;
    if (!c || !k) return;
    void this.player.play({ album: k.album, track: k.track, clip: { key: `concept:${c.id}`, start: k.start, end: k.end, label: k.label || c.name } });
  }

  /* ---------------- tooltip ---------------- */
  // Hover (mouse) or first tap (touch) shows the tooltip. A tap on the same term while its
  // tooltip is open, or a click with a mouse, opens the sheet.

  readonly tipFor = signal<HTMLElement | null>(null);
  readonly tipConcept = computed(() => this.data.concept(this.tipFor()?.dataset['term']));
  readonly tipPlace = signal<TipPlace>({ left: 0, top: 0, width: 320 });
  private hoverTimer: ReturnType<typeof setTimeout> | null = null;
  readonly finePointer = window.matchMedia('(hover: hover) and (pointer: fine)');

  showTip(el: HTMLElement): void {
    if (!this.data.concept(el.dataset['term'])) return;
    this.tipFor.set(el);
    this.place();
  }

  hideTip(): void { this.tipFor.set(null); }

  /** Where the tip sits: under the term, or above it when there is no room. `height` is the tip's own height. */
  place(height = 0): void {
    const el = this.tipFor();
    if (!el) return;
    const r = el.getBoundingClientRect();
    const gutter = 16, w = Math.min(320, window.innerWidth - 2 * gutter);
    const left = Math.min(Math.max(gutter, r.left + r.width / 2 - w / 2), window.innerWidth - gutter - w);
    const below = r.bottom + 8;
    const top = below + height > window.innerHeight - gutter && r.top - 8 - height > gutter ? r.top - 8 - height : below;
    this.tipPlace.set({ left: left + window.scrollX, top: top + window.scrollY, width: w });
  }

  /** A tap or click on a term. */
  termClick(term: HTMLElement): void {
    if (this.tipFor() === term || this.finePointer.matches) { this.hideTip(); this.sheet.openConcept(term.dataset['term']!); }
    else this.showTip(term);
  }

  termKey(term: HTMLElement): void {
    if (this.tipFor() === term) { this.hideTip(); this.sheet.openConcept(term.dataset['term']!); }
    else this.showTip(term);
  }

  hover(target: EventTarget | null): void {
    if (!this.finePointer.matches) return;
    const el = target as HTMLElement | null;
    const term = el?.closest?.('dfn[data-term]') as HTMLElement | null;
    if (this.hoverTimer) clearTimeout(this.hoverTimer);
    if (term) { if (this.tipFor() !== term) this.hoverTimer = setTimeout(() => this.showTip(term), 150); return; }
    if (el?.closest?.('.tip')) return;
    if (this.tipFor()) this.hoverTimer = setTimeout(() => this.hideTip(), 250);
  }
}
