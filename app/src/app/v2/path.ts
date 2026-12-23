// The open path, under the line of years at `#/v2/paths/<id>` (trane-a99, trane-a111; docs/ux-map.md, "The paths").
// On the left: what the path follows (a chip that opens the tag pane when the subject is a tag: a player, a term), the
// title, the number of clips with their years, the day it was made or last changed, the intro with its sources, "Play
// the path", and the switch between Clips and Whole tracks. On the right: the steps in order (`path-step.ts`).
// The path plays as ONE run of the player: after a step the next one starts, also after a whole track. The switch is
// remembered on the device; while the path plays it changes the run in place, so the music does not start again.

import { Component, ElementRef, afterRenderEffect, computed, effect, inject, input, output, resource, signal, untracked, viewChildren } from '@angular/core';
import { MarksService } from '../core/marks.service';
import { PlayerService, type PlayReq } from '../core/player.service';
import { PrefsService } from '../core/prefs.service';
import { store } from '../core/util';
import { fmtDay } from '../page/pure';
import { IconComponent } from '../shared/icon';
import { MdComponent } from '../shared/md';
import { FootComponent } from './foot';
import { pathChange, pathItems, pathKind, pathMark, pathRunKey, pathSpan, strikeAt, type PathMode } from './path-pure';
import { V2PathStepComponent } from './path-step';
import { STEMS } from './pure';
import { V2DataService } from './v2-data.service';
import type { V2PathFile, V2Strip } from './types';

@Component({
  selector: 'app-v2-path',
  imports: [FootComponent, IconComponent, MdComponent, V2PathStepComponent],
  template: `
    @if (load.error()) {
      <p class="none muted">No such path. Pick one on the line above.</p>
    } @else if (v(); as v) {
      <div class="about">
        <div class="kind"><span class="plate">{{ kind() }}</span>
          @if (v.path.tag) {<button type="button" class="chip" [attr.data-pane]="'tag:' + v.path.tag">{{ v.path.name }}</button>}
        </div>
        <h2>{{ v.path.title }}</h2>
        <div class="meta num">{{ span() }}@if (change(); as c) {<span [class.chg]="c.grew"> · {{ c.text }}</span>}</div>
        @if (v.intro; as intro) {<section class="intro" aria-label="What the path follows"><app-md [text]="intro.body"/><app-foot [of]="intro"/></section>}
        <div class="ctl">
          <button type="button" class="goall" (click)="go()"><app-icon [name]="playing() ? 'pause' : 'play'"/>{{ playing() ? 'Pause' : active() >= 0 ? 'Go on' : 'Play the path' }}</button>
          <span class="modes" role="group" aria-label="What a step plays">
            <button type="button" [attr.aria-pressed]="mode() === 'clips'" (click)="setMode('clips')">Clips</button>
            <button type="button" [attr.aria-pressed]="mode() === 'whole'" (click)="setMode('whole')">Whole tracks</button>
          </span>
        </div>
        <p class="how">{{ mode() === 'clips' ? 'Each step plays its clip, the window marked on the stems. Then the next one starts.' : 'Each step plays its whole track. The window still shows where the clip is.' }} A click on the stems plays from there.</p>
        <div class="legend">
          @if (prefs.blind()) {<button type="button" class="pill" aria-pressed="true" (click)="prefs.setBlind(false)">Listen blind</button>}
          @else {@for (l of STEMS; track l[0]) {<span><i [style.background]="'var(' + l[1] + ')'"></i>{{ l[2] }}</span>}}
        </div>
      </div>
      <div class="steps">
        @for (s of v.steps; track s.track; let i = $index) {
          <app-v2-path-step [s]="s" [n]="i + 1" [strip]="stripOf(s.track)" [duration]="lengthOf(s.track)" [mark]="mark(s.track)"
            [now]="active() === i" [playing]="active() === i && playing()" [heard]="i <= reached() || marks.has('path', mark(s.track))"
            (toggle)="toggle(i)" (seek)="play(i, strike(i, $event))"/>
        }
      </div>
    } @else {
      <p class="none caps muted">Loading…</p>
    }
  `,
  styles: `
    :host { display: grid; grid-template-columns: 400px minmax(0, 1fr); gap: 52px; align-items: start; margin-top: 44px; scroll-margin-top: calc(var(--bar-h, 0px) + 16px); }
    .none { grid-column: 1 / -1; padding: 30px 0 60px; text-align: center; }
    .about { position: sticky; top: calc(var(--bar-h, 0px) + 20px); }
    .kind { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
    .chip { border: 1px solid var(--ink); border-radius: 0; background: var(--card); padding: 3px 10px; min-height: 30px; }
    h2 { font: 600 50px/1 "Oswald", sans-serif; letter-spacing: -.005em; text-transform: uppercase; margin: 14px 0 10px; overflow-wrap: anywhere; }
    .meta { font: 500 13px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
    .chg { color: var(--accent); }
    .intro { font-size: 18px; line-height: 1.48; margin-top: 16px; }
    .ctl { display: flex; margin-top: 22px; width: max-content; max-width: 100%; box-shadow: 0 0 0 2px var(--ink); }
    .ctl button { border: 0; border-radius: 0; background: var(--card); color: var(--ink); font: 500 13px/1.3 "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; padding: 0 14px; min-height: 46px; cursor: pointer; white-space: nowrap; }
    .ctl .goall { display: flex; align-items: center; gap: 8px; background: var(--cyan); color: var(--on-cyan); border-right: 2px solid var(--ink); }
    .modes { display: flex; } .modes button[aria-pressed="true"] { background: var(--ink); color: var(--paper); }
    @media (hover: hover) { .goall:hover { background: var(--face); } .modes button:not([aria-pressed="true"]):hover { background: var(--face); } }
    .how { font-size: 14.5px; line-height: 1.4; color: var(--muted); margin: 12px 0 0; }
    .legend { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 16px; font: 400 11px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
    .legend i { display: inline-block; width: 10px; height: 10px; margin-right: 5px; vertical-align: -1px; }
    .steps { min-width: 0; border-top: 2px solid var(--ink); } .steps app-v2-path-step:first-child { border-top: 0; }
    @container paths (max-width: 1099px) {
      :host { grid-template-columns: minmax(0, 1fr); gap: 28px; }
      .about { position: static; } .intro, .how { max-width: 68ch; }
    }
    @container paths (max-width: 719px) {
      :host { margin-top: 32px; }
      h2 { font-size: 36px; } .intro { font-size: 17px; }
      .ctl { width: 100%; box-sizing: border-box; } .ctl button { padding: 0 10px; letter-spacing: .06em; } .goall { flex: 1; justify-content: center; }
    }
  `,
})
export class V2PathComponent {
  private readonly v2 = inject(V2DataService);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly player = inject(PlayerService);
  readonly prefs = inject(PrefsService);
  readonly marks = inject(MarksService);
  readonly STEMS = STEMS;

