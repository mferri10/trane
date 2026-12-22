// The search box of the home screen (trane-a98, trane-a109; docs/ux-map.md, "The home screen"). One box. It first
// finds records in Trane, with no request: the home screen searches the bundle (`searchRecords`) and hands the result
// in. The result is a list, in the classic way (Marco: "i still need the results visualized in the \"classic\" way,
// including jellyfin-only records, not just highliting stuff on the board"); the board lights the same records behind
// it. A row says why it matched and has two actions: "On the board" puts the record in focus on the board, and the
// row itself opens the record. Under them, for the user who has a Jellyfin user: the albums of the Jellyfin library
// that Trane does not hold, from home (`GET /api/library/search`), each with its cover (`GET /api/library/cover/<id>`)
// and an "Ingest" button. The button opens one small form: the words that bring the record in, which may stay empty
// (trane-a98 pre-brief q3 A), then "Start". When home is away, the rows of Trane stay and the list says that the
// library is not reachable. Another user never sees the library part, the button or the cost.
// On a phone the list fills the window under the box, and "See them on the board" closes it and shows the matches.

import { Component, ElementRef, computed, effect, inject, input, model, output, signal, untracked, viewChild } from '@angular/core';
import { MarksService } from '../core/marks.service';
import { CoverDirective } from '../shared/cover';
import { DuoDirective } from './duo';
import { IngestService } from './ingest.service';
import type { Found } from './pure';
import type { LibraryAlbum, V2RecordLine } from './types';

type Library = { state: 'idle' | 'loading' | 'away' } | { state: 'ok'; albums: LibraryAlbum[] };

/** The rows of Trane that show before "Show all": the library part must stay in sight. */
const FIRST = 5;
const WAIT_MS = 300;

