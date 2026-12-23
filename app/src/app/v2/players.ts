// The players at `#/v2/players` (trane-a112; docs/ux-map.md, "The players"). Marco: "also have a player section for the
// players for which we have bios and profiles". One of two ways in beside the board: by the people.
// A wall of portraits under the overlay; the photograph shows under the pointer. A tile gives the name, the instrument,
// the records and their years. A click opens the tag pane, which is the profile: there is no page of one player.
// `people.json` says who stands here (`trane/v2/portraits.py`, `wall`): who leads a record or plays on two.
// The pictures load as they come near the window: the wall is made for a few hundred people.

import { Component, computed, effect, inject, input, resource, signal } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { PanelComponent } from '../panel/panel';
import { PanelService } from '../panel/panel.service';
import { syncPanes } from '../panel/sync';
import { CoverDirective } from '../shared/cover';
import { DuoDirective } from './duo';
import { V2HeadComponent } from './head';
import { PortraitDirective } from './portrait';
import { FAMILIES, WALL_ORDERS, initials, wallOf, yearsOf } from './pure';
import { V2DataService } from './v2-data.service';
import type { Family, V2Player, WallOrder } from './types';

/** The covers under a tile before "+ n". */
const COVERS = 5;

@Component({
  selector: 'app-v2-players',
  imports: [CoverDirective, DuoDirective, PanelComponent, PortraitDirective, V2HeadComponent],
  template: `
    <div class="page">
      <app-v2-head here="players"/>
      <div class="wide">
        <header class="headline"><h1>Players</h1><p>Everyone who leads a record here or plays on two. “Profile” marks a player with a written text.</p></header>
        @if (people(); as all) {
          <div class="tools">
            <div class="set" role="group" aria-label="The instruments">
              <button type="button" class="pill" [attr.aria-pressed]="!family()" (click)="family.set(null)">All<i class="num">{{ all.length }}</i></button>
              @for (f of families(); track f.id) {<button type="button" class="pill" [attr.aria-pressed]="family() === f.id" (click)="family.set(f.id)"><b [style.background]="'var(' + f.color + ')'"></b>{{ f.name }}<i class="num">{{ f.n }}</i></button>}
            </div>
            <div class="set" role="group" aria-label="The order">
              @for (o of ORDERS; track o[0]) {<button type="button" class="pill" [attr.aria-pressed]="order() === o[0]" (click)="order.set(o[0])">{{ o[1] }}</button>}
            </div>
          </div>
          <div class="wall">
            @for (p of shown(); track p.tag) {
              <button type="button" class="pl live" [class.at]="open() === p.tag" [attr.data-pane]="'tag:' + p.tag">
                <span class="pic" [appDuo]="open() === p.tag">
                  @if (p.portrait; as f) {<img [appPortrait]="f" size="(max-width: 679px) 46vw, 250px" alt="" loading="lazy" decoding="async">} @else {<span class="none" aria-hidden="true">{{ initials(p.name) }}</span>}
                </span>
                <b class="name">{{ p.name }}</b>
                @if (p.profile) {<span class="plate pro">Profile</span>}
                <span class="info">
                  <span class="ins">{{ plays(p) }}</span>
                  <span class="yrs num">{{ p.records.length }} {{ p.records.length === 1 ? 'record' : 'records' }} · {{ years(p) }}</span>
                  <span class="recs" aria-hidden="true">@for (r of p.records.slice(0, COVERS); track r) {<span [appDuo]="false"><img [appCover]="r" [size]="26" alt="" loading="lazy"></span>}
                    @if (p.records.length > COVERS) {<span class="more num">+ {{ p.records.length - COVERS }}</span>}</span>
                </span>
              </button>
            }
          </div>
        } @else if (load.error()) {
          <div class="loading">The players did not load</div>
        } @else {
          <div class="loading caps">Loading…</div>
        }
      </div>
    </div>
    <app-panel/>
  `,
  styles: `
    :host { display: grid; grid-template-columns: minmax(0, 1fr) 0; grid-template-areas: "page panel"; align-items: start; }
    :host(.panel-open) { grid-template-columns: minmax(0, 1fr) var(--panel-w, 33%); }
    .page { grid-area: page; min-width: 0; padding-bottom: 72px; }
    app-panel { grid-area: panel; }
    @media (min-width: 680px) { app-panel { position: sticky; top: var(--bar-h, 0px); height: calc(100dvh - var(--bar-h, 0px)); } }
    app-v2-head { padding: 16px 28px 12px; }
    .wide { max-width: 1640px; margin: 0 auto; padding: 0 28px; }
    .headline { display: flex; align-items: end; flex-wrap: wrap; gap: 10px 30px; margin: 26px 0 16px; border-bottom: 2px solid var(--ink); padding-bottom: 14px; }
    h1 { font: 600 clamp(52px, 8vw, 96px)/.95 "Oswald", sans-serif; letter-spacing: -.01em; text-transform: uppercase; margin: 0; }
    .headline p { margin: 0 0 8px; max-width: 48ch; color: var(--muted); }
    .tools { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px 24px; margin: 0 0 24px; }
    .set { display: flex; flex-wrap: wrap; gap: 8px; }
    .pill b { display: inline-block; width: 10px; height: 10px; margin-right: 7px; vertical-align: -1px; }
    .wall { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 24px 18px; }
    .pl { display: grid; grid-template-columns: minmax(0, 1fr); align-content: start; padding: 0; border: 0; background: none; color: var(--ink); text-align: left; cursor: pointer; content-visibility: auto; contain-intrinsic-size: auto 350px; overflow-clip-margin: 6px; }
    .pic { grid-area: 1 / 1; aspect-ratio: 4 / 5; box-shadow: inset 0 0 0 2px var(--ink); }
    .pic::after { content: ""; position: absolute; inset: 0; box-shadow: inset 0 0 0 2px var(--ink); }
    .none { position: absolute; inset: 0; display: grid; place-items: center; font: 400 76px "Oswald", sans-serif; color: color-mix(in srgb, var(--ink) 62%, var(--cyan)); }
    .name { grid-area: 1 / 1; align-self: end; justify-self: start; z-index: 1; max-width: 88%; margin-bottom: 10px; background: var(--ink); color: var(--paper); font: 600 21px/1.05 "Oswald", sans-serif; text-transform: uppercase; padding: 8px 10px 6px; overflow-wrap: anywhere; }
    .pro { grid-area: 1 / 1; align-self: start; justify-self: end; z-index: 1; margin: 10px 10px 0 0; }
    .info { display: grid; gap: 3px; padding-top: 9px; }
    .ins { font-size: 15px; line-height: 1.25; font-style: italic; }
    .yrs { font: 400 11.5px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
    .recs { display: flex; flex-wrap: wrap; align-items: center; gap: 3px; margin-top: 3px; }
    .recs .duo { width: 26px; height: 26px; flex: none; }
    .more { font: 400 11.5px "Oswald", sans-serif; color: var(--muted); margin-left: 3px; }
    .pl.at .name { background: var(--cyan-deep); }
    @media (hover: hover) { .pl:hover .recs .duo { background: #fff; } .pl:hover .recs .duo img { filter: none; } }
    .pl:focus-visible { outline: 3px solid var(--cyan-deep); outline-offset: 3px; }
    @media (max-width: 679px) {
      app-v2-head { padding: 12px 16px 10px; }
      .wide { padding: 0 16px; } .headline { margin-top: 18px; }
      .wall { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px 12px; }
      .name { font-size: 16px; padding: 6px 8px 4px; } .none { font-size: 54px; }
      .pill { padding: 6px 10px 5px; }
    }
  `,
  host: { '(click)': 'panel.clicked($event)', '[class.panel-open]': 'panel.isOpen()', '[style.--panel-w.px]': 'panel.width()' },
})
export class V2PlayersComponent {
  private readonly v2 = inject(V2DataService);
  readonly panel = inject(PanelService);
  readonly ORDERS = WALL_ORDERS;
  readonly COVERS = COVERS;
  readonly initials = initials;
  readonly years = yearsOf;

  /** The pane stack in the URL. */
  readonly p = input<string>();
  private readonly panes = syncPanes(() => this.p());

  /** The records give the covers. */
  readonly load = resource({
    params: () => this.v2.epoch(),
    loader: async () => { const [people] = await Promise.all([this.v2.people(), this.v2.records()]); return people; },
  });
  readonly people = signal<V2Player[] | null>(null);

  readonly family = signal<Family | null>(null);
  readonly order = signal<WallOrder>('records');
  readonly shown = computed(() => wallOf(this.people() ?? [], this.family(), this.order()));
  /** The families that hold somebody, each with its count. */
  readonly families = computed(() => FAMILIES.map(([id, color, name]) => ({ id, color, name, n: (this.people() ?? []).filter((x) => x.family === id).length })).filter((f) => f.n));
  /** The person whose pane is open: the tile keeps its photograph. */
  readonly open = computed(() => { const t = this.panel.top(); return t?.kind === 'tag' ? t.id : null; });

  plays(p: V2Player): string { return p.instrument || (p.band ? 'band' : 'leader'); }

  constructor() {
    inject(Title).setTitle('Players · Trane');
    effect(() => { if (this.load.hasValue()) this.people.set(this.load.value()); });
  }
}