  readonly id = input.required<string>();
  /** The path stands on the page, with its height: the page can go to it. */
  readonly ready = output<V2PathFile>();

  /** The path, the covers of its records, and the stems and the length of each track. A new bundle (an ingest ended)
   * loads it again. */
  readonly load = resource({
    params: () => ({ id: this.id(), epoch: this.v2.epoch() }),
    loader: async ({ params }) => { const [path] = await Promise.all([this.v2.path(params.id), this.v2.records()]); return path; },
  });
  /** The last path that loaded: it stays in sight until the next one is there. */
  readonly v = signal<V2PathFile | null>(null);
  private readonly tracks = resource({
    params: () => this.v() ?? undefined,
    loader: async ({ params: v }) => {
      const strips = new Map<string, V2Strip | null>(), lengths = new Map<string, number | null>();
      await Promise.all(v.steps.map(async (s) => {
        const [st, rec] = await Promise.all([this.v2.strips(s.record).catch(() => null), this.v2.record(s.record).catch(() => null)]);
        strips.set(s.track, st?.tracks[s.slug] ?? null);
        lengths.set(s.track, rec?.tracks.find((t) => t.slug === s.slug)?.duration ?? null);
      }));
      return { strips, lengths };
    },
  });
  stripOf(track: string): V2Strip | null | undefined { return this.tracks.hasValue() ? this.tracks.value().strips.get(track) ?? null : undefined; }
  lengthOf(track: string): number | null { return this.tracks.hasValue() ? this.tracks.value().lengths.get(track) ?? null : null; }

