// A thread as a pane: one concept across the albums, clip after clip, in recording order. The concept pane and the
// pair pane open it. The cards are the Threads tab's (`page/thread-clips.ts`), with the same clip keys.

import { Component, computed, effect, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { ThreadClipsComponent } from '../page/thread-clips';
import { ChipsComponent } from '../shared/chips';
import { MdComponent } from '../shared/md';
import { PanelService } from './panel.service';

@Component({
  selector: 'app-thread-pane',
  imports: [ChipsComponent, MdComponent, ThreadClipsComponent],
  template: `@if (th(); as th) {
    <div class="pair-head"><div class="years">Thread · {{ th.clips.length }} clips</div><h2>{{ th.title }}</h2>
      @if (th.intro) {<app-md [text]="th.intro"/>}</div>
    <a class="tab" [href]="'#/threads/' + th.id">On the Threads tab →</a>
    <app-thread-clips [id]="th.id"/>
    <app-chips [ids]="[th.concept]" style="margin:16px 0 0"/>
  } @else if (data.lib()) {<div class="loading">No such thread</div>}`,
  styles: `
    .pair-head { padding: 0 0 6px; }
    .pair-head h2 { font: 600 30px/1 "Oswald", sans-serif; text-transform: uppercase; margin: 4px 0 10px; }
    .tab { display: inline-block; color: var(--accent); text-decoration: none; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; padding: 4px 0; }
  `,
})
export class ThreadPaneComponent {
  readonly data = inject(DataService);
  private readonly panel = inject(PanelService);
  readonly id = input.required<string>();

  readonly th = computed(() => (this.data.lib()?.threads || []).find((x) => x.id === this.id()) ?? null);

  constructor() {
    effect(() => { const th = this.th(); if (th) this.panel.setLabel({ kind: 'thread', id: this.id() }, th.title); });
  }
}