@Component({
  selector: 'app-v2-search',
  imports: [CoverDirective, DuoDirective],
  template: `
    <input #box type="search" [value]="q()" (input)="type(box.value)" (focus)="focus()" (keydown.enter)="first(); box.blur()" (keydown.escape)="escape($event)"
           placeholder="A record, an artist, a player, a tag" aria-label="Search the records" autocomplete="off" spellcheck="false" enterkeyhint="search">
    @if (q()) {<button type="button" class="x" aria-label="Clear the search" (click)="type(''); box.focus()">×</button>}
    @if (open()) {
      <div class="drop" [style.--drop-top.px]="dropTop()">
        <p class="sec"><span class="plate">In Trane</span><small>{{ found().length }} {{ found().length === 1 ? 'record' : 'records' }}</small>
          @if (found().length) {
            @if (board()) {<em>lit on the board behind this list</em>}
            <button type="button" class="sq onboard" (click)="see()">See them on the board ↓</button>
          }
        </p>
        @for (f of rows(); track f.id) {
          <a class="hit live" [href]="'#/v2/record/' + f.id">
            <span class="cov" appDuo><img [appCover]="f.id" [size]="64" alt="" loading="lazy"></span>
            <span class="who"><b>{{ f.rec.title }}</b><span class="a">{{ f.rec.artist }} · <span class="num">{{ f.rec.year }}</span></span>
              @if (f.why) {<span class="y">{{ f.why }}</span>}</span>
            <span class="do"><button type="button" class="sq" (click)="onBoard($event, f.id)">On the board</button><span class="sq ink">Open →</span></span>
          </a>
        } @empty {<p class="none">No record in Trane matches.</p>}
        @if (found().length > FIRST && !all()) {<button type="button" class="sq more" (click)="all.set(true)">Show all {{ found().length }}</button>}

        @if (marks.library()) {
          <p class="sec"><span class="plate ink">In your Jellyfin library</span><small>not in Trane yet</small></p>
          @switch (lib().state) {
            @case ('ok') {
              @for (a of albums(); track a.id) {
                <div class="hit">
                  @if (noCover().has(a.id)) {<span class="nocov" aria-hidden="true"></span>}
                  @else {<img class="jf" [src]="'/api/library/cover/' + a.id" alt="" loading="lazy" (error)="coverFailed(a.id)">}
                  <span class="who"><b>{{ a.title }}</b><span class="a">{{ a.artist }}@if (a.year) { · <span class="num">{{ a.year }}</span>}</span></span>
                  <span class="do">
                    @if (a.request || ingest.busy().has(a.id)) {<span class="sq still">Ingesting</span>}
                    @else if (asking() !== a.id) {<button type="button" class="sq ink" (click)="ask(a.id)">Ingest</button>}
                  </span>
                  @if (asking() === a.id) {
                    <div class="ask">
                      <label [attr.for]="'seed-' + a.id">What brings this record in? A line you read, a thing you heard. You can leave it empty.</label>
                      <textarea #seed [id]="'seed-' + a.id" maxlength="4000"></textarea>
                      <div class="acts">
                        <button type="button" class="sq ink" [disabled]="sending()" (click)="start(a, seed.value)">Start</button>
                        <button type="button" class="sq" (click)="asking.set(null)">Cancel</button>
                        <span class="cost">A job takes half an hour to an hour and costs about 1 USD.</span>
                      </div>
                      @if (failed()) {<p class="none">The request did not reach home. Try again in a moment.</p>}
                    </div>
                  }
                </div>
              } @empty {<p class="none">No other album in the library matches.</p>}
            }
            @case ('away') {<p class="none">The library at home is not reachable now. The records in Trane are above.</p>}
            @default {<p class="none">Searching the library…</p>}
          }
        }
        <p class="hint">Enter: the first record, on the board · Esc: close the list</p>
      </div>
    }
  `,
  styles: `
    :host { display: block; position: relative; }
    input { width: 100%; box-sizing: border-box; font: 400 21px "Newsreader", serif; color: var(--ink); background: var(--face); border: 2px solid var(--ink); border-radius: 0; padding: 11px 46px 10px 16px; outline: none; box-shadow: 6px 6px 0 0 var(--cyan); -webkit-appearance: none; appearance: none; }
    input:focus-visible { box-shadow: 6px 6px 0 0 var(--cyan-deep); }
    input::placeholder { color: var(--faint); font-style: italic; }
    input::-webkit-search-cancel-button { display: none; }
    .x { position: absolute; right: 6px; top: 5px; width: 40px; height: 40px; border: 0; background: none; color: var(--muted); font-size: 24px; cursor: pointer; }
    .drop { position: absolute; z-index: 50; left: 0; right: -6px; top: calc(100% + 14px); background: var(--face); border: 2px solid var(--ink); box-shadow: 6px 6px 0 0 var(--cyan); max-height: calc(100dvh - var(--drop-top, 140px) - 40px); overflow: auto; overscroll-behavior: contain; padding: 4px 16px 12px; }
    .sec { display: flex; gap: 10px; align-items: baseline; margin: 12px 0 2px; padding-bottom: 7px; border-bottom: 2px solid var(--ink); }
    .sec small { font: 400 12px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
    .sec em { margin-left: auto; font-size: 13.5px; color: var(--muted); }
    .onboard { display: none; margin-left: auto; }
    .hit { display: grid; grid-template-columns: 64px minmax(0, 1fr) auto; gap: 14px; align-items: center; padding: 9px 0; border-bottom: 1px solid var(--rule); text-decoration: none; }
    .cov, .nocov, .jf { width: 64px; height: 64px; display: block; object-fit: cover; }
    .nocov { border: 1.5px dashed var(--faint); box-sizing: border-box; }
    .who { display: grid; min-width: 0; }
    .hit b { font: 600 19px/1.08 "Oswald", sans-serif; letter-spacing: .01em; text-transform: uppercase; }
    .a { font-size: 14.5px; color: var(--muted); }
    .y { font-style: italic; font-size: 14px; color: var(--cyan-deep); }
    @media (hover: hover) { a.hit:hover b { color: var(--cyan-deep); } }
    a.hit:focus-visible b { color: var(--cyan-deep); }
    .do { display: flex; gap: 8px; align-items: center; }
    .still { cursor: default; background: var(--card); }
    .more { margin-top: 10px; }
    .none { color: var(--muted); font-size: 15px; margin: 10px 0 2px; }
    .ask { grid-column: 1 / -1; display: grid; gap: 8px; padding: 0 0 6px; }
    .ask label { font-size: 15px; }
    textarea { font: 400 16px/1.4 "Newsreader", serif; color: var(--ink); background: var(--card); border: 1.5px solid var(--ink); border-radius: 0; padding: 8px 10px; min-height: 62px; resize: vertical; outline: none; }
    .acts { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    .cost { font-size: 14px; color: var(--muted); }
    .hint { margin: 12px 0 0; font: 400 11px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
    @media (max-width: 720px) {
      input { font-size: 17px; padding: 9px 42px 8px 12px; box-shadow: 4px 4px 0 0 var(--cyan); }
      input:focus-visible { box-shadow: 4px 4px 0 0 var(--cyan-deep); }
      .x { top: 1px; right: 2px; }
      .drop { position: fixed; left: 0; right: 0; top: var(--drop-top, 110px); max-height: calc(100dvh - var(--drop-top, 110px)); border-width: 2px 0; box-shadow: none; padding: 0 14px 14px; }
      .sec { flex-wrap: wrap; } .sec em { display: none; }
      .onboard { display: inline-block; }
      .hit { grid-template-columns: 48px minmax(0, 1fr) auto; gap: 10px; align-items: start; }
      .cov, .nocov, .jf { width: 48px; height: 48px; }
      .hit b { font-size: 16px; } .a { font-size: 13.5px; } .y { font-size: 13px; }
      .do { flex-direction: column; align-items: stretch; gap: 5px; text-align: center; }
      .do .sq { padding: 6px 9px 5px; font-size: 10.5px; letter-spacing: .1em; }
      .hint { display: none; }
    }
  `,
  host: { '(document:pointerdown)': 'outside($event)' },
})
export class V2SearchComponent {
  readonly marks = inject(MarksService);
  readonly ingest = inject(IngestService);
  /** The text of the box; the home screen keeps it in the URL. */
  readonly q = model('');
  readonly records = input.required<V2RecordLine[]>();
  /** What the text finds in Trane, by the home screen (`searchRecords`). */
  readonly found = input.required<Found[]>();
  /** The board is in sight behind the list (not on the list arrangement). */
  readonly board = input(false);
  /** A record to put in focus on the board: the first row on Enter, or the "On the board" button of a row. */
  readonly go = output<string>();
  /** "See them on the board": close the list and show the matches. */
  readonly show = output<void>();

