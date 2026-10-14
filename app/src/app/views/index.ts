// The interim index at `#/`: every record in time order, the threads, the pairings, the concepts. One line each.
// The landing (trane-a47) and the board (trane-a45) replace it.

import { Component, computed, effect, inject, resource } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { DataService } from '../core/data.service';
import { HeardComponent } from '../shared/chips';
import type { TimelineRecord } from '../core/types';

const ROLE: Record<string, string> = { classic: 'Classic', avant: 'Avant cousin', also: 'Another answer' };

@Component({
  selector: 'app-index',
  imports: [HeardComponent],
  template: `<div class="wrap index">
    <div class="tl-top"><div class="tl-brand">Tra<span>ne</span></div></div>
    <p class="tl-question">Why does this sound like this?</p>
    <p class="muted">An interim index. The records answer the question, in time order.</p>
    @if (page(); as T) {
      <div class="h2">Records</div>
      <ul class="records">
        @for (r of records(); track r.id) {
          <li [class.off]="r.state === 'not_owned'">
            <img class="tl-cover" [src]="'/api/cover/' + r.id" alt="" loading="lazy">
            <div>
              <div class="tl-by">{{ r.artist }}</div>
              <div class="tl-title">@if (linkOf(r); as href) {<a [href]="href">{{ r.title }}</a>} @else {{{ r.title }}}<app-heard [on]="T.heard.records[r.id]"/></div>
              <div class="tl-when num">{{ r.year }} · {{ role(r) }}@if (r.state === 'not_owned') { · not on the drive}</div>
            </div>
          </li>
        }
      </ul>
    } @else if (load.error(); as err) {
      <div class="loading">Something went wrong: {{ err }}</div>
    } @else {
      <div class="loading caps">Loading…</div>
    }
    @if (lib(); as lib) {
      @if (lib.threads?.length) {
        <div class="h2">Threads</div>
        <ul class="tl-links">@for (t of lib.threads; track t.id) {<li><a [href]="'#/thread/' + t.id">{{ t.title }}</a> <span class="muted">{{ t.clips.length }} clips</span></li>}</ul>
      }
      <div class="h2">Pairings</div>
      <ul class="tl-links">@for (p of lib.pairings; track p.id) {<li><a [href]="'#/pair/' + p.id">{{ p.title }}</a> <span class="muted num">{{ p.years || '' }}</span></li>}</ul>
      <div class="h2">Concepts</div>
      <div class="chips" style="margin-bottom:64px">@for (c of lib.concepts; track c.id) {<a class="chip" [href]="'#/concept/' + c.id">{{ c.name }}</a>}</div>
    }
  </div>`,
  styles: `
    .tl-top { display: flex; justify-content: space-between; align-items: center; padding: 12px 0 4px; }
    .tl-brand { font: 600 30px/1 "Oswald", sans-serif; text-transform: uppercase; }
    .tl-brand span { color: var(--accent); }
    .tl-question { font-style: italic; font-size: clamp(24px, 6.5vw, 34px); line-height: 1.2; margin: 14px 0 6px; }
    .records { list-style: none; margin: 0; padding: 0; }
    .records li { display: grid; grid-template-columns: 72px 1fr; gap: 14px; align-items: center; padding: 10px 0; border-bottom: 1px solid var(--rule); }
    .records li.off .tl-cover { filter: grayscale(1); opacity: .45; }
    .tl-by { font: 400 12px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
    .tl-title { font: 600 19px/1.1 "Oswald", sans-serif; text-transform: uppercase; margin: 2px 0; }
    .tl-title a { text-decoration: none; }
    .tl-when { font-size: 14px; color: var(--muted); }
  `,
})
export class IndexComponent {
  private readonly data = inject(DataService);
  private readonly title = inject(Title);
  readonly lib = this.data.lib;
  /** The loaded data, or undefined while loading and on an error. */
  readonly page = computed(() => (this.load.hasValue() ? this.load.value() : undefined));
  // The index is one line per record; the heard marks come from the trace beside it.
  readonly load = resource({ loader: async () => { const [T, heard] = await Promise.all([this.data.timeline(), this.data.trace()]); return { ...T, heard }; } });

  /** Records in time order; the classic first within a year. */
  readonly records = computed(() => [...(this.page()?.records || [])].sort((a, b) => a.year - b.year || (a.role === 'classic' ? -1 : 1)));

  role(r: TimelineRecord): string { return ROLE[r.role] || r.role; }

  linkOf(r: TimelineRecord): string | null {
    if (r.role === 'classic') return `#/stop/${r.id}`;
    return r.album ? `#/album/${r.album}` : null;
  }

  constructor() {
    effect(() => this.title.setTitle('Trane'));
  }
}
