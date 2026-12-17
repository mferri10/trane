// The record page of the new version at `#/v2/record/<id>` and `#/v2/record/<id>/<track>` (trane-a97; docs/ux-map.md,
// "The record page"). One page, no tabs (Marco: "We can do away with a tab based track separation"). Top to bottom:
// the head (cover, title, artist, year, the "Listened" toggle, Listen blind), the tags of the whole record as chips,
// the essay with its sources at the foot, the featured track open and marked, the other tracks as rows that unfold, and
// the connections to other records in three lists: Alike, Apart, More by the same leader.
// The data is the v2 bundle: `record/<id>.json`, `connections/<id>.json` and `records.json`. A record with no essay,
// no note or no connection shows what it has: the pipeline (trane-a96) writes the texts.
// The URL names one open track; opening a row writes it (the entry replaced), and a link to a track lands on its row.
// A chip opens the tag pane in the panel, as on the legacy pages.

import { Component, afterRenderEffect, computed, effect, inject, input, resource, signal, untracked } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { PlayerService } from '../core/player.service';
import { PrefsService } from '../core/prefs.service';
import { PanelComponent } from '../panel/panel';
import { PanelService, parsePane } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { ListenedComponent } from '../shared/chips';
import { CoverDirective } from '../shared/cover';
import { MdComponent } from '../shared/md';
import { ConnectionComponent } from './connection';
import { FootComponent } from './foot';
import { V2HeadComponent } from './head';
import { byDisc, essayOf, groups, headPeople, headTags, rolesOf } from './pure';
import { V2TrackComponent } from './track';
import { V2DataService } from './v2-data.service';
import type { V2RecordLine } from './types';

/** The people chips that show before "+ n more". */
const PEOPLE = 10;
const TERMS = 8;