  readonly FIRST = FIRST;
  readonly focused = signal(false);
  readonly all = signal(false);
  readonly asking = signal<string | null>(null);
  readonly sending = signal(false);
  readonly failed = signal(false);
  readonly lib = signal<Library>({ state: 'idle' });
  /** The albums of the library whose cover did not come: they show an empty frame. */
  readonly noCover = signal<ReadonlySet<string>>(new Set());
  /** Where the box ends, in px of the window: on a phone the list starts there and fills the rest. */
  readonly dropTop = signal(140);
  private readonly box = viewChild.required<ElementRef<HTMLInputElement>>('box');
  readonly open = computed(() => this.focused() && !!this.q().trim());

  private readonly byId = computed(() => new Map(this.records().map((r) => [r.id, r])));
  readonly rows = computed(() => this.found().slice(0, this.all() ? undefined : FIRST)
    .flatMap((f) => { const rec = this.byId().get(f.id); return rec ? [{ ...f, rec }] : []; }));
  /** Only the albums that Trane does not hold. */
  readonly albums = computed(() => { const l = this.lib(); return l.state === 'ok' ? l.albums.filter((a) => !a.record).slice(0, 12) : []; });

  private timer: ReturnType<typeof setTimeout> | null = null;
  private abort: AbortController | null = null;

  constructor() {
    // The library answers a moment after the typing stops. A new text drops the answer of the old one.
    effect(() => {
      const q = this.q().trim(), may = this.marks.library();
      untracked(() => {
        if (this.timer) clearTimeout(this.timer);
        this.abort?.abort();
        if (!may || q.length < 2) { this.lib.set({ state: 'idle' }); return; }
        this.lib.set({ state: 'loading' });
        this.timer = setTimeout(() => void this.library(q), WAIT_MS);
      });
    });
  }

  type(v: string): void {
    this.q.set(v);
    this.all.set(false);
    this.asking.set(null);
    this.focus();
  }

  focus(): void {
    this.dropTop.set(Math.round(this.box().nativeElement.getBoundingClientRect().bottom + 10));
    this.focused.set(true);
  }

  /** Close the list; the text stays. */
  close(): void { this.focused.set(false); }

  first(): void { const f = this.found()[0]; if (f) { this.close(); this.go.emit(f.id); } }

  onBoard(e: Event, id: string): void {
    e.preventDefault();                     // the row is a link to the record
    this.close();
    this.go.emit(id);
  }

  see(): void { this.close(); this.box().nativeElement.blur(); this.show.emit(); }

  /** Escape closes the list; with the list closed it empties the box. */
  escape(e: Event): void {
    e.stopPropagation();
    if (this.open()) this.close(); else this.type('');
  }

  coverFailed(id: string): void { this.noCover.update((s) => new Set(s).add(id)); }

  ask(id: string): void { this.failed.set(false); this.asking.set(id); }

  async start(a: LibraryAlbum, seed: string): Promise<void> {
    this.sending.set(true);
    this.failed.set(false);
    try {
      await this.ingest.start(a.id, seed.trim());
      this.asking.set(null);
      this.focused.set(false);            // the job line stands under the box: show it
    } catch { this.failed.set(true); } finally { this.sending.set(false); }
  }

  outside(e: Event): void {
    const host = (e.target as HTMLElement | null)?.closest?.('app-v2-search');
    if (!host) this.focused.set(false);
  }

  private async library(q: string): Promise<void> {
    const abort = (this.abort = new AbortController());
    try {
      const r = await fetch(`/api/library/search?q=${encodeURIComponent(q)}`, { cache: 'no-store', signal: abort.signal });
      if (abort.signal.aborted) return;
      // 403: this user has no library. Any other failure: home is away.
      if (r.status === 403) { this.lib.set({ state: 'idle' }); return; }
      if (!r.ok) { this.lib.set({ state: 'away' }); return; }
      const j = (await r.json()) as { albums?: LibraryAlbum[] };
      if (!abort.signal.aborted) this.lib.set({ state: 'ok', albums: j.albums ?? [] });
    } catch { if (!abort.signal.aborted) this.lib.set({ state: 'away' }); }
  }
}
