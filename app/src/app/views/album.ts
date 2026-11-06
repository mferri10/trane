// The album page at `#/album/<id>` and `#/album/<id>/<track>?t=<s>` (docs/ux-map.md, "The album page"; trane-a64).
// A record card's "Album page →" leads here. The head: the back link to the record's stop, the cover, the artist and
// year, the title, `recorded`, the blurb, the intro whole, the personnel, and the page-wide switches (Listen blind,
// the click, Edit). Then every track whole, one section each, in order (`TrackSectionComponent`: op3 "there are no
// more individual track pages"). The VERBATIM band rides the bottom (`VerbatimBandComponent`).
// The rail and the tab bar show, Albums lit (trane-a71); the panel docks beside the page as on the stops page. The
// head carries "← previous album" and "next album →" in the Albums tab's order; on a phone a horizontal swipe on the
// head does the same.
// The URL follows the scroll: the section a third down the viewport names its track (a replaced entry); the head is
// `#/album/<id>`. A link to `#/album/<id>/<track>?t=<s>` scrolls to the section and sets its position (q2 A). When
// the player moves on by itself to the next track, the page follows only if the ending section was on screen (q3 A).

import { Component, DestroyRef, ElementRef, afterNextRender, afterRenderEffect, computed, effect, inject, input, resource, untracked, viewChildren } from '@angular/core';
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
import { albumNeighbours, currentBlock, type BlockRect } from '../page/pure';
import { HeardComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { MdComponent } from '../shared/md';
import { albumUrl } from './album-pure';
import { TrackSectionComponent } from './track-section';
import { VerbatimBandComponent } from './verbatim-band';

@Component({
  selector: 'app-album',
  imports: [CoverDirective, HeardComponent, MdComponent, PanelComponent, RailComponent, TabsComponent, TrackSectionComponent, VerbatimBandComponent],
  template: `
    <app-rail tab="albums" [current]="v()?.a?.record || v()?.a?.id || null" [here]="false"/>
    <div class="page" [class.blind]="prefs.blind()">
      @if (v(); as v) {
        <header class="album-head" (touchstart)="swipeStart($event)" (touchend)="swipeEnd($event)">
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
          @if (v.a.blurb) {<p class="blurb">{{ v.a.blurb }}</p>}
          @if (v.a.intro) {<app-md class="intro" [text]="v.a.intro"/>}
          @if (v.a.personnel?.length) {<ul class="personnel">@for (p of v.a.personnel; track $index) {<li>{{ p }}</li>}</ul>}
          <div class="tools">
            <button type="button" class="pill" id="blind" [attr.aria-pressed]="prefs.blind()" (click)="prefs.setBlind(!prefs.blind())">Listen blind</button>
            <button type="button" class="pill" id="click" [attr.aria-pressed]="player.clickOn()" (click)="player.setClick(!player.clickOn())">Click on beats</button>
            <button type="button" class="pill" id="edit" [attr.aria-pressed]="prefs.edit()" (click)="prefs.setEdit(!prefs.edit())">Edit</button>
          </div>
          <div class="blind-note">Listening blind. The grid, the lanes and the notes are hidden. Tap “Listen blind” to bring them back.</div>
        </header>
        @for (t of v.a.tracks; track t.id) {
          <app-track-section [a]="v.a" [t]="t" [heard]="heard()" (go)="goTrack($event)"/>
        }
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
    .album-head { display: grid; gap: 12px; padding: 8px 0 28px; }
    .near { display: flex; justify-content: space-between; gap: 16px; font-size: 14px; }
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
    .blurb { font-style: italic; font-size: 19px; margin: 4px 0 0; max-width: 62ch; }
    .intro { max-width: 66ch; }
    .personnel { margin: 0; }
    .tools { margin-top: 6px; }
    app-track-section { display: block; padding: 22px 0 36px; border-top: 1px solid var(--rule); scroll-margin-top: calc(var(--bar-h, 0px) + var(--rail-h, 0px)); }
    @media (max-width: 679px) {
      :host, :host(.panel-open) { grid-template-columns: minmax(0, 1fr) 0; }
      .page { padding: 16px 16px 16px; }
      .cover { width: 96px; height: 96px; }
      .blurb { font-size: 17px; }
    }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }
  `,
  host: { '(click)': 'onClick($event)', '(document:keydown)': 'onKey($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()', '(window:scroll)': 'onScroll()', '(window:resize)': 'onScroll()' },
})
export class AlbumComponent {
  private readonly data = inject(DataService);
  private readonly trace = inject(TraceService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly panel = inject(PanelService);
  readonly player = inject(PlayerService);
  readonly prefs = inject(PrefsService);

  /** The URL: the album, the track in view, a landing time, the pane stack. */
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
  readonly sections = viewChildren(TrackSectionComponent);

  /** The track in view (null: the head). */
  private current: string | null = null;
  /** The tracks this page wrote to the URL itself, still in flight: the URL effect does not scroll to them. */
  private readonly written = new Set<string | null>();
  private entered: string | null = null;
  private raf = 0;
  private lastKey: string | null = null;

  constructor() {
    // The URL names a track: scroll to its section once it is rendered, and set its position from `t`.
    afterRenderEffect(() => {
      const v = this.v(), id = this.track() || null, t = parseFloat(this.t() ?? '');
      untracked(() => {
        if (!v) return;
        if (this.written.has(id)) { this.written.clear(); return; }
        const first = this.entered !== v.a.id;
        this.entered = v.a.id;
        if (id) {
          this.current = id;
          this.scrollTo(id, !first);
          this.hold(id);
          if (Number.isFinite(t)) this.section(id)?.land(t);
        } else if (first) window.scrollTo({ top: 0, behavior: 'instant' });
        else this.follow();
      });
    });
    effect(() => { const v = this.v(); this.title.setTitle(v ? `${v.a.title} · Trane` : 'Trane'); });
    effect(() => { if (this.load.error()) void this.router.navigateByUrl('/', { replaceUrl: true }); });
    // The player moved on from a track of this album to the next one, by itself or by a track button: the page
    // follows when the section that ended was on screen; otherwise the new section only lights (q3 A).
    effect(() => {
      const k = this.player.loaded(), from = this.player.from(), v = this.v();
      untracked(() => {
        const was = this.lastKey;
        this.lastKey = k;
        if (!v || !k || !was || from !== was) return;
        const [album, track] = k.split('/'), [wasAlbum, wasTrack] = was.split('/');
        if (album !== v.a.id || wasAlbum !== v.a.id || track === wasTrack) return;
        if (this.onScreen(wasTrack)) this.goTrack(track);
      });
    });
    // The sections above a landing load their waveforms after the scroll and grow: the held section is put back.
    afterNextRender(() => this.ro.observe(this.host.nativeElement));
    // A followed track's smooth scroll may aim at a place that moved on the way: put the section right once it ends.
    const settle = () => { const h = this.held; if (h?.smooth) { this.held = null; this.scrollTo(h.id, false); } };
    window.addEventListener('scrollend', settle);
    inject(DestroyRef).onDestroy(() => window.removeEventListener('scrollend', settle));
    const release = () => { this.held = null; };
    for (const ev of ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const) window.addEventListener(ev, release, { passive: true });
    inject(DestroyRef).onDestroy(() => {
      if (this.raf) cancelAnimationFrame(this.raf);
      this.ro.disconnect();
      for (const ev of ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const) window.removeEventListener(ev, release);
    });
  }

  /** A landed section stays at the top while the page above it grows, until the reader scrolls or 8 s pass. A
   * followed track (q3) is held for the length of its smooth scroll: the section that ended changes height on the way. */
  private held: { id: string; until: number; smooth: boolean } | null = null;
  private hold(id: string, ms = 8000, smooth = false): void { this.held = { id, until: Date.now() + ms, smooth }; }
  private readonly ro = new ResizeObserver(() => {
    const h = this.held;
    if (!h) return;
    if (Date.now() > h.until) { this.held = null; return; }
    this.scrollTo(h.id, h.smooth);
  });

  private section(id: string): TrackSectionComponent | undefined { return this.sections().find((s) => s.t().id === id); }
  private el(id: string): HTMLElement | null { return document.querySelector<HTMLElement>(`app-track-section[data-track="${CSS.escape(id)}"]`); }
  private barH(): number { return parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--bar-h')) || 0; }

  private onScreen(id: string): boolean {
    const r = this.el(id)?.getBoundingClientRect();
    return !!r && r.bottom > this.barH() && r.top < window.innerHeight;
  }

  /* ---------------- scroll and URL ---------------- */

  onScroll(): void {
    if (this.raf || !this.v()) return;
    this.raf = requestAnimationFrame(() => { this.raf = 0; this.follow(); });
  }

  /** The section a third down the viewport is in view; the URL follows, replacing the entry. */
  private follow(): void {
    const v = this.v();
    if (!v || this.held) return;
    const bar = this.barH();
    const rects: BlockRect[] = [...document.querySelectorAll<HTMLElement>('app-track-section[data-track]')].map((el) => { const r = el.getBoundingClientRect(); return { id: el.dataset['track']!, top: r.top, bottom: r.bottom }; });
    const id = currentBlock(rects, bar + (window.innerHeight - bar) / 3);
    if (id === this.current) return;
    this.current = id;
    if (id !== (this.track() || null)) this.navigate(id, true);
  }

  private navigate(id: string | null, replace: boolean): void {
    const v = this.v();
    if (!v) return;
    this.written.add(id);
    const u = albumUrl(v.a.id, id, this.p());
    void this.router.navigate(u.commands, { queryParams: u.queryParams, replaceUrl: replace });
  }

  private scrollTo(id: string, smooth: boolean): void {
    this.el(id)?.scrollIntoView({ behavior: smooth ? 'smooth' : 'instant', block: 'start' });
  }

  /** A neighbour's track button, or the player moving on: scroll to the section and push its URL. */
  goTrack(id: string): void {
    this.current = id;
    this.navigate(id, false);
    this.scrollTo(id, true);
    this.hold(id, 1500, true);
  }

  /* ---------------- taps and keys ---------------- */

  /** A horizontal swipe on the head goes to the previous or the next album: at least 60 px across, and twice as far
   * across as down, so a vertical scroll never turns the page. */
  private swipe: { x: number; y: number } | null = null;
  swipeStart(e: TouchEvent): void {
    const t = e.touches[0];
    this.swipe = e.touches.length === 1 && t ? { x: t.clientX, y: t.clientY } : null;
  }
  swipeEnd(e: TouchEvent): void {
    const s = this.swipe, t = e.changedTouches[0], v = this.v();
    this.swipe = null;
    if (!s || !t || !v) return;
    const dx = t.clientX - s.x, dy = t.clientY - s.y;
    if (Math.abs(dx) < 60 || Math.abs(dx) < 2 * Math.abs(dy)) return;
    const r = dx < 0 ? v.next : v.prev;
    if (r?.album) void this.router.navigate(['/album', r.album]);
  }

  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-pane],[data-pop]');
    if (!el) return;
    const pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'];
    if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }

  /** Space plays or pauses: the section that plays, else the one in view, else the first. */
  onKey(e: KeyboardEvent): void {
    if (e.code !== 'Space' || e.target !== document.body) return;
    const s = this.sections(), sec = s.find((x) => x.following()) || s.find((x) => x.t().id === this.current) || s[0];
    if (!sec) return;
    e.preventDefault();
    sec.toggle();
  }
}
