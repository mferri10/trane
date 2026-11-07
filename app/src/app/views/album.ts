// The album page at `#/album/<id>` and `#/album/<id>/<track>?t=<s>` (docs/ux-map.md, "The album page"; trane-a64,
// tabs trane-a72). A record card's "Album page →" leads here. The head: the tab bar (Albums lit, trane-a71), "←
// previous album" and "next album →" in the Albums tab's order, the back link to the record's stop, the cover, the
// artist and year, the title, `recorded`, and the page-wide switches (Listen blind, the click, Edit). On a phone a
// horizontal swipe on the head steps to the previous or the next album.
// Under the head, the tab strip (`AlbumTabsComponent`): Intro, then one tab per track. One tab shows at a time: the
// intro (`AlbumIntroComponent`), or one track whole (`TrackSectionComponent`). A horizontal swipe on the body steps one
// tab, except on the strip, the roll and the grid, which take touch to seek. The VERBATIM band rides the bottom.
// The URL names the open tab: `#/album/<id>` is the intro, `#/album/<id>/<track>?t=<s>` opens that track at `t`. A tab
// change replaces the entry. When the player moves on to the next track of this album (the track ended, or a track
// button) and the ending track's tab is open, the next track's tab opens; from any other tab the strip only marks
// the new track (pre-brief q1 B).

