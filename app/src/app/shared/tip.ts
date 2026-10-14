// The glossary tooltip: a term's name, its short line, "hear it" and "More →".

import { Component, ElementRef, afterRenderEffect, inject, untracked } from '@angular/core';
import { GlossaryService } from '../core/glossary.service';
import { SheetService } from '../core/sheet.service';
import { HearComponent } from './chips';
import { InlinePipe } from './md';

@Component({
  selector: 'app-glossary-tip',
  imports: [HearComponent, InlinePipe],
  template: `@if (glossary.tipConcept(); as c) {
    <div class="tip-name">{{ c.name }}</div>
    <div class="tip-short" [innerHTML]="c.short | inline"></div>
    <div class="tip-actions"><app-hear [concept]="c"/><button type="button" class="tip-more" (click)="more(c.id)">More →</button></div>
  }`,
  styles: `
    :host { position: absolute; z-index: 60; background: var(--surface); border: 1px solid var(--rule); border-radius: 8px; padding: 12px 14px; box-shadow: 0 10px 30px -10px rgba(0,0,0,.35); font-size: 15px; line-height: 1.45; }
    :host([hidden]) { display: none; }
    .tip-name { font: 600 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--accent); margin-bottom: 2px; }
    .tip-actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; margin-top: 10px; }
    .tip-more { background: none; border: 0; padding: 8px 0; cursor: pointer; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
    :host ::ng-deep .hear small { display: none; }
  `,
  host: {
    class: 'tip', role: 'tooltip',
    '[hidden]': '!glossary.tipFor()',
    '[style.left.px]': 'glossary.tipPlace().left',
    '[style.top.px]': 'glossary.tipPlace().top',
    '[style.width.px]': 'glossary.tipPlace().width',
  },
})
export class GlossaryTipComponent {
  readonly glossary = inject(GlossaryService);
  private readonly sheet = inject(SheetService);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  constructor() {
    // Once the tip has its size, place it above the term when there is no room below.
    afterRenderEffect(() => {
      if (!this.glossary.tipFor()) return;
      untracked(() => this.glossary.place(this.host.nativeElement.offsetHeight));
    });
  }

  more(id: string): void { this.glossary.hideTip(); this.sheet.openConcept(id); }
}
