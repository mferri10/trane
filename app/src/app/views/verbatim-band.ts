// VERBATIM: what was written about the record rides a band at the bottom of the album page (trane-a64, Part 3). It
// replaced the excerpt lists of the "What was written" pane (op4 A). One card at a time on a phone, two on a wide
// window: the quote (clamped to four lines), the short citation, the track and the time it points to. A card swaps
// for the next every 12 s. While a track of this album plays, its excerpts come first, from the playhead on, then the
// album's general ones (op5 A, `beltOrder`); the order is taken again when the playing track changes. A tap on a
// card opens the excerpt pane (`p=excerpt:<album>:<id>`, the album page's click handler); the belt holds while that
// pane is open, while the pointer is over the band, and while the reader holds it. The time plays from there
// (`data-play`). Prev and next step by hand. Reduced motion: a plain swap. Only the cards in view are rendered.
// The band can fold to its label line; the fold is kept in this browser.

import { Component, DestroyRef, ElementRef, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { PanelService } from '../panel/panel.service';
import { PlayerService } from '../core/player.service';
import { fmt, store } from '../core/util';
import { shortCite } from '../shared/labels';
import { InlinePipe } from '../shared/md';
import { beltOrder } from './album-pure';
import type { Album, Excerpt } from '../core/types';

const SWAP_MS = 12000;

@Component({
  selector: 'app-verbatim-band',
  imports: [InlinePipe],
  template: `
    <div class="bar">
      <span class="label">Verbatim</span>
      <span class="count num">{{ pos() + 1 }}@if (per() > 1 && order().length > 1) {–{{ last() }}} / {{ order().length }}</span>
      @if (follows(); as t) {<span class="follows muted">· {{ t }} first</span>}
      <span class="ctl">
        @if (!folded()) {
          <button type="button" class="prev" aria-label="Previous excerpt" (click)="step(-1)">‹</button>
          <button type="button" class="hold" [attr.aria-pressed]="held()" [attr.aria-label]="held() ? 'Run the belt' : 'Hold the belt'" (click)="held.set(!held())">{{ held() ? '▶' : '❙❙' }}</button>
          <button type="button" class="next" aria-label="Next excerpt" (click)="step(1)">›</button>
        }
        <button type="button" class="fold" [attr.aria-expanded]="!folded()" [attr.aria-label]="folded() ? 'Show the excerpts' : 'Fold the band'" (click)="setFolded(!folded())">{{ folded() ? '▴' : '▾' }}</button>
      </span>
    </div>
    @if (!folded()) {
      <div class="cards" [style.--per]="per()">
        @for (e of shown(); track e.id; let i = $index) {
          <article class="card" [style.--i]="i" animate.enter="slide-in" animate.leave="slide-out">
            <button type="button" class="body" [attr.data-pane]="'excerpt:' + album().id + ':' + e.id">
              <span class="quote" [innerHTML]="e.quote | inline"></span>
              <span class="cite">{{ short(e.cite) }} <span class="more">more →</span></span>
            </button>
            @if (e.track) {
              <div class="at">
                @if (e.t != null) {<button type="button" class="play" [attr.data-play]="album().id + '/' + e.track + '/' + e.t">▶ <span class="num">{{ fmtT(e.t) }}</span></button>}
                <span class="muted">{{ trackTitle(e) }}</span>
              </div>
            }
          </article>
        }
      </div>
    }
  `,
  styles: `
    :host { display: block; position: sticky; bottom: 0; z-index: 4; min-width: 0; margin: 0 -12px; padding: 8px 12px calc(10px + env(safe-area-inset-bottom));
      background: color-mix(in srgb, var(--surface) 96%, transparent); -webkit-backdrop-filter: blur(8px); backdrop-filter: blur(8px);
      border-top: 2px solid var(--accent); box-shadow: 0 -6px 18px rgba(0,0,0,.08); }
    .bar { display: flex; align-items: center; gap: 10px; min-height: 36px; }
    .label { font: 600 14px "Oswald", sans-serif; letter-spacing: .22em; text-transform: uppercase; color: var(--accent); }
    .count { font: 400 12px "Oswald", sans-serif; color: var(--muted); }
    .follows { font: 400 12px "Oswald", sans-serif; letter-spacing: .06em; text-transform: uppercase; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
    .ctl { margin-left: auto; display: flex; gap: 4px; flex: none; }
    .ctl button { width: 36px; height: 36px; border: 1px solid var(--rule); border-radius: 50%; background: none; cursor: pointer; color: var(--ink); font: 500 16px/1 "Oswald", sans-serif; }
    .ctl .hold { font-size: 11px; }
    .cards { position: relative; display: grid; grid-template-columns: repeat(var(--per, 1), minmax(0, 1fr)); gap: 16px; margin-top: 6px; overflow: hidden; }
    .card { min-width: 0; display: grid; align-content: start; gap: 6px; border-left: 3px solid var(--rule); padding: 2px 0 2px 12px; }
    .body { display: grid; gap: 6px; text-align: left; border: 0; background: none; padding: 0; cursor: pointer; color: inherit; }
    .quote { font: 400 17px/1.4 "Newsreader", serif; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 4; line-clamp: 4; overflow: hidden; min-height: calc(4 * 1.4em); }
    .cite { font-size: 13px; color: var(--muted); }
    .more { color: var(--accent); font: 500 11px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; margin-left: 6px; }
    .body:hover .more { text-decoration: underline; }
    .at { display: flex; align-items: center; gap: 10px; font-size: 13px; min-width: 0; }
    .at .muted { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .play { border: 1px solid var(--rule); border-radius: 999px; background: none; padding: 4px 10px; cursor: pointer; color: var(--accent); font: 500 12px "Oswald", sans-serif; flex: none; }
    /* The belt: the new card slides in from the right, the old one slides out to the left over it. */
    .slide-in { animation: belt-in .45s ease both; }
    .slide-out { position: absolute; top: 0; bottom: 0; left: calc(var(--i) * (100% + 16px) / var(--per, 1)); width: calc((100% - (var(--per, 1) - 1) * 16px) / var(--per, 1)); animation: belt-out .45s ease both; }
    @keyframes belt-in { from { transform: translateX(48px); opacity: 0; } to { transform: none; opacity: 1; } }
    @keyframes belt-out { from { transform: none; opacity: 1; } to { transform: translateX(-48px); opacity: 0; } }
    @media (prefers-reduced-motion: reduce) { .slide-in, .slide-out { animation: none; } .slide-out { display: none; } }
    @media (max-width: 679px) { :host { margin: 0 -16px; padding-left: 16px; padding-right: 16px; } .quote { font-size: 16px; } }
  `,
  host: { '(mouseenter)': 'hover.set(true)', '(mouseleave)': 'hover.set(false)', '[class.folded]': 'folded()' },
})
export class VerbatimBandComponent {
  private readonly player = inject(PlayerService);
  private readonly panel = inject(PanelService);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly album = input.required<Album>();
  short = shortCite;

  /** Two cards side by side from 900 px of window width. */
  private readonly mq = window.matchMedia('(min-width: 900px)');
  readonly per = signal(this.mq.matches ? 2 : 1);
  readonly hover = signal(false);
  readonly held = signal(false);
  readonly folded = signal(store.get('trane-verbatim-folded') === '1');
  readonly pos = signal(0);

  /** The track of this album that plays, with the playhead read once: the order is taken per track, not per frame. */
  private readonly playing = computed(() => {
    const k = this.player.loaded(), a = this.album();
    if (!k || this.player.album() !== a.id) return null;
    return { track: this.player.track()!, t: untracked(() => this.player.time()) };
  });
  readonly order = computed(() => beltOrder(this.album().literature || [], this.playing()));
  readonly shown = computed(() => {
    const o = this.order(), n = Math.min(this.per(), o.length);
    return Array.from({ length: n }, (_, i) => o[(this.pos() + i) % o.length]);
  });
  readonly last = computed(() => ((this.pos() + this.per() - 1) % this.order().length) + 1);
  /** The playing track's title, when it has excerpts of its own on the belt. */
  readonly follows = computed(() => {
    const p = this.playing(), a = this.album();
    if (!p || !(a.literature || []).some((e) => e.track === p.track)) return null;
    return a.tracks.find((t) => t.id === p.track)?.title ?? null;
  });
  /** The belt holds: the pointer is over it, the reader holds it, or one of its excerpts is open in the pane. */
  readonly paused = computed(() => {
    const top = this.panel.top();
    return this.hover() || this.held() || this.folded() || (top?.kind === 'excerpt' && !!top.id?.startsWith(this.album().id + ':'));
  });

  constructor() {
    // A new order (another track plays): the belt starts again at its head.
    effect(() => { this.order(); untracked(() => this.pos.set(0)); });
    const onMq = () => this.per.set(this.mq.matches ? 2 : 1);
    this.mq.addEventListener('change', onMq);
    const timer = setInterval(() => { if (!untracked(() => this.paused())) this.step(1); }, SWAP_MS);
    // The band's height, for the Ask button that floats above it.
    const ro = new ResizeObserver(() => document.documentElement.style.setProperty('--band-h', `${this.host.nativeElement.offsetHeight}px`));
    ro.observe(this.host.nativeElement);
    inject(DestroyRef).onDestroy(() => {
      clearInterval(timer);
      this.mq.removeEventListener('change', onMq);
      ro.disconnect();
      document.documentElement.style.removeProperty('--band-h');
    });
  }

  step(d: number): void {
    const n = this.order().length;
    if (!n) return;
    this.pos.set((((this.pos() + d * this.per()) % n) + n) % n);
  }

  setFolded(on: boolean): void { this.folded.set(on); store.set('trane-verbatim-folded', on ? '1' : '0'); }

  trackTitle(e: Excerpt): string { return this.album().tracks.find((t) => t.id === e.track)?.title || e.track || ''; }
  fmtT(t: number): string { return fmt(t); }
}