import { Component, ElementRef, afterRenderEffect, computed, effect, inject, input, resource, untracked, viewChild } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { DataService } from '../core/data.service';
import { PlayerService } from '../core/player.service';
import { PrefsService } from '../core/prefs.service';
import { TraceService } from '../core/trace.service';
import { PanelComponent } from '../panel/panel';
import { PanelService, parsePane } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { RailComponent } from '../page/rail';
import { TabsComponent } from '../page/tabs';
import { albumNeighbours } from '../page/pure';
import { HeardComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { albumUrl, openTab, stepTab, swipeDir } from './album-pure';
import { AlbumIntroComponent } from './album-intro';
import { AlbumTabsComponent } from './album-tabs';
import { TrackSectionComponent } from './track-section';
import { VerbatimBandComponent } from './verbatim-band';

/** The player moved on to the next track: true opens its tab from any tab; false only from the ending track's tab
 * (pre-brief q1 B: a reader on the intro stays there). */
const FOLLOW_ALWAYS = false;

/** Touch on these seeks or scrolls on its own: a swipe that starts there never changes the tab. */
const NO_SWIPE = 'app-strip, app-roll, app-form-panel, app-nudge, app-verbatim-band, input, textarea, select';

@Component({
  selector: 'app-album',
  imports: [AlbumIntroComponent, AlbumTabsComponent, CoverDirective, HeardComponent, PanelComponent, RailComponent, TabsComponent, TrackSectionComponent, VerbatimBandComponent],
  template: `
    <app-rail tab="albums" [current]="v()?.a?.record || v()?.a?.id || null" [here]="false"/>
    <div class="page" [class.blind]="prefs.blind()">
      @if (v(); as v) {
        <header class="album-head" (touchstart)="swipeStart($event)" (touchend)="swipeEnd($event, 'album')">
          <app-tabs tab="albums"/>
          <nav class="near" aria-label="Albums">
            @if (v.prev; as r) {<a class="prev" [href]="'#/album/' + r.album" rel="prev"><span class="dir">←</span> <span class="nt">{{ r.title }}</span></a>} @else {<span></span>}
            @if (v.next; as r) {<a class="next" [href]="'#/album/' + r.album" rel="next"><span class="nt">{{ r.title }}</span> <span class="dir">→</span></a>}
          </nav>
          @if (v.stop; as s) {<a class="back" [href]="'#/stops/' + s.id">← The stop · {{ s.title }}</a>}
          <div class="top">
            <img class="cover" [appCover]="v.a.record || v.a.id" [size]="132" alt="">
            <div class="top-text">
              <div class="by">{{ v.a.artist }} · <span class="num">{{ v.a.year }}</span></div>
              <h1>{{ v.a.title }}<app-heard [on]="heard()?.records?.[v.a.record || v.a.id]"/></h1>
              @if (v.a.recorded) {<div class="rec">{{ v.a.recorded }}</div>}
            </div>
          </div>
          <div class="tools">
            <button type="button" class="pill" id="blind" [attr.aria-pressed]="prefs.blind()" (click)="prefs.setBlind(!prefs.blind())">Listen blind</button>
            <button type="button" class="pill" id="click" [attr.aria-pressed]="player.clickOn()" (click)="player.setClick(!player.clickOn())">Click on beats</button>
            <button type="button" class="pill" id="edit" [attr.aria-pressed]="prefs.edit()" (click)="prefs.setEdit(!prefs.edit())">Edit</button>
          </div>
          <div class="blind-note">Listening blind. The grid, the lanes and the notes are hidden. Tap “Listen blind” to bring them back.</div>
        </header>
        <div class="tabs-anchor" #anchor></div>
        <app-album-tabs [a]="v.a" [open]="open()" [playing]="player.loaded()" [heard]="heard()" (pick)="goTab($event)"/>
        <div class="body" role="tabpanel" (touchstart)="swipeStart($event)" (touchend)="swipeEnd($event, 'tab')">
          @if (open(); as id) {
            @for (t of v.a.tracks; track t.id) {
              @if (t.id === id) {<app-track-section [a]="v.a" [t]="t" [heard]="heard()" (go)="goTab($event)"/>}
            }
          } @else {
            <app-album-intro [a]="v.a" [heard]="heard()" (open)="goTab($event)"/>
          }
        </div>
        @if (v.a.literature?.length) {<app-verbatim-band [album]="v.a"/>}
      } @else if (load.error(); as err) {
        <div class="loading">Something went wrong: {{ err }}</div>
      } @else {
        <div class="loading caps">Loading…</div>
      }
    </div>
    <app-panel/>
  `,
  styles: `
    /* The page's three columns (page/page.ts): the rail, the album, the panel. */
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "rail panel" "page panel"; grid-template-rows: auto minmax(0, 1fr); align-items: start; --rail-h: 44px; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    @media (min-width: 900px) {
      :host { grid-template-columns: 168px minmax(0, 1fr) 0; grid-template-areas: "rail page panel"; grid-template-rows: minmax(0, 1fr); --rail-h: 0px; }
      :host(.panel-open) { grid-template-columns: 168px minmax(0, 1fr) var(--panel-w, 33%); }
    }
    app-rail { grid-area: rail; }
    .page { grid-area: page; display: grid; grid-template-columns: minmax(0, 1fr); gap: 0; max-width: 960px; margin: 0 auto; padding: 20px 28px 24px; min-width: 0; box-sizing: border-box; width: 100%; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    /* One column that never grows past the page: the neighbours' titles are nowrap, and a grid item's min-content
       would otherwise widen the layout viewport on a phone (472 px on a Pixel 7, trane-a71). */
    .album-head { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; padding: 8px 0 16px; }
    .near { display: flex; justify-content: space-between; gap: 16px; font-size: 14px; min-width: 0; }
    .near a { display: flex; gap: 6px; align-items: baseline; min-width: 0; max-width: 48%; color: var(--muted); text-decoration: none; }
    .near a:hover { color: var(--ink); }
    .near .next { margin-left: auto; text-align: right; }
    .near .nt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .near .dir { flex: none; color: var(--accent); }
    .back { justify-self: start; color: var(--accent); text-decoration: none; font: 500 13px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; padding: 8px 0 0; }
    .top { display: flex; gap: 18px; align-items: center; }
    .cover { width: 132px; height: 132px; border-radius: 4px; object-fit: cover; background: var(--rule); flex: none; box-shadow: var(--shadow); }
    .top-text { min-width: 0; }
    .by { font: 500 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--muted); }
    h1 { font: 600 clamp(34px, 9vw, 60px)/.95 "Oswald", sans-serif; text-transform: uppercase; margin: 4px 0 8px; }
    .rec { font-size: 15px; color: var(--muted); }
    .tools { margin-top: 6px; }
    .body { padding: 22px 0 36px; min-height: 50vh; }
    app-track-section { display: block; }
    @media (max-width: 679px) {
      :host, :host(.panel-open) { grid-template-columns: minmax(0, 1fr) 0; }
      .page { padding: 16px 16px 16px; }
      .cover { width: 96px; height: 96px; }
    }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }
  `,
  host: { '(click)': 'onClick($event)', '(document:keydown)': 'onKey($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class AlbumComponent {
  private readonly data = inject(DataService);
  private readonly trace = inject(TraceService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  readonly panel = inject(PanelService);
  readonly player = inject(PlayerService);
  readonly prefs = inject(PrefsService);

  /** The URL: the album, the open track (none: the intro), a landing time, the pane stack. */
  readonly album = input.required<string>();
  readonly track = input<string>();
  readonly t = input<string>();
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  readonly load = resource({
    params: () => this.album(),
    loader: async ({ params: id }) => {
      const [a, T] = await Promise.all([this.data.album(id), this.data.timeline()]);
      const s = a.stop ? T.records.find((r) => r.id === a.stop) : null;
      return { a, stop: s ? { id: s.id, title: s.title } : null, ...albumNeighbours(T.records, a.id) };
    },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));
  readonly heard = this.trace.heard;
  /** The open tab: a track id, or null for the intro. */
  readonly open = computed(() => { const v = this.v(); return v ? openTab(v.a.tracks, this.track()) : null; });
  readonly section = viewChild(TrackSectionComponent);
  private readonly anchor = viewChild<ElementRef<HTMLElement>>('anchor');

  private entered: string | null = null;
  private landed: string | null = null;
  private moved = false;
  private lastKey: string | null = null;

  constructor() {
    // A new album starts at the top of the page.
    effect(() => {
      const v = this.v();
      untracked(() => { if (v && this.entered !== v.a.id) { this.entered = v.a.id; window.scrollTo({ top: 0, behavior: 'instant' }); } });
    });
    // A link to `#/album/<id>/<track>?t=<s>` lands: the open section takes the position `t`, once per link.
    afterRenderEffect(() => {
      const sec = this.section(), t = parseFloat(this.t() ?? ''), id = this.open();
      untracked(() => {
        const mark = `${this.album()}/${id}?${this.t()}`;
        if (!sec || !Number.isFinite(t) || this.landed === mark) return;
        this.landed = mark;
        sec.land(t);
      });
    });
    // A tab change keeps the strip where it is: a page scrolled past the head comes back to the top of the new tab.
    afterRenderEffect(() => {
      this.open();
      untracked(() => {
        if (!this.moved) return;
        this.moved = false;
        const el = this.anchor()?.nativeElement, top = this.stickTop();
        if (el && el.getBoundingClientRect().top < top) window.scrollTo({ top: window.scrollY + el.getBoundingClientRect().top - top, behavior: 'instant' });
      });
    });
    // The next tab's waveform and evidence load ahead, so a swipe or the player moving on finds them ready.
    effect(() => {
      const v = this.v(), id = this.open();
      if (!v) return;
      const next = stepTab(v.a.tracks, id, 1);
      if (next) untracked(() => { void this.data.analysis(v.a.id, next).catch(() => null); void this.data.evidence(v.a.id, next).catch(() => null); });
    });
    // A link to a track the album does not have lands on the intro, and the URL says so (a replaced entry).
    effect(() => {
      const v = this.v(), id = this.track();
      if (v && id && openTab(v.a.tracks, id) === null) untracked(() => { const u = albumUrl(v.a.id, null, this.p()); void this.router.navigate(u.commands, { queryParams: u.queryParams, replaceUrl: true }); });
    });
    effect(() => { const v = this.v(); this.title.setTitle(v ? `${v.a.title} · Trane` : 'Trane'); });
    effect(() => { if (this.load.error()) void this.router.navigateByUrl('/', { replaceUrl: true }); });
    // The player moved on from a track of this album to the next one, by itself or by a track button: that track's
    // tab opens (from the ending track's tab only, when FOLLOW_ALWAYS is false).
    effect(() => {
      const k = this.player.loaded(), from = this.player.from(), v = this.v();
      untracked(() => {
        const was = this.lastKey;
        this.lastKey = k;
        if (!v || !k || !was || from !== was) return;
        const [album, track] = k.split('/'), [wasAlbum, wasTrack] = was.split('/');
        if (album !== v.a.id || wasAlbum !== v.a.id || track === wasTrack) return;
        if (FOLLOW_ALWAYS || this.open() === wasTrack) this.goTab(track);
      });
    });
  }

  /** The height above the page that the sticky bars cover: the player bar, the rail line on a narrow window. */
  private stickTop(): number {
    const css = (el: Element, v: string) => parseFloat(getComputedStyle(el).getPropertyValue(v)) || 0;
    return css(document.documentElement, '--bar-h') + css(this.anchor()?.nativeElement ?? document.documentElement, '--rail-h');
  }

  /** Open a tab: the intro (null) or a track. The URL names it, replacing the entry. */
  goTab(id: string | null): void {
    const v = this.v();
    if (!v || id === this.open()) return;
    this.moved = true;
    const u = albumUrl(v.a.id, id, this.p());
    void this.router.navigate(u.commands, { queryParams: u.queryParams, replaceUrl: true });
  }

  /* ---------------- swipes, taps and keys ---------------- */

  /** A horizontal swipe on the head steps one album; on the body, one tab (`swipeDir`). A swipe that starts on the
   * strip, the roll or the grid is theirs. */
  private swipe: { x: number; y: number } | null = null;
  swipeStart(e: TouchEvent): void {
    const t = e.touches[0];
    this.swipe = e.touches.length === 1 && t && !(e.target as HTMLElement).closest(NO_SWIPE) ? { x: t.clientX, y: t.clientY } : null;
  }
  swipeEnd(e: TouchEvent, what: 'album' | 'tab'): void {
    const s = this.swipe, t = e.changedTouches[0], v = this.v();
    this.swipe = null;
    if (!s || !t || !v) return;
    const d = swipeDir(t.clientX - s.x, t.clientY - s.y);
    if (!d) return;
    e.stopPropagation();
    if (what === 'album') {
      const r = d < 0 ? v.next : v.prev;
      if (r?.album) void this.router.navigate(['/album', r.album]);
      return;
    }
    const next = stepTab(v.a.tracks, this.open(), d < 0 ? 1 : -1);
    if (next !== undefined) this.goTab(next);
  }

  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-pane],[data-pop]');
    if (!el) return;
    const pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'];
    if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }

  /** Space plays or pauses the open tab's track. On the intro it plays or pauses the player, when the player holds a
   * track of this album. */
  onKey(e: KeyboardEvent): void {
    if (e.code !== 'Space' || e.target !== document.body) return;
    const sec = this.section(), v = this.v();
    if (sec) { e.preventDefault(); sec.toggle(); return; }
    const k = this.player.loaded();
    if (!v || !k || k.split('/')[0] !== v.a.id) return;
    e.preventDefault();
    if (this.player.paused()) void this.player.play();
    else this.player.pause();
  }
}
