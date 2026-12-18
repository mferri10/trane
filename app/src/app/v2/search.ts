// The search box of the home screen (trane-a98; docs/ux-map.md, "The home screen"). One box. It first finds records
// in Trane, with no request: the home screen searches the bundle (`searchRecords`) and hands the result in. A row
// says why it matched. Under them, for the user who has a Jellyfin user: the albums of the Jellyfin library that
// Trane does not hold, from home (`GET /api/library/search`). Each has an "Ingest" button. The button opens one
// small form: the words that bring the record in, which may stay empty (pre-brief q3 A), then "Start".
// When home is away, the rows of Trane stay and the list says that the library is not reachable.
// Another user never sees the library part, the button or the cost.

import { Component, computed, effect, inject, input, model, output, signal, untracked } from '@angular/core';
import { MarksService } from '../core/marks.service';
import { CoverDirective } from '../shared/cover';
import { IngestService } from './ingest.service';
import type { Found } from './pure';
import type { LibraryAlbum, V2RecordLine } from './types';

type Library = { state: 'idle' | 'loading' | 'away' } | { state: 'ok'; albums: LibraryAlbum[] };

/** The rows of Trane that show before "Show all": the library part must stay in sight. */
const FIRST = 5;
const WAIT_MS = 300;

@Component({
  selector: 'app-v2-search',
  imports: [CoverDirective],
  template: `
    <input #box type="search" [value]="q()" (input)="type(box.value)" (focus)="focused.set(true)" (keydown.enter)="first()"
           placeholder="A record, an artist, a player, a tag" aria-label="Search the records" autocomplete="off" spellcheck="false" enterkeyhint="search">
    @if (q()) {<button type="button" class="x" aria-label="Clear the search" (click)="type(''); box.focus()">×</button>}
    @if (open()) {
      <div class="drop">
        <p class="sec">In Trane <small>{{ found().length }} {{ found().length === 1 ? 'record' : 'records' }}</small></p>
        @for (f of rows(); track f.id) {
          <a class="row" [href]="'#/v2/record/' + f.id">
            <img [appCover]="f.id" [size]="44" alt="" loading="lazy">
            <span class="who"><b>{{ f.rec.title }}</b><span class="sub">{{ f.rec.artist }} · <span class="num">{{ f.rec.year }}</span></span>
              @if (f.why) {<span class="why">{{ f.why }}</span>}</span>
            <span class="go">Open →</span>
          </a>
        } @empty {<p class="none">No record in Trane matches.</p>}
        @if (found().length > FIRST && !all()) {<button type="button" class="btn ghost more" (click)="all.set(true)">Show all {{ found().length }}</button>}

        @if (marks.library()) {
          <p class="sec">In your Jellyfin library <small>not in Trane yet</small></p>
          @switch (lib().state) {
            @case ('ok') {
              @for (a of albums(); track a.id) {
                <div class="row album">
                  <span class="nocov" aria-hidden="true"></span>
                  <span class="who"><b>{{ a.title }}</b><span class="sub">{{ a.artist }}@if (a.year) { · <span class="num">{{ a.year }}</span>}</span></span>
                  @if (a.request || ingest.busy().has(a.id)) {<span class="go">Ingesting</span>}
                  @else if (asking() !== a.id) {<button type="button" class="btn" (click)="ask(a.id)">Ingest</button>}
                  @if (asking() === a.id) {
                    <div class="ask">
                      <label [attr.for]="'seed-' + a.id">What brings this record in? A line you read, a thing you heard. You can leave it empty.</label>
                      <textarea #seed [id]="'seed-' + a.id" maxlength="4000"></textarea>
                      <div class="acts">
                        <button type="button" class="btn" [disabled]="sending()" (click)="start(a, seed.value)">Start</button>
                        <button type="button" class="btn ghost" (click)="asking.set(null)">Cancel</button>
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
      </div>
    }
  `,
  styles: `
    :host { display: block; position: relative; margin: 16px 0 10px; }
    input { width: 100%; box-sizing: border-box; font: 400 20px "Newsreader", serif; color: var(--ink); background: var(--surface); border: 2px solid var(--ink); border-radius: 6px; padding: 12px 46px 12px 14px; outline-offset: 2px; -webkit-appearance: none; appearance: none; }
    input::placeholder { color: var(--faint); }
    input::-webkit-search-cancel-button { display: none; }
    .x { position: absolute; right: 4px; top: 4px; width: 44px; height: 44px; border: 0; background: none; color: var(--muted); font-size: 24px; cursor: pointer; }
    .drop { position: absolute; z-index: 30; left: 0; right: 0; top: calc(100% + 6px); background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; box-shadow: var(--shadow); max-height: min(70dvh, 620px); overflow: auto; overscroll-behavior: contain; padding: 4px 14px 14px; }
    .sec { font: 600 12px "Oswald", sans-serif; letter-spacing: .16em; text-transform: uppercase; border-bottom: 2px solid var(--ink); padding: 12px 0 5px; margin: 0 0 2px; display: flex; gap: 8px; align-items: baseline; }
    .sec small { font: 400 12px "Oswald", sans-serif; letter-spacing: .08em; color: var(--muted); }
    .row { display: grid; grid-template-columns: 44px minmax(0, 1fr) auto; gap: 12px; align-items: center; padding: 8px 0; border-bottom: 1px solid var(--rule); text-decoration: none; }
    .row img, .nocov { width: 44px; height: 44px; border-radius: 3px; object-fit: cover; background: var(--rule); display: block; }
    .nocov { border: 1px dashed var(--faint); background: none; box-sizing: border-box; }
    .who { display: grid; min-width: 0; }
    .row b { font: 600 18px/1.1 "Oswald", sans-serif; text-transform: uppercase; }
    a.row:hover b, a.row:focus-visible b { color: var(--accent); }
    .sub { font-size: 14px; color: var(--muted); }
    .why { font-size: 13px; color: var(--muted); font-style: italic; }
    .go { font: 500 11px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); white-space: nowrap; }
    .btn { border: 0; background: var(--ink); color: var(--bg); border-radius: 999px; padding: 8px 16px; min-height: 36px; cursor: pointer; font: 500 12px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; white-space: nowrap; }
    .btn:disabled { opacity: .5; cursor: default; }
    .btn.ghost { background: none; color: var(--muted); border: 1px solid var(--rule); }
    .more { margin-top: 8px; }
    .none { color: var(--muted); font-size: 15px; padding: 10px 0 2px; margin: 0; }
    .ask { grid-column: 1 / -1; display: grid; gap: 8px; padding: 2px 0 6px; }
    .ask label { font-size: 15px; }
    textarea { font: 400 16px/1.4 "Newsreader", serif; color: var(--ink); background: var(--bg); border: 1px solid var(--faint); border-radius: 4px; padding: 8px 10px; min-height: 64px; resize: vertical; }
    .acts { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
    .cost { font-size: 14px; color: var(--muted); }
    @media (max-width: 559px) {
      input { font-size: 18px; }
      .row { grid-template-columns: 40px minmax(0, 1fr); }
      .row img, .nocov { width: 40px; height: 40px; }
      .row > .go, .row > .btn { grid-column: 2; justify-self: start; }
    }
  `,
  host: { '(document:pointerdown)': 'outside($event)', '(keydown.escape)': 'focused.set(false)' },
})
export class V2SearchComponent {
  readonly marks = inject(MarksService);
  readonly ingest = inject(IngestService);
  /** The text of the box; the home screen keeps it in the URL. */
  readonly q = model('');
  readonly records = input.required<V2RecordLine[]>();
  /** What the text finds in Trane, by the home screen (`searchRecords`). */
  readonly found = input.required<Found[]>();
  /** The first row, on Enter. */
  readonly go = output<string>();

  readonly FIRST = FIRST;
  readonly focused = signal(false);
  readonly all = signal(false);
  readonly asking = signal<string | null>(null);
  readonly sending = signal(false);
  readonly failed = signal(false);
  readonly lib = signal<Library>({ state: 'idle' });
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
    this.focused.set(true);
  }

  first(): void { const f = this.found()[0]; if (f) this.go.emit(f.id); }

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
