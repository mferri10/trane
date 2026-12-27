// The record page of the new version at `#/v2/record/<id>` and `#/v2/record/<id>/<track>` (trane-a97, trane-a110;
// docs/ux-map.md, "The record page"). One page, no tabs. Marco: "Stems should be visible by default on all tracks on the
// album page. That's the most visually striking thing we have, it should not be buried."
// Top to bottom: the head on the cyan plate (the large cover, the title as a poster line, the players as cards, the tags
// of the whole record, "Listened" and "Listen blind"); the tracks in the order of the record, each with its strip and
// its notes in sight, beside the essay; the connections to other records. Since trane-a113 these are the curated
// lists: five alike and two apart at most, each one a card with its text and its ground (`story.ts`), every card open
// (pre-brief q1 A). "More by the leader" stays a list of its own, and the engine's other connections stand in one
// closed list at the foot, "Also computed". A record with no curated list shows the engine's lists, cut at five and
// two, as rows with no text.
// On a narrow page the first paragraph of the essay stands above the tracks, with "Read on".
// The data is the v2 bundle: `record/<id>.json`, `strips/<id>.json`, `connections/<id>.json` and `records.json`. The
// strips load beside the page: a track keeps its place while they come.
// The URL names one track: a link to a track scrolls to it. "Detail" of a track writes it (the entry replaced).
// A card or a chip opens the tag pane in the panel. The page answers to its own width, so an open panel narrows it well.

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
import { DuoDirective } from './duo';
import { FootComponent } from './foot';
import { V2HeadComponent } from './head';
import { HeardDirective } from './heard';
import { PortraitDirective } from './portrait';
import { STEMS, byDisc, essayOf, essayParts, headPeople, headTags, initials, posterSize, recordLists, rolesOf } from './pure';
import { StoryComponent } from './story';
import { V2TrackComponent } from './track';
import { V2DataService } from './v2-data.service';
import type { V2Person, V2RecordLine } from './types';

/** The players and the terms that show before "+ n more". */
const PEOPLE = 8;
const TERMS = 5;

