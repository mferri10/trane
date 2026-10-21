// One record of a stop as a card: cover, label and year, title with the heard mark, artist, personnel, history,
// reception, importance, a play button for the featured track. `small` is the further-answer shape: the cover, the
// year, the title, the relation line and the play button. "▸ Tracks and sources" unfolds the card in place to the
// album's text, tracks and sources (`RecordFoldComponent`, trane-a56); open it reads "▾ Fold". The open state is the
// page's (`?open=`): the button carries `data-open=<record>` and the page's click handler toggles it, so a tap is a
// history entry. A card with no `foldable` host (the stop pane on the board, gone with trane-a58) shows no button.

import { Component, computed, inject, input } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { key } from '../core/util';
import { HeardComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { MdComponent } from '../shared/md';
import { RecordFoldComponent } from './record-fold';
import type { Stop, StopRecord, Trace } from '../core/types';

export const offDrive = (r: StopRecord) => (r.state === 'not_owned' ? 'Not on the drive.' : 'On the drive. Not annotated yet.');

@Component({
  selector: 'app-stop-card',
  imports: [HeardComponent, IconComponent, MdComponent, CoverDirective, RecordFoldComponent],
  template: `@if (r(); as r) {
    <div class="card-head">
      <img class="cover" [appCover]="r.id" [size]="small() ? 56 : 84" alt="" loading="lazy">
      <div class="head-text">
        <div class="by caps">{{ label() }} · <span class="num">{{ r.year }}</span></div>
        <h3>{{ r.title }}<app-heard [on]="heard()?.records?.[r.id]"/></h3>
        <div class="muted">{{ r.artist }}</div>
      </div>
    </div>
    @if (small()) {
      @if (r.relation) {<app-md class="rel" [text]="r.relation"/>}
    } @else {
      @if (r.personnel.length) {<ul class="personnel">@for (p of r.personnel; track $index) {<li>{{ p }}</li>}</ul>}
      @if (r.history) {<app-md [text]="r.history"/>} @else if (!r.reception && !r.importance && r.why) {<app-md [text]="r.why"/>}
      @if (r.reception) {<h4 class="caps">At the time</h4><app-md [text]="r.reception"/>}
      @if (r.importance) {<h4 class="caps">Why it matters</h4><app-md [text]="r.importance"/>}
    }
    @if (r.album) {
      <div class="feat">
        @if (featured(); as f) {
          <button type="button" class="tbtn play sm" [attr.aria-label]="playing() ? 'Pause' : 'Play'" (click)="toggle()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
          <span class="line"><b>Featured</b> · {{ f.title }}</span>
        }
        @if (foldable()) {<button type="button" class="more unfold" [attr.data-open]="r.id" [attr.aria-expanded]="open()">{{ open() ? '▾ Fold' : '▸ Tracks and sources' }}</button>}
      </div>
      @if (foldable() && open()) {<app-record-fold [album]="r.album" [heard]="heard()" [personnel]="small()"/>}
    } @else {<p class="muted">{{ offDrive(r) }}</p>}
  }`,
  styles: `
    :host { display: block; margin-top: 28px; min-width: 0; }
    :host(.small) { margin-top: 0; }
    .card-head { display: flex; gap: 14px; align-items: center; }
    .cover { width: 84px; height: 84px; border-radius: 4px; object-fit: cover; background: var(--rule); flex: none; box-shadow: var(--shadow); }
    :host(.small) .cover { width: 56px; height: 56px; }
    .head-text { min-width: 0; }
    .by { font-size: 12px; color: var(--muted); }
    h3 { font: 600 24px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 2px 0 4px; }
    :host(.small) h3 { font-size: 18px; }
    h4 { font: 500 12px "Oswald", sans-serif; letter-spacing: .14em; color: var(--accent); margin: 16px 0 4px; }
    .personnel { margin: 12px 0; }
    app-md { margin-top: 10px; }
    .rel { font-size: 15px; }
    .feat { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin-top: 14px; }
    :host(.small) .feat { margin-top: 10px; }
    .feat .tbtn { flex: none; }
    .line { font-size: 14px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .line b { font-weight: 600; color: var(--accent); }
    .more { margin-left: auto; border: 0; background: none; padding: 6px 0; color: var(--accent); cursor: pointer; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
  `,
  host: { '[class.small]': 'small()', '[class.open]': 'open()' },
})
export class StopCardComponent {
  readonly player = inject(PlayerService);
  readonly r = input.required<StopRecord>();
  readonly v = input.required<Stop>();
  readonly label = input('');
  readonly heard = input<Trace | null>(null);
  readonly small = input(false);
  /** The host offers the unfold (the page's block), and whether this card is open. */
  readonly foldable = input(false);
  readonly open = input(false);
  offDrive = offDrive;

  /** The featured track, from the stop's album lists; else the album's first track. */
  readonly featured = computed(() => {
    const r = this.r(), a = r.album ? this.v().albums[r.album] : null;
    return a?.tracks.find((t) => t.id === r.featured) || a?.tracks[0] || null;
  });
  private readonly key = computed(() => { const f = this.featured(), a = this.r().album; return f && a ? key(a, f.id) : null; });
  readonly following = computed(() => !!this.key() && this.player.loaded() === this.key());
  readonly playing = computed(() => this.following() && !this.player.paused());

  toggle(): void {
    const f = this.featured(), a = this.r().album;
    if (!f || !a) return;
    if (this.following()) this.player.toggle();
    else void this.player.play({ album: a, track: f.id, at: this.player.savedPos(a, f.id) });
  }
}