  readonly kind = computed(() => pathKind(this.v()?.path.kind ?? ''));
  readonly span = computed(() => {
    const steps = this.v()?.steps ?? [], years = steps.map((s) => s.year).filter((y): y is number => !!y);
    return pathSpan({ steps: steps.length, from: years.length ? Math.min(...years) : null, to: years.length ? Math.max(...years) : null });
  });
  /** When the path was made, or when it last changed and how many clips came in. */
  readonly change = computed(() => {
    const v = this.v(), c = v ? pathChange(v.path, v.steps) : null;
    if (!c) return null;
    const text = c.grew ? `changed on ${fmtDay(c.day)}${c.fresh ? `: ${c.fresh} new clip${c.fresh === 1 ? '' : 's'}` : ''}` : `made on ${fmtDay(c.day)}`;
    return { grew: c.grew, text };
  });

  readonly mode = signal<PathMode>(store.get('trane-path-mode') === 'whole' ? 'whole' : 'clips');

  /** The step the run stands on; -1 when the player holds no run of this path. */
  readonly active = computed(() => {
    const v = this.v(), r = this.player.run();
    if (!v || r?.key !== pathRunKey(v.path.id)) return -1;
    const on = r.items[r.at];
    return v.steps.findIndex((s) => s.record === on.album && s.slug === on.track);
  });
  readonly playing = computed(() => this.active() >= 0 && !this.player.paused());
  /** The furthest step the run reached on this visit: the covers up to it stand in full colour. */
  readonly reached = signal(-1);

  private readonly cards = viewChildren(V2PathStepComponent, { read: ElementRef });
  private shown: string | null = null;
  private was = -1;
  private pressed = false;

  constructor() {
    effect(() => {
      if (!this.load.hasValue()) return;
      const v = this.load.value();
      untracked(() => { if (this.v()?.path.id !== v.path.id) { this.reached.set(-1); this.was = -1; } this.v.set(v); });
    });
    effect(() => { const a = this.active(); untracked(() => this.reached.update((r) => Math.max(r, a))); });
    afterRenderEffect(() => {
      const v = this.v(), id = this.id();
      untracked(() => { if (v && v.path.id === id && this.shown !== id) { this.shown = id; this.ready.emit(v); } });
    });
    // The page follows the run to its next step while the listener looks at the step before it, or pressed "Play the path".
    afterRenderEffect(() => {
      const a = this.active(), cards = this.cards();
      untracked(() => {
        const was = this.was;
        if (a === was) return;
        this.was = a;
        const before = cards[was]?.nativeElement.getBoundingClientRect() as DOMRect | undefined;
        const watched = !!before && before.bottom > 0 && before.top < innerHeight;
        if (a >= 0 && (this.pressed || watched)) this.scrollTo(cards[a]?.nativeElement);
        this.pressed = false;
      });
    });
  }

  /** The top of the open path comes to the top of the window. */
  land(smooth: boolean): void { this.host.nativeElement.scrollIntoView({ block: 'start', behavior: smooth && !calm() ? 'smooth' : 'instant' }); }
  private scrollTo(el?: HTMLElement): void { el?.scrollIntoView({ block: 'nearest', behavior: calm() ? 'instant' : 'smooth' }); }

  mark(track: string): string { return pathMark(this.v()!.path.id, track); }
  strike(i: number, t: number): Partial<PlayReq> { return strikeAt(this.v()!.steps[i], this.mode(), t); }

  /** Play the path from step i on. */
  play(i: number, over: Partial<PlayReq> = {}): void {
    const v = this.v()!;
    this.player.playRun({ key: pathRunKey(v.path.id), label: v.path.title, href: `#/v2/paths/${v.path.id}`, items: pathItems(v, this.mode()) }, i, over);
  }
  toggle(i: number): void { this.active() === i ? this.player.toggle() : this.play(i); }
  go(): void { if (this.active() >= 0) this.player.toggle(); else { this.pressed = true; this.play(0); } }

  setMode(m: PathMode): void {
    if (m === this.mode()) return;
    this.mode.set(m);
    store.set('trane-path-mode', m);
    if (this.active() >= 0) this.player.setRunItems(pathItems(this.v()!, m));
  }
}

const calm = (): boolean => matchMedia('(prefers-reduced-motion: reduce)').matches;
