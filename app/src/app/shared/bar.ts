// The sticky now-playing bar. It follows the player on every route, the album page too (each track section there
// has its own transport, but the playing section may be off screen). It hides until something is loaded. Its link
// lands on the playing track's section of the album page, or on its row of the record page of the new version when the
// track was played from there (trane-a97). While a path plays (a run, trane-a111) the link leads back to the path, and
// two buttons move by step.

import { Component, ElementRef, afterRenderEffect, computed, inject } from '@angular/core';
import { PlayerService } from '../core/player.service';
import { FmtPipe } from './md';
import { CoverDirective } from './cover';
import { IconComponent } from './icon';

@Component({
  selector: 'app-player-bar',
  imports: [IconComponent, FmtPipe, CoverDirective],
  template: `@if (visible()) {
    <a class="pbar-link" [href]="href()" [attr.aria-label]="'Back to the music: ' + player.t()?.title">
      @if (player.a()?.record; as rec) {<img class="pbar-cover" [appCover]="rec" [size]="40" alt="">}
      <span class="pbar-text">
        <span class="pbar-title">{{ player.t()?.title }}</span>
        <span class="pbar-sub">@if (player.clip(); as clip) {<b>Clip</b> · {{ clip.label }}} @else if (player.run(); as run) {<b>{{ run.what ?? 'Path' }}</b> · {{ run.label }}} @else {{{ player.a()?.artist }} · {{ player.a()?.title }}}</span>
      </span>
      <span class="pbar-back" aria-hidden="true"><app-icon name="back"/></span>
    </a>
    <span class="pbar-time num">{{ player.time() | fmt }}</span>
    <span class="pbar-go">
    @if (player.run()) {<button type="button" class="pbar-step" aria-label="Back one step" (click)="player.skip(-1)"><app-icon name="prevTrack"/></button>}
    <button type="button" class="pbar-play" (click)="player.toggle()" [attr.aria-label]="player.paused() ? 'Play' : 'Pause'">
      <app-icon [name]="player.paused() ? 'play' : 'pause'"/>
    </button>
    @if (player.run()) {<button type="button" class="pbar-step" aria-label="Next step" [disabled]="!player.hasStep(1)" (click)="player.skip(1)"><app-icon name="nextTrack"/></button>}
    </span>
    <div class="pbar-scrub" (pointerdown)="down($event)" (pointermove)="move($event)" (pointerup)="scrubbing = false" (pointercancel)="scrubbing = false"><i [style.width.%]="progress() * 100"></i></div>
  }`,
  styles: `
    :host { position: fixed; top: 0; left: 0; right: 0; z-index: 40; display: grid; grid-template-columns: 1fr auto auto; align-items: center; gap: 10px;
      padding: calc(6px + env(safe-area-inset-top)) 12px 9px; background: color-mix(in srgb, var(--surface) 94%, transparent);
      -webkit-backdrop-filter: blur(10px); backdrop-filter: blur(10px); border-bottom: 1px solid var(--rule); }
    :host([hidden]) { display: none; }
    .pbar-link { display: flex; align-items: center; gap: 10px; min-width: 0; text-decoration: none; min-height: 44px; }
    .pbar-cover { width: 40px; height: 40px; border-radius: 3px; object-fit: cover; flex: none; background: var(--rule); }
    .pbar-text { display: flex; flex-direction: column; min-width: 0; flex: 1; line-height: 1.2; }
    .pbar-title { font: 600 15px "Newsreader", serif; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .pbar-sub { font: 400 11px "Oswald", sans-serif; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .pbar-sub b { color: var(--accent); font-weight: 500; }
    .pbar-back { flex: none; color: var(--muted); display: grid; }
    .pbar-time { font-size: 13px; color: var(--muted); }
    .pbar-play { width: 44px; height: 44px; border-radius: 50%; border: 0; background: var(--ink); color: var(--bg); display: grid; place-items: center; cursor: pointer; }
    .pbar-go { display: flex; align-items: center; gap: 2px; }
    .pbar-step { width: 40px; height: 44px; border: 0; background: none; color: var(--ink); display: grid; place-items: center; cursor: pointer; }
    .pbar-step:disabled { opacity: .3; cursor: default; }
    .pbar-scrub { position: absolute; left: 0; right: 0; bottom: -9px; height: 20px; cursor: pointer; touch-action: none; }
    .pbar-scrub::before { content: ""; position: absolute; left: 0; right: 0; bottom: 9px; height: 3px; background: var(--rule); }
    .pbar-scrub i { position: absolute; left: 0; bottom: 9px; height: 3px; width: 0; background: var(--accent); }
  `,
  host: { class: 'pbar', '[hidden]': '!visible()', '(window:resize)': 'measure()' },
})
export class PlayerBarComponent {
  readonly player = inject(PlayerService);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  scrubbing = false;

  readonly visible = computed(() => !!this.player.track());

  readonly href = computed(() => this.player.run()?.href ?? `${this.player.v2() ? '#/v2/record/' : '#/album/'}${this.player.album()}/${this.player.track()}`);

  /** Clip range when a clip plays, else the whole track. */
  private readonly range = computed<[number, number]>(() => {
    const c = this.player.clip();
    return c ? [c.start, c.end] : [0, this.player.duration() || 0];
  });

  readonly progress = computed(() => {
    const [from, to] = this.range();
    return to > from ? Math.min(1, Math.max(0, (this.player.time() - from) / (to - from))) : 0;
  });

  constructor() {
    // The page keeps room for the bar: `--bar-h` is its height, or 0 when it is hidden.
    afterRenderEffect(() => { this.visible(); this.measure(); });
  }

  measure(): void {
    document.documentElement.style.setProperty('--bar-h', this.visible() ? `${this.host.nativeElement.offsetHeight}px` : '0px');
  }

  down(e: PointerEvent): void {
    this.scrubbing = true;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    this.scrubTo(e);
  }

  move(e: PointerEvent): void { if (this.scrubbing) this.scrubTo(e); }

  private scrubTo(e: PointerEvent): void {
    const [from, to] = this.range();
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    this.player.seek(from + Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * (to - from));
  }
}