@Component({
  selector: 'app-v2-record',
  imports: [ConnectionComponent, CoverDirective, DuoDirective, FootComponent, HeardDirective, ListenedComponent, MdComponent, PanelComponent, PortraitDirective, StoryComponent, V2HeadComponent, V2TrackComponent],
  template: `
    <div class="page">
      <app-v2-head/>
      @if (v(); as v) {
        <header class="hero"><div class="in">
          <span class="cover" [appDuo]="true" [appHeard]="v.r.record.id"><img [appCover]="v.r.record.id" size="(max-width: 719px) 100vw, 380px" alt=""></span>
          <div class="words">
            <div class="meta">{{ meta() }}</div>
            <h1 [class]="size()">{{ v.r.record.title }}</h1>
            <div class="who">{{ v.r.record.artist }}</div>
            @if (v.r.record.recorded && v.r.record.recorded !== '' + v.r.record.year) {<div class="rec">{{ v.r.record.recorded }}</div>}
            @if (people().all.length) {
              <div class="band" aria-label="The players">
                @for (p of more() ? people().all : people().first; track p.tag) {
                  <button type="button" class="card live" [attr.data-pane]="'tag:' + p.tag">
                    @if (p.portrait; as f) {<span class="face" [appDuo]="false"><img [appPortrait]="f" [size]="58" alt="" loading="lazy"></span>}
                    @else {<span class="face" aria-hidden="true">{{ initials(p.name) }}</span>}
                    <span class="cw"><b>{{ p.name }}</b><span>{{ plays(p) }}</span></span>
                  </button>
                }
                @if (!more() && people().rest) {<button type="button" class="sq morebtn" (click)="more.set(true)">+ {{ people().rest }} more</button>}
              </div>
            }
            @if (tags().first.length) {
              <div class="chips" aria-label="Tags of the record">
                @for (g of moreTags() ? tags().all : tags().first; track g.id) {<button type="button" class="chip" [attr.data-pane]="'tag:' + g.id">{{ g.name }}</button>}
                @if (!moreTags() && tags().rest) {<button type="button" class="chip morebtn" (click)="moreTags.set(true)">+ {{ tags().rest }} more</button>}
              </div>
            }
            <div class="tools">
              <app-listened kind="record" [id]="v.r.record.id"/>
              <button type="button" class="pill" id="blind" [attr.aria-pressed]="prefs.blind()" (click)="prefs.setBlind(!prefs.blind())">Listen blind</button>
            </div>
          </div>
        </div></header>

        <div class="wide">
          <div class="cols" [class.one]="!essay()">
            @if (essay(); as e) {
              <section class="essay" [class.open]="readOn()" aria-label="The record">
                <div class="sec"><h2>The record</h2></div>
                <app-md class="first" [text]="e.first"/>
                @if (e.rest) {<app-md class="rest" [text]="e.rest"/>}
                <app-foot class="rest" [of]="e.of"/>
                @if (e.rest) {<button type="button" class="sq readon" (click)="readOn.set(true)">Read on ↓</button>}
              </section>
            }
            <section class="tracks" aria-label="The tracks">
              <div class="sec"><h2>The tracks</h2>
                @if (!prefs.blind()) {<span class="legend">@for (l of STEMS; track l[0]) {<span><i [style.background]="'var(' + l[1] + ')'"></i>{{ l[2] }}</span>}</span>}
              </div>
              @if (prefs.blind()) {<p class="blindnote">Listening blind: one grey shape per track. The stems, the notes and the tags of the tracks are hidden. “Listen blind” brings them back.</p>}
              @for (d of v.discs; track d.disc) {
                @if (v.discs.length > 1) {<div class="disc caps">Disc {{ d.disc }}</div>}
                @for (t of d.tracks; track t.id) {
                  <app-v2-track [r]="v.r" [t]="t" [featured]="t.id === v.r.record.featured" [here]="t.slug === track()" [strip]="stripOf(t.slug)"
                    [conns]="v.c.tracks" [records]="v.records" (detail)="name(t.slug, $event)"/>
                }
              }
            </section>
          </div>

          <section class="conns" aria-label="Connections to other records">
            <div class="sec"><h2>Connections</h2>@if (v.g.curated) {<span class="sub">five alike and two apart at most · each one a short text over its ground</span>}</div>
            @if (v.g.alike.length + v.g.apart.length + v.g.same.length + v.g.also.length === 0) {<p class="muted">No connection to another record yet.</p>}
            @if (v.g.curated) {
              @if (v.g.alike.length) {
                <h3><span class="plate">Alike</span> <span class="count num">{{ v.g.alike.length }}</span></h3>
                @for (c of v.g.alike; track c.other) {<app-story [c]="c" [me]="v.r.record.id" [records]="v.records"/>}
              }
              @if (v.g.apart.length) {
                <h3><span class="plate ink">Apart</span> <span class="count num">{{ v.g.apart.length }}</span></h3>
                @for (c of v.g.apart; track c.other) {<app-story [c]="c" [me]="v.r.record.id" [records]="v.records"/>}
              }
            } @else {
              <div class="lists">
                @if (v.g.alike.length) {
                  <div><h3><span class="plate alike">Alike</span> <span class="count num">{{ v.g.alike.length }}</span></h3>
                  @for (c of v.g.alike; track c.other) {<app-connection [c]="c" [me]="v.r.record.id" [meTitle]="v.r.record.title" [records]="v.records"/>}</div>
                }
                @if (v.g.apart.length) {
                  <div><h3><span class="plate apart">Apart</span> <span class="count num">{{ v.g.apart.length }}</span></h3>
                  @for (c of v.g.apart; track c.other) {<app-connection [c]="c" [me]="v.r.record.id" [meTitle]="v.r.record.title" [records]="v.records" [apart]="true"/>}</div>
                }
              </div>
            }
            @if (v.g.same.length) {
              <div class="rest"><h3><span class="plate plain">More by {{ v.r.record.artist }}</span> <span class="count num">{{ v.g.same.length }}</span></h3>
              @for (c of v.g.same; track c.other) {<app-connection [c]="c" [me]="v.r.record.id" [meTitle]="v.r.record.title" [records]="v.records"/>}</div>
            }
            @if (v.g.also.length) {
              <div class="rest also">
                <button type="button" class="alsobtn" [attr.aria-expanded]="also()" (click)="also.set(!also())">Also computed {{ also() ? '▾' : '▸' }} <span class="count num">{{ v.g.also.length }}</span>
                  <span class="what">the other connections of the engine, with their measures</span></button>
                @if (also()) {@for (c of v.g.also; track c.other) {<app-connection [c]="c" [me]="v.r.record.id" [meTitle]="v.r.record.title" [records]="v.records" [apart]="!c.shows.aligned"/>}}
              </div>
            }
          </section>
        </div>
      } @else if (load.error()) {
        <div class="loading">No such record</div>
      } @else {
        <div class="loading caps">Loading…</div>
      }
    </div>
    <app-panel/>
  `,
  styles: `
    /* Two columns: the record, the panel. The page is a container: its parts answer to its width, not to the window's. */
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "page panel"; align-items: start; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    .page { grid-area: page; min-width: 0; padding-bottom: 72px; container: record / inline-size; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    app-v2-head { padding: 16px 28px 12px; }

    .hero { background: var(--cyan); color: var(--on-cyan); border-bottom: 2px solid var(--ink); }
    .in { display: grid; grid-template-columns: 380px minmax(0, 1fr); gap: 40px; max-width: 1500px; margin: 0 auto; padding: 34px 28px 40px; align-items: end; }
    .cover { --cut-w: 2px; width: 100%; aspect-ratio: 1; box-shadow: 0 0 0 2px var(--ink), 14px 14px 0 0 var(--ink); }
    .meta { font: 500 14px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; }
    h1 { font: 600 60px/.98 "Oswald", sans-serif; letter-spacing: -.01em; text-transform: uppercase; margin: 4px 0 0; overflow-wrap: anywhere; }
    h1.xl { font-size: clamp(64px, 10.4cqi, 150px); } h1.l { font-size: clamp(52px, 7cqi, 104px); }
    h1.m { font-size: clamp(44px, 5cqi, 76px); } h1.s { font-size: clamp(36px, 3.9cqi, 58px); }
    .who { font-size: 34px; line-height: 1.15; font-style: italic; margin: 12px 0 0; }
    .rec { font-size: 15px; margin-top: 4px; }
    .band { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 24px; align-items: center; }
    .card { display: grid; grid-template-columns: 58px auto; gap: 10px; align-items: center; min-height: 68px; padding: 0 14px 0 0; border: 1.5px solid var(--ink); border-radius: 0; background: var(--paper); color: var(--ink); text-align: left; cursor: pointer; }
    .face { align-self: stretch; display: grid; place-items: center; background: var(--cyan); font: 400 30px "Oswald", sans-serif; color: color-mix(in srgb, var(--ink) 62%, var(--cyan)); }
    .face.duo { display: block; } .face img { position: absolute; inset: 0; }
    .cw { display: grid; gap: 2px; padding: 6px 0; } .cw b { font: 600 14px/1.1 "Oswald", sans-serif; letter-spacing: .05em; text-transform: uppercase; }
    .cw span { font-size: 13px; line-height: 1.2; color: var(--muted); }
    @media (hover: hover) { .card:hover { background: var(--face); } .card:hover .cw b { color: var(--cyan-deep); } }
    .chips { gap: 6px; margin-top: 18px; }
    .chip { border: 1px solid var(--ink); border-radius: 0; background: var(--card); padding: 3px 10px; min-height: 30px; }
    .chip.morebtn { background: none; border-style: dashed; }
    .tools { gap: 10px; margin-top: 18px; align-items: center; }

    .wide { max-width: 1500px; margin: 0 auto; padding: 0 28px; }
    .cols { display: grid; grid-template-columns: minmax(0, 1fr) 430px; gap: 56px; margin-top: 34px; align-items: start; }
    .cols.one { grid-template-columns: minmax(0, 1fr); }
    .essay { grid-column: 2; grid-row: 1; } .tracks { grid-column: 1; grid-row: 1; min-width: 0; }
    .sec { display: flex; align-items: baseline; gap: 6px 18px; flex-wrap: wrap; border-bottom: 2px solid var(--ink); padding-bottom: 8px; margin-bottom: 4px; }
    h2 { font: 600 30px/1 "Oswald", sans-serif; letter-spacing: .01em; text-transform: uppercase; margin: 0; }
    .legend { margin-left: auto; display: flex; gap: 14px; font: 400 11px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
    .legend i { display: inline-block; width: 10px; height: 10px; margin-right: 5px; vertical-align: -1px; }
    .essay { font-size: 18px; line-height: 1.5; } .essay .first { margin-top: 16px; } .essay app-md.rest { margin-top: .9em; }
    .readon { display: none; margin-top: 14px; }
    .blindnote { margin: 12px 0 0; font-size: 15px; color: var(--muted); }
    .disc { font-size: 13px; color: var(--muted); margin: 22px 0 0; }
    .conns { margin-top: 54px; }
    .lists { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 560px), 1fr)); gap: 10px 56px; align-items: start; }
    .lists > div { min-width: 0; } .conns h3 { margin: 22px 0 4px; font-size: 14px; } .count { color: var(--muted); font-weight: 400; margin-left: 6px; }
    .sec .sub { color: var(--muted); font-size: 16px; }
    .rest { margin-top: 26px; max-width: 900px; } .rest h3 { margin-top: 0; }
    .alsobtn { border: 0; background: none; padding: 8px 0; min-height: 40px; cursor: pointer; text-align: left; color: var(--accent); font: 500 14px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
    .alsobtn .what { color: var(--muted); margin-left: 10px; font-size: 12px; }
    .loading { padding: 80px 16px; text-align: center; color: var(--muted); }

    @container record (max-width: 1099px) {
      .in { grid-template-columns: 240px minmax(0, 1fr); gap: 34px; }
      .cols { grid-template-columns: minmax(0, 1fr); gap: 34px; }
      .essay, .tracks { grid-column: 1; grid-row: auto; }
      .essay:not(.open) .rest { display: none; } .essay:not(.open) .readon { display: inline-block; }
    }
    @container record (max-width: 719px) {
      app-v2-head { padding: 12px 16px 10px; }
      .in { grid-template-columns: minmax(0, 1fr); gap: 16px; padding: 18px 16px 20px; }
      .cover { box-shadow: 0 0 0 2px var(--ink); }
      h1.xl { font-size: 17cqi; } h1.l { font-size: 12.8cqi; } h1.m { font-size: 10.6cqi; } h1.s { font-size: 8.6cqi; }
      .who { font-size: 24px; margin-top: 6px; }
      .band { flex-wrap: nowrap; overflow-x: auto; gap: 10px; margin: 16px -16px 0; padding: 0 16px 2px; scrollbar-width: none; }
      .card, .band .morebtn { flex: none; }
      .wide { padding: 0 16px; } .cols { margin-top: 26px; }
      .legend { margin-left: 0; }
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

  readonly STEMS = STEMS;
  readonly initials = initials;

  /** The URL: the record, the track it lands on, the pane stack. */
  readonly record = input.required<string>();
  readonly track = input<string>();
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  readonly load = resource({
    params: () => this.record(),
    loader: async ({ params: id }) => {
      const [r, c, list] = await Promise.all([this.v2.record(id), this.v2.connections(id), this.v2.records()]);
      return { r, c, discs: byDisc(r.tracks), g: recordLists(c.records), records: new Map<string, V2RecordLine>(list.map((x) => [x.id, x])) };
    },
  });
  readonly v = computed(() => (this.load.hasValue() ? this.load.value() : null));

  /** The stems of every track. They load beside the page; a bundle from before trane-a110 has no such file. */
  private readonly strips = resource({ params: () => this.record(), loader: ({ params: id }) => this.v2.strips(id).catch(() => null) });
  /** The lanes of one track; null: it has no stems; undefined: the file still loads. */
  stripOf(slug: string) { return this.strips.hasValue() ? this.strips.value()?.tracks[slug] ?? null : undefined; }

  readonly essay = computed(() => { const v = this.v(), of = v ? essayOf(v.r) : null; return of ? { of, ...essayParts(of.body) } : null; });
  /** On a narrow page: the whole essay shows. */
  readonly readOn = signal(false);
  /** "Also computed" is open. */
  readonly also = signal(false);
  readonly size = computed(() => posterSize(this.v()?.r.record.title ?? ''));
  readonly meta = computed(() => {
    const r = this.v()?.r, n = r?.tracks.length ?? 0;
    return r ? [r.record.year, r.record.label, `${n} ${n === 1 ? 'track' : 'tracks'}`].filter(Boolean).join(' · ') : '';
  });

  /** The players as cards, the leader first; the rest of a long band stands behind "+ n more". */
  readonly more = signal(false);
  readonly people = computed(() => { const all = this.v() ? headPeople(this.v()!.r) : []; return { all, first: all.slice(0, PEOPLE), rest: Math.max(0, all.length - PEOPLE) }; });
  /** What a player plays; "leader" stands only for a leader with no instrument in the credits. */
  plays(p: V2Person): string { return rolesOf({ ...p, roles: p.roles.length > 1 ? p.roles.filter((x) => x !== 'leader') : p.roles }).replace(/ \(drum set\)/g, ''); }

  /** The tags of the whole record: what it is (style, era, label, place), then the first terms. */
  readonly moreTags = signal(false);
  readonly tags = computed(() => {
    const all = this.v() ? headTags(this.v()!.r.tags) : [], kinds = all.filter((t) => t.type !== 'term').length;
    return { all, first: all.slice(0, kinds + TERMS), rest: Math.max(0, all.length - kinds - TERMS) };
  });

  private entered: string | null = null;
  private landed: string | null = null;

  constructor() {
    // A new record starts at the top of the page.
    effect(() => {
      const v = this.v();
      untracked(() => {
        if (!v || this.entered === v.r.record.id) return;
        this.entered = v.r.record.id;
        this.more.set(false); this.moreTags.set(false); this.readOn.set(false); this.also.set(false);
        if (!this.track()) window.scrollTo({ top: 0, behavior: 'instant' });
      });
    });
    // A track the record does not have drops from the URL.
    effect(() => {
      const v = this.v(), slug = this.track();
      if (v && slug && !v.r.tracks.some((t) => t.slug === slug)) untracked(() => this.go(null));
    });
    // A link to a track lands on it, once per link.
    afterRenderEffect(() => {
      const v = this.v(), slug = this.track();
      untracked(() => {
        const mark = `${this.record()}/${slug}`;
        if (!v || !slug || this.landed === mark) return;
        const el = document.getElementById(`t-${slug}`);
        if (!el) return;
        this.landed = mark;
        const land = () => el.scrollIntoView({ block: 'start', behavior: 'instant' });
        land();
        // The numbers over the strips take their rows when the strips know their width, one frame later.
        requestAnimationFrame(() => requestAnimationFrame(land));
      });
    });
    effect(() => { const v = this.v(); this.title.setTitle(v ? `${v.r.record.title} · Trane` : 'Trane'); });
  }

  private go(slug: string | null): void {
    void this.router.navigate(slug ? ['/v2/record', this.record(), slug] : ['/v2/record', this.record()], { queryParamsHandling: 'preserve', replaceUrl: true });
  }

  /** "Detail" of a track opened: the URL names the track, and the page stays where it is. Folded: the URL lets it go. */
  name(slug: string, open: boolean): void {
    if (open === (this.track() === slug)) return;
    if (open) this.landed = `${this.record()}/${slug}`;
    this.go(open ? slug : null);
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
