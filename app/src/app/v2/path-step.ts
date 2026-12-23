// One step of a path (trane-a99, trane-a111): the play button with the number of the step, the cover, the year, the
// track and its record, the line of the writer, the strip of the whole track with the window of the clip marked on it,
// the span of the clip and the reason that code has for it, and the user's "Listened" toggle.
// The step plays nothing itself: it asks the path (`path.ts`), which holds the run. A click on the strip asks for a time.
// The cover stands under the overlay while the step is still ahead, and in full colour once it was reached or marked.

import { Component, inject, input, output } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { PrefsService } from '../core/prefs.service';
import { ListenedComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { FmtPipe, MdComponent } from '../shared/md';
import { DuoDirective } from './duo';
import { V2StripComponent } from './strip';
import type { V2PathStep, V2Strip } from './types';

@Component({
  selector: 'app-v2-path-step',
  imports: [CoverDirective, DuoDirective, FmtPipe, IconComponent, ListenedComponent, MdComponent, V2StripComponent],
  template: `
    <div class="go">
      <button type="button" class="pbtn" [class.on]="playing()" [attr.aria-label]="(playing() ? 'Pause ' : 'Play from ') + s().title" (click)="toggle.emit()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
      <span class="no num" aria-hidden="true">{{ n() }}</span>
    </div>
    <a class="cover" [href]="'#/v2/record/' + s().record" [attr.aria-label]="s().record_title + ', the record'"><span [appDuo]="heard()" [live]="true"><img [appCover]="s().record" size="(max-width: 719px) 72px, 120px" alt="" loading="lazy"></span></a>
    <div class="what">
      <div class="yr num">{{ s().year || '' }}</div>
      <h3><a [href]="'#/v2/record/' + s().record + '/' + s().slug">{{ s().title }}</a></h3>
      <div class="rec"><a [href]="'#/v2/record/' + s().record">{{ s().record_title }}</a> · {{ s().artist }}</div>
    </div>
    <div class="more">
      @if (s().line) {<app-md class="line" [text]="s().line"/>}
      <app-v2-strip [strip]="strip()" [duration]="duration() || 0" [span]="s()" [now]="now() ? player.time() : null" [blind]="prefs.blind()" (seek)="seek.emit($event)"/>
      <div class="why"><span class="num">Clip {{ s().start | fmt }}–{{ s().end | fmt }}@if (duration()) { of {{ duration() | fmt }}}</span>@if (s().why) {<span class="reason">{{ s().why }}</span>}</div>
      <div class="foot"><app-listened kind="path" [id]="mark()"/>@if (s().new) {<span class="plate">New in this path</span>}</div>
    </div>
  `,
  styles: `
    :host { display: grid; grid-template-columns: 44px 120px minmax(0, 1fr); gap: 0 20px; padding: 20px 14px 18px; margin: 0 -14px; border-top: 1px solid var(--rule); scroll-margin: calc(var(--bar-h, 0px) + 8px) 0 24px; }
    :host(.now) { background: var(--card); }
    .go { grid-column: 1; grid-row: 1 / 3; display: grid; justify-items: center; align-content: start; gap: 8px; }
    .pbtn { width: 44px; height: 44px; padding: 0; border: 0; border-radius: 0; background: var(--ink); color: var(--paper); display: grid; place-items: center; cursor: pointer; }
    .pbtn.on { background: var(--cyan); color: var(--on-cyan); }
    @media (hover: hover) { .pbtn:not(.on):hover { background: var(--cyan-deep); } }
    .no { font: 600 17px/1 "Oswald", sans-serif; color: var(--muted); }
    .cover { grid-column: 2; grid-row: 1 / 3; align-self: start; display: block; width: 120px; height: 120px; box-shadow: 0 0 0 1.5px var(--ink); }
    .cover .duo { width: 100%; height: 100%; }
    .what { grid-column: 3; min-width: 0; }
    .yr { font: 600 26px/1 "Oswald", sans-serif; }
    h3 { font: 600 22px/1.12 "Oswald", sans-serif; letter-spacing: .01em; text-transform: uppercase; margin: 3px 0 2px; overflow-wrap: anywhere; }
    h3 a, .rec a { color: inherit; text-decoration: none; }
    .rec { font-size: 15.5px; color: var(--muted); } .rec a { font-style: italic; }
    @media (hover: hover) { h3 a:hover, .rec a:hover { color: var(--accent); text-decoration: underline; text-underline-offset: 3px; } }
    .more { grid-column: 3; min-width: 0; }
    .line { display: block; font-size: 17.5px; line-height: 1.42; max-width: 66ch; margin: 8px 0 12px; }
    app-v2-strip { margin-top: 10px; }
    :host(.now) app-v2-strip { --card: var(--paper); }
    .why { display: flex; flex-wrap: wrap; gap: 2px 16px; align-items: baseline; margin-top: 8px; font-size: 14px; line-height: 1.4; color: var(--muted); }
    .why .num { font: 500 12px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; }
    .foot { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-top: 10px; }
    @container paths (max-width: 719px) {
      :host { grid-template-columns: 44px 72px minmax(0, 1fr); gap: 0 12px; padding: 16px 0; margin: 0; }
      :host(.now) { box-shadow: -16px 0 0 0 var(--card), 16px 0 0 0 var(--card); }
      .go { grid-row: 1; } .cover { grid-row: 1; width: 72px; height: 72px; }
      .yr { font-size: 20px; } h3 { font-size: 18px; } .rec { font-size: 14.5px; }
      .more { grid-column: 1 / -1; } .line { font-size: 17px; }
    }
  `,
  host: { '[class.now]': 'now()' },
})
export class V2PathStepComponent {
  readonly player = inject(PlayerService);
  readonly prefs = inject(PrefsService);

  readonly s = input.required<V2PathStep>();
  /** The place of the step in the path, from 1. */
  readonly n = input.required<number>();
  /** The lanes of the track; null: it has no stems; undefined: they still load. */
  readonly strip = input<V2Strip | null | undefined>();
  readonly duration = input<number | null>(null);
  /** The run stands on this step; and it plays. */
  readonly now = input(false);
  readonly playing = input(false);
  /** The step was reached on this visit, or the user marked it. */
  readonly heard = input(false);
  /** The id of its "Listened" mark. */
  readonly mark = input.required<string>();
  readonly toggle = output<void>();
  readonly seek = output<number>();
}