@Component({
  selector: 'app-v2-record',
  imports: [ConnectionComponent, CoverDirective, FootComponent, ListenedComponent, MdComponent, PanelComponent, V2HeadComponent, V2TrackComponent],
  template: `
    <div class="page" [class.blind]="prefs.blind()">
      <app-v2-head/>
      @if (v(); as v) {
        <header class="rhead">
          <div class="top">
            <img class="cover" [appCover]="v.r.record.id" [size]="132" alt="">
            <div class="top-text">
              <div class="by">{{ v.r.record.artist }} · <span class="num">{{ v.r.record.year }}</span></div>
              <h1>{{ v.r.record.title }}</h1>
              @if (v.r.record.recorded) {<div class="rec">{{ v.r.record.recorded }}</div>}
              <div class="mark"><app-listened kind="record" [id]="v.r.record.id"/></div>
            </div>
          </div>
          <div class="chips" aria-label="Tags of the record">
            @for (g of tags().first; track g.id) {<button type="button" class="chip" [class.kind]="g.type !== 'term'" [attr.data-pane]="'tag:' + g.id">{{ g.name }}</button>}
            @for (p of people().first; track p.tag) {<button type="button" class="chip" [attr.data-pane]="'tag:' + p.tag" [title]="roles(p)">{{ p.name }}</button>}
            @if (more()) {
              @for (p of people().rest; track p.tag) {<button type="button" class="chip" [attr.data-pane]="'tag:' + p.tag" [title]="roles(p)">{{ p.name }}</button>}
              @for (g of tags().rest; track g.id) {<button type="button" class="chip" [attr.data-pane]="'tag:' + g.id">{{ g.name }}</button>}
            } @else if (people().rest.length + tags().rest.length; as n) {<button type="button" class="chip morebtn" (click)="more.set(true)">+ {{ n }} more</button>}
          </div>
          <div class="tools">
            <button type="button" class="pill" id="blind" [attr.aria-pressed]="prefs.blind()" (click)="prefs.setBlind(!prefs.blind())">Listen blind</button>
          </div>
          <div class="blind-note">Listening blind. The lanes, the note marks, the tags of the tracks and the notes are hidden. Tap “Listen blind” to bring them back.</div>
        </header>

        @if (essay(); as e) {
          <section class="essay" aria-label="The record">
            <div class="playline"><button type="button" class="link" (click)="playFeatured()">Play {{ v.featured ? '“' + v.featured.title + '”' : 'the record' }} while you read →</button></div>
            <app-md [text]="e.body"/><app-foot [of]="e"/>
          </section>
        }

        @if (v.featured; as f) {
          <app-v2-track [r]="v.r" [t]="f" [featured]="true" [open]="!closed().has(f.slug)" [conns]="v.c.tracks" [records]="v.records" (toggle)="toggle(f.slug, true)"/>
        }

        <div class="h2">{{ v.featured ? 'The other tracks' : 'Tracks' }} <span class="count num">{{ v.rest.length }}</span></div>
        @for (d of v.discs; track d.disc) {
          @if (v.discs.length > 1) {<div class="disc caps">Disc {{ d.disc }}</div>}
          @for (t of d.tracks; track t.id) {
            <app-v2-track [r]="v.r" [t]="t" [open]="opened().has(t.slug)" [conns]="v.c.tracks" [records]="v.records" (toggle)="toggle(t.slug, false)"/>
          }
        }

        <section class="conns" aria-label="Connections to other records">
          @if (v.g.alike.length + v.g.apart.length + v.g.same.length === 0) {
            <div class="h2">Connections</div>
            <p class="none muted">No connection to another record yet. A connection needs two reasons: a shared player, a critic who names both, a sound that is alike or far apart, a shared tune.</p>
          }
          @if (v.g.alike.length) {
            <div class="h2">Alike <span class="count num">{{ v.g.alike.length }}</span></div>
            @for (c of v.g.alike; track c.other) {<app-connection [c]="c" [me]="v.r.record.id" [meTitle]="v.r.record.title" [records]="v.records"/>}
          }
          @if (v.g.apart.length) {
            <div class="h2">Apart <span class="count num">{{ v.g.apart.length }}</span></div>
            @for (c of v.g.apart; track c.other) {<app-connection [c]="c" [me]="v.r.record.id" [meTitle]="v.r.record.title" [records]="v.records" [apart]="true"/>}
          }
          @if (v.g.same.length) {
            <div class="h2">More by {{ v.r.record.artist }} <span class="count num">{{ v.g.same.length }}</span></div>
            @for (c of v.g.same; track c.other) {<app-connection [c]="c" [me]="v.r.record.id" [meTitle]="v.r.record.title" [records]="v.records"/>}
          }
        </section>
      } @else if (load.error()) {
        <div class="loading">No such record</div>
      } @else {
        <div class="loading caps">Loading…</div>
      }
    </div>
    <app-panel/>
  `,
  styles: `
    /* Two columns: the record, the panel. No rail: it is a legacy navigator. */
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "page panel"; align-items: start; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    .page { grid-area: page; max-width: 960px; margin: 0 auto; padding: 20px 28px 72px; min-width: 0; box-sizing: border-box; width: 100%; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    .rhead { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; padding: 20px 0 8px; }
    .top { display: flex; gap: 18px; align-items: center; }
    .cover { width: 132px; height: 132px; border-radius: 4px; object-fit: cover; background: var(--rule); flex: none; box-shadow: var(--shadow); }
    .top-text { min-width: 0; }
    .by { font: 500 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; color: var(--muted); }
    h1 { font: 600 clamp(34px, 9vw, 60px)/.95 "Oswald", sans-serif; text-transform: uppercase; margin: 4px 0 8px; }
    .rec { font-size: 15px; color: var(--muted); }
    .mark { margin-top: 10px; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; }
    .chip.kind { border-color: var(--ink); }
    .chip.morebtn { color: var(--accent); border-style: dashed; }
    .essay { max-width: 68ch; margin: 18px 0 30px; font-size: 18px; }
    .playline { margin-bottom: 10px; }
    .link { border: 0; background: none; padding: 0; cursor: pointer; color: var(--accent); font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
    app-v2-track.featured { margin-top: 22px; }
    .h2 .count { color: var(--muted); font-weight: 400; margin-left: 6px; }
    .disc { font-size: 12px; color: var(--muted); margin: 18px 0 2px; }
    .conns { margin-top: 12px; }
    .none { max-width: 62ch; }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }
    @media (max-width: 679px) {
      :host, :host(.panel-open) { grid-template-columns: minmax(0, 1fr) 0; }
      .page { padding: 16px 16px 64px; }
      .cover { width: 96px; height: 96px; }
    }
  `,
  host: { '(click)': 'onClick($event)', '(document:keydown)': 'onKey($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class V2RecordComponent {
  private readonly v2 = inject(V2DataService);
  private readonly router = inject(Router);
  private readonly title = inject(Title);
  readonly panel = inject(PanelService);
  readonly player = inject(PlayerService);
  readonly prefs = inject(PrefsService);

  /** The URL: the record, one open track (none: only the featured one is open), the pane stack. */
  readonly record = input.required<string>();
  readonly track = input<string>();
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  readonly load = resource({
    params: () => this.record(),
    loader: async ({ params: id }) => {
      const [r, c, list] = await Promise.all([this.v2.record(id), this.v2.connections(id), this.v2.records()]);
      const featured = r.tracks.find((t) => t.id === r.record.featured) ?? null;
      const rest = r.tracks.filter((t) => t !== featured);
      return { r, c, featured, rest, discs: byDisc(rest), g: groups(c.records), records: new Map<string, V2RecordLine>(list.map((x) => [x.id, x])) };
    },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));

  readonly essay = computed(() => { const v = this.v(); return v ? essayOf(v.r) : null; });
  readonly roles = rolesOf;
  /** The chips of the head: what the record is (style, era, label, place) and who plays first; the terms and the rest
   * of a long band behind "+ n more". */
  readonly more = signal(false);
  readonly tags = computed(() => {
    const all = this.v() ? headTags(this.v()!.r.tags) : [];
    const kinds = all.filter((t) => t.type !== 'term'), terms = all.filter((t) => t.type === 'term');
    return { first: [...kinds, ...terms.slice(0, TERMS)], rest: terms.slice(TERMS) };
  });
  readonly people = computed(() => { const all = this.v() ? headPeople(this.v()!.r) : []; return { first: all.slice(0, PEOPLE), rest: all.slice(PEOPLE) }; });

  /** The rows the listener opened, and the featured track when the listener folded it. */
  readonly opened = signal<Set<string>>(new Set());
  readonly closed = signal<Set<string>>(new Set());
  private entered: string | null = null;
  private landed: string | null = null;

  constructor() {
    // A new record starts at the top of the page, with only its featured track open.
    effect(() => {
      const v = this.v();
      untracked(() => {
        if (!v || this.entered === v.r.record.id) return;
        this.entered = v.r.record.id;
        this.opened.set(new Set()); this.closed.set(new Set()); this.more.set(false);
        if (!this.track()) window.scrollTo({ top: 0, behavior: 'instant' });
      });
    });
    // The URL names a track: its row is open.
    effect(() => {
      const v = this.v(), slug = this.track();
      if (!v || !slug) return;
      untracked(() => {
        if (!v.r.tracks.some((t) => t.slug === slug)) { void this.router.navigate(['/v2/record', v.r.record.id], { queryParamsHandling: 'preserve', replaceUrl: true }); return; }
        if (v.featured?.slug === slug) { if (this.closed().has(slug)) this.closed.update((s) => { const n = new Set(s); n.delete(slug); return n; }); }
        else if (!this.opened().has(slug)) this.opened.update((s) => new Set(s).add(slug));
      });
    });
    // A link to a track lands on its row, once per link.
    afterRenderEffect(() => {
      const v = this.v(), slug = this.track();
      untracked(() => {
        const mark = `${this.record()}/${slug}`;
        if (!v || !slug || this.landed === mark) return;
        const el = document.getElementById(`t-${slug}`);
        if (!el) return;
        this.landed = mark;
        el.scrollIntoView({ block: 'start', behavior: 'instant' });
      });
    });
    effect(() => { const v = this.v(); this.title.setTitle(v ? `${v.r.record.title} · Trane` : 'Trane'); });
  }

  /** Open or fold a row. The URL names the row that opened last; folding it takes it out of the URL. */
  toggle(slug: string, featured: boolean): void {
    const v = this.v();
    if (!v) return;
    const isOpen = featured ? !this.closed().has(slug) : this.opened().has(slug);
    const flip = (s: Set<string>, on: boolean) => { const n = new Set(s); if (on) n.add(slug); else n.delete(slug); return n; };
    if (featured) this.closed.update((s) => flip(s, isOpen)); else this.opened.update((s) => flip(s, !isOpen));
    this.landed = `${this.record()}/${isOpen ? undefined : slug}`;
    const to = isOpen ? (this.track() === slug ? null : this.track() ?? null) : slug;
    if (to === (this.track() ?? null)) return;
    void this.router.navigate(to ? ['/v2/record', v.r.record.id, to] : ['/v2/record', v.r.record.id], { queryParamsHandling: 'preserve', replaceUrl: true });
  }

  /** The essay has a play affordance of its own: the featured track, or the first track. */
  playFeatured(): void {
    const v = this.v(), t = v?.featured ?? v?.r.tracks[0];
    if (v && t) void this.player.play({ album: v.r.record.id, track: t.slug, at: this.player.savedPos(v.r.record.id, t.slug), v2: true });
  }

  onClick(e: MouseEvent): void {
    const el = (e.target as HTMLElement).closest<HTMLElement>('[data-pane],[data-pop]');
    if (!el) return;
    const pane = el.dataset['pane'] ? parsePane(el.dataset['pane']) : null, pop = el.dataset['pop'];
    if (pane) this.panel.open(pane);
    else if (pop != null) this.panel.popTo(+pop);
  }

  /** Space plays or pauses the player while it holds a track of this record. */
  onKey(e: KeyboardEvent): void {
    if (e.code !== 'Space' || e.target !== document.body) return;
    const v = this.v();
    if (!v || this.player.album() !== v.r.record.id) return;
    e.preventDefault();
    this.player.toggle();
  }
}
