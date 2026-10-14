// The bottom sheet and its concept pane. Ask more is AskComponent, in the same sheet.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { AskService } from '../core/ask.service';
import { DataService } from '../core/data.service';
import { SheetService } from '../core/sheet.service';
import { AskComponent } from './ask';
import { GlossPipe, InlinePipe, MdComponent } from './md';
import { HearComponent } from './chips';
import { fmt } from '../core/util';

@Component({
  selector: 'app-concept-sheet',
  imports: [InlinePipe, GlossPipe, MdComponent, HearComponent],
  template: `@if (concept(); as c) {
    <h2 id="sheet-title">{{ c.name }}</h2>
    <p class="short" [innerHTML]="c.short | inline"></p>
    <a class="sheet-page" [href]="'#/concept/' + c.id">Open the page →</a>
    <button type="button" class="sheet-page sheet-ask" (click)="openAsk(c.id)">Ask more →</button>
    <app-hear [concept]="c"/>
    <app-md [text]="c.body" [skip]="c.id"/>
    @if (c.listen) {<div class="box"><div class="caps">Listen for</div><div [innerHTML]="c.listen | gloss:c.id"></div></div>}
    @if (c.later) {<div class="box"><div class="caps">Where it goes next</div><div [innerHTML]="c.later | gloss:c.id"></div></div>}
    @if (uses().length) {
      <div class="used"><div class="caps muted" style="font-size:12px">In the notes</div>
        @for (u of uses(); track u.href) {<a [href]="u.href">{{ u.label }}</a>}
      </div>
    }
  }`,
  styles: `
    h2 { font: 600 30px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 0 40px 6px 0; }
    .short { font-style: italic; color: var(--muted); font-size: 18px; margin: 0 0 16px; }
    .box { border-top: 1px solid var(--rule); padding-top: 12px; margin-top: 16px; }
    .box .caps { font-size: 12px; color: var(--accent); margin-bottom: 4px; }
    .used { margin-top: 18px; }
    .used a { display: block; padding: 8px 0; border-bottom: 1px solid var(--rule); text-decoration: none; font-size: 15px; }
    .sheet-page { display: inline-block; margin: 0 0 14px; color: var(--accent); text-decoration: none; font: 500 13px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; padding: 6px 0; }
    .sheet-ask { border: 0; background: none; cursor: pointer; margin-left: 18px; }
    :host ::ng-deep .hear { margin: 0 0 16px; }
  `,
})
export class ConceptSheetComponent {
  private readonly data = inject(DataService);
  private readonly sheet = inject(SheetService);
  private readonly ask = inject(AskService);
  readonly id = input.required<string>();
  readonly concept = computed(() => this.data.concept(this.id()));

  /** The loaded data, or undefined while loading and on an error. */
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : undefined));

  private readonly load = resource({
    params: () => this.id(),
    loader: ({ params: id }) => this.data.conceptUses(id).catch(() => null),
  });

  /** Where the concept is heard: its pairings first, then every note that names it. */
  readonly uses = computed(() => {
    const id = this.id(), lib = this.data.lib(), u = this.page();
    const out: { href: string; label: string }[] = [];
    for (const p of lib?.pairings || []) if (p.concept === id) out.push({ href: `#/pair/${p.id}`, label: `Pairing: ${p.title}` });
    for (const n of u?.notes || []) out.push({ href: `#/album/${n.album}/${n.track}?t=${n.t}`, label: `${n.trackTitle} · ${fmt(n.t)} — ${n.title}` });
    return out;
  });

  openAsk(concept: string): void { this.sheet.openAsk({ route: 'concept', concept, player: this.ask.playing() }); }
}

@Component({
  selector: 'app-sheet',
  imports: [ConceptSheetComponent, AskComponent],
  template: `@if (sheet.state(); as s) {
    <div class="sheet-backdrop" (click)="sheet.close()"></div>
    <div class="sheet-panel" role="dialog" aria-modal="true" aria-labelledby="sheet-title">
      <button type="button" class="sheet-close" (click)="sheet.close()" aria-label="Close">×</button>
      <div id="sheet-body">
        @switch (s.kind) {
          @case ('concept') {<app-concept-sheet [id]="s.id"/>}
          @case ('ask') {<app-ask [ctx]="s.ctx"/>}
        }
      </div>
    </div>
  }`,
  styles: `
    :host { position: fixed; inset: 0; z-index: 50; }
    :host([hidden]) { display: none; }
    .sheet-backdrop { position: absolute; inset: 0; background: rgba(0,0,0,.45); }
    .sheet-panel { position: absolute; left: 0; right: 0; bottom: 0; max-height: 86vh; overflow: auto; background: var(--bg); border-radius: 14px 14px 0 0; padding: 26px 20px calc(28px + env(safe-area-inset-bottom)); box-shadow: 0 -10px 40px rgba(0,0,0,.3); }
    @media (min-width: 680px) { .sheet-panel { left: 50%; right: auto; width: 620px; transform: translateX(-50%); bottom: 6vh; border-radius: 10px; } }
    .sheet-close { position: absolute; top: 8px; right: 10px; width: 44px; height: 44px; border: 0; background: none; font-size: 30px; line-height: 1; cursor: pointer; color: var(--muted); }
  `,
  host: { class: 'sheet', '[hidden]': '!sheet.state()' },
})
export class SheetComponent {
  readonly sheet = inject(SheetService);

  constructor() {
    effect(() => { document.body.style.overflow = this.sheet.state() ? 'hidden' : ''; });
  }
}
