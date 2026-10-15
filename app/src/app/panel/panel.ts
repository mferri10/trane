// The focus panel: a dock on the right of the board on a desktop (resizable by its left edge), a bottom sheet on a phone
// (full, or half so the board shows above it; the grip toggles). It renders the top pane of the stack and nothing else.
// The panel scrolls on its own; the board under it never moves.

import { Component, ElementRef, computed, effect, inject, untracked, viewChild } from '@angular/core';
import { KIND_LABEL } from './focus';
import { AskPaneComponent } from './ask-pane';
import { ConceptPaneComponent } from './concept-pane';
import { ExcerptPaneComponent } from './excerpt-pane';
import { PairPaneComponent } from './pair-pane';
import { PanelService, formatPane } from './panel.service';
import { StopPaneComponent } from './stop-pane';
import { TextPaneComponent } from './text-pane';
import { TheoryPaneComponent } from './theory-pane';
import { ThreadPaneComponent } from './thread-pane';

@Component({
  selector: 'app-panel',
  imports: [StopPaneComponent, TheoryPaneComponent, ExcerptPaneComponent, ConceptPaneComponent, TextPaneComponent, AskPaneComponent, ThreadPaneComponent, PairPaneComponent],
  template: `@if (panel.top(); as top) {
    <div class="grip" (pointerdown)="grab($event)" (pointermove)="drag($event)" (pointerup)="release($event)" (pointercancel)="release($event)" aria-hidden="true"><i></i></div>
    <div class="head">
      @if (below(); as b) {<button type="button" class="back" (click)="panel.pop()">‹ {{ b }}</button>} @else {<span></span>}
      <button type="button" class="close" (click)="panel.clear()" aria-label="Close the panel">×</button>
    </div>
    <div class="body" #body>
      @switch (top.kind) {
        @case ('stop') {<app-stop-pane [id]="top.id || ''"/>}
        @case ('theory') {<app-theory-pane [id]="top.id || ''"/>}
        @case ('excerpt') {<app-excerpt-pane [id]="top.id || ''"/>}
        @case ('concept') {<app-concept-pane [id]="top.id || ''"/>}
        @case ('text') {<app-text-pane [id]="top.id || ''"/>}
        @case ('thread') {<app-thread-pane [id]="top.id || ''"/>}
        @case ('pair') {<app-pair-pane [id]="top.id || ''"/>}
        @case ('ask') {<app-ask-pane/>}
      }
    </div>
  }`,
  styles: `
    :host { display: grid; grid-template-rows: auto auto minmax(0, 1fr); background: var(--bg); border-left: 1px solid var(--rule); position: relative; min-width: 0; }
    :host(:not(.open)) { display: none; }
    .grip { position: absolute; left: -5px; top: 0; bottom: 0; width: 10px; cursor: col-resize; touch-action: none; z-index: 2; }
    .grip i { display: none; }
    .head { display: flex; justify-content: space-between; align-items: center; min-height: 44px; padding: 0 4px 0 12px; border-bottom: 1px solid var(--rule); }
    .back { border: 0; background: none; padding: 8px 4px; cursor: pointer; color: var(--accent); font: 500 12px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .close { width: 44px; height: 44px; border: 0; background: none; font-size: 28px; line-height: 1; cursor: pointer; color: var(--muted); flex: none; }
    .body { overflow: auto; overscroll-behavior: contain; padding: 18px 20px 48px; -webkit-overflow-scrolling: touch; }
    @media (max-width: 679px) {
      :host { position: fixed; left: 0; right: 0; bottom: 0; top: calc(var(--bar-h, 0px) + 44px); z-index: 30; border-left: 0; border-top: 1px solid var(--rule); border-radius: 14px 14px 0 0; box-shadow: 0 -10px 40px rgba(0,0,0,.25); grid-template-rows: 22px auto minmax(0, 1fr); }
      :host(.half) { top: 50%; }
      .grip { position: static; width: auto; height: 22px; cursor: grab; display: grid; place-items: center; }
      .grip i { display: block; width: 44px; height: 5px; border-radius: 3px; background: var(--faint); }
      .body { padding: 14px 16px 40px; }
    }
  `,
  host: { '[class.open]': 'panel.isOpen()', '[class.half]': 'panel.narrow() && !panel.full()' },
})
export class PanelComponent {
  readonly panel = inject(PanelService);
  private readonly body = viewChild<ElementRef<HTMLElement>>('body');

  /** The pane under the top one, by name: the back button. */
  readonly below = computed(() => {
    const s = this.panel.stack(), p = s[s.length - 2];
    return p ? this.panel.labels()[formatPane(p)] || KIND_LABEL[p.kind] : null;
  });

  constructor() {
    // A new top pane starts at its top.
    effect(() => { this.panel.top(); untracked(() => { const el = this.body()?.nativeElement; if (el) el.scrollTop = 0; }); });
  }

  /* ---------------- the grip: resize on a desktop, half or full on a phone ---------------- */

  private start: { x: number; y: number; w: number } | null = null;
  private moved = false;

  grab(e: PointerEvent): void {
    this.start = { x: e.clientX, y: e.clientY, w: this.panel.width() };
    this.moved = false;
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  }

  drag(e: PointerEvent): void {
    if (!this.start) return;
    if (this.panel.narrow()) return;
    const w = this.start.w - (e.clientX - this.start.x);
    if (Math.abs(e.clientX - this.start.x) > 2) this.moved = true;
    this.panel.resize(w);
  }

  release(e: PointerEvent): void {
    if (!this.start) return;
    const dy = e.clientY - this.start.y;
    if (this.panel.narrow()) {
      // A pull of 40 px sets the sheet; a tap toggles it.
      if (dy > 40) this.panel.full.set(false);
      else if (dy < -40) this.panel.full.set(true);
      else if (Math.abs(e.clientX - this.start.x) < 10) this.panel.full.update((f) => !f);
    }
    this.start = null;
  }
}
