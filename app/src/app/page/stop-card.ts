// One record of a stop as a slim card (trane-a73): the cover, the label and year, the title with the listened ✓ of its
// album (trane-a76), the artist, the featured track folded, "Album page →". The cover and the title also open the album
// page. History, personnel, "At the time" and "Why it matters" are on the album page's Intro tab (trane-a72), not here.
// `small` is the further-answer shape: a smaller cover and title, and the relation line. A record with no album YAML has
// no album page: its cover and title stay plain, with the offDrive line.

import { Component, computed, inject, input, signal } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { key } from '../core/util';
import { MarksService } from '../core/marks.service';
import { DoneComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { IconComponent } from '../shared/icon';
import { MdComponent } from '../shared/md';
import type { Stop, StopRecord } from '../core/types';

export const offDrive = (r: StopRecord) => (r.state === 'not_owned' ? 'Not on the drive.' : 'On the drive. Not annotated yet.');

@Component({
  selector: 'app-stop-card',
  imports: [DoneComponent, IconComponent, MdComponent, CoverDirective],
  template: `@if (r(); as r) {
    <div class="card-head">
      @if (r.album) {<a class="cover-link" [href]="'#/album/' + r.album" tabindex="-1" aria-hidden="true"><img class="cover" [appCover]="r.id" [size]="small() ? 56 : 84" alt="" loading="lazy"></a>}
      @else {<img class="cover" [appCover]="r.id" [size]="small() ? 56 : 84" alt="" loading="lazy">}
      <div class="head-text">
        <div class="by caps">{{ label() }} · <span class="num">{{ r.year }}</span></div>
        <h3>@if (r.album) {<a class="title" [href]="'#/album/' + r.album">{{ r.title }}</a>} @else {<span>{{ r.title }}</span>}<app-done [on]="marks.has('album', r.album)"/></h3>
        <div class="muted">{{ r.artist }}</div>
      </div>
    </div>
    @if (small() && r.relation) {<app-md class="rel" [text]="r.relation"/>}
    @if (r.album) {
      <div class="feat">
        @if (featured(); as f) {
          <!-- Folded by default (op1); open while its track is loaded, so a playing track never hides its button. -->
          <details class="listen" [open]="opened() || following()" (toggle)="opened.set($any($event.target).open)">
            <summary><b>Featured</b> · {{ f.title }}</summary>
            <div class="play-row">
              <button type="button" class="tbtn play sm" [attr.aria-label]="playing() ? 'Pause' : 'Play'" (click)="toggle()"><app-icon [name]="playing() ? 'pause' : 'play'"/></button>
              <span class="small muted">{{ playing() ? 'Playing' : 'Play the track' }}</span>
            </div>
          </details>
        }
        <a class="more album" [href]="'#/album/' + r.album">Album page →</a>
      </div>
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
    h3 a, .cover-link { color: inherit; text-decoration: none; }
    h3 a:hover { color: var(--accent); }
    .cover-link { display: block; flex: none; line-height: 0; }
    app-md { margin-top: 10px; }
    .rel { font-size: 15px; }
    .feat { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 8px 12px; margin-top: 14px; }
    :host(.small) .feat { margin-top: 10px; }
    .listen { min-width: 0; flex: 1 1 auto; }
    .listen summary { cursor: pointer; padding: 6px 0; font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .listen summary b { font-weight: 600; color: var(--accent); }
    .play-row { display: flex; align-items: center; gap: 10px; padding: 4px 0 2px; }
    .play-row .tbtn { flex: none; }
    .small { font-size: 13px; }
    .more { margin-left: auto; padding: 6px 0; color: var(--accent); text-decoration: none; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
  `,
  host: { '[class.small]': 'small()' },
})
export class StopCardComponent {
  readonly player = inject(PlayerService);
  readonly r = input.required<StopRecord>();
  readonly v = input.required<Stop>();
  readonly label = input('');
  readonly marks = inject(MarksService);
  readonly small = input(false);
  /** The featured fold, as the user left it; it also shows open while the track is loaded. */
  readonly opened = signal(false);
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
