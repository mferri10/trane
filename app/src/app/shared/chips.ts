// Concept chips, the "hear it" button, the heard mark, the track list and the "what was written" list.

import { Component, computed, inject, input } from '@angular/core';
import { DataService } from '../core/data.service';
import { GlossaryService } from '../core/glossary.service';
import { PlayerService } from '../core/player.service';
import { SheetService } from '../core/sheet.service';
import { key } from '../core/util';
import { InlinePipe, MdComponent } from './md';
import { IconComponent } from './icon';
import type { Album, Concept, Excerpt, Trace } from '../core/types';

/** Chips for concept ids. A tap opens the concept sheet. */
@Component({
  selector: 'app-chips',
  template: `@for (c of concepts(); track c.id) {<button type="button" class="chip" (click)="sheet.openConcept(c.id)">{{ c.name }}</button>}`,
  host: { class: 'chips', '[hidden]': '!concepts().length' },
})
export class ChipsComponent {
  private readonly data = inject(DataService);
  readonly sheet = inject(SheetService);
  readonly ids = input<(string | undefined)[] | null | undefined>();
  readonly concepts = computed(() => (this.ids() || []).map((id) => this.data.concept(id)).filter((c): c is Concept => !!c));
}

/** "Hear it": the concept's clip through the one player. Nothing when the concept has no clip. */
@Component({
  selector: 'app-hear',
  imports: [IconComponent],
  template: `@if (concept()?.clip; as clip) {
    <button type="button" class="hear" (click)="glossary.hear(concept() ?? null)"><app-icon name="play"/><span>Hear it</span><small>{{ clip.label || '' }}</small></button>
  }`,
  host: { style: 'display: contents' },
})
export class HearComponent {
  readonly glossary = inject(GlossaryService);
  readonly concept = input<Concept | null | undefined>();
}

/** A plain mark for a heard track or record. Nothing is counted. */
@Component({
  selector: 'app-heard',
  template: `@if (on()) { <span class="tl-heard" title="Heard">●</span>}`,
  host: { style: 'display: contents' },
})
export class HeardComponent {
  readonly on = input<unknown>();
}

/** The annotated tracks of an album, each a link to its track view. `heard` is the trace. With `play`, each row
 * starts with a play button through the one player; the track resumes where it was left (trane-a56). */
@Component({
  selector: 'app-tracks',
  imports: [HeardComponent, IconComponent],
  template: `<ul class="tracks" [class.with-play]="play()">
    @for (t of album().tracks; track t.id; let i = $index) {
      <li>
        @if (play()) {<button type="button" class="tbtn play sm" [attr.aria-label]="playing(t.id) ? 'Pause' : 'Play ' + t.title" (click)="toggle(t.id)"><app-icon [name]="playing(t.id) ? 'pause' : 'play'"/></button>}
        <a [href]="'#/album/' + album().id + '/' + t.id">
          <span class="n">{{ i + 1 }}</span><span class="t">{{ t.title }}<app-heard [on]="heard()?.tracks?.[album().id + '/' + t.id]"/></span>
          <span class="badges">@if (t.form[0]?.name; as name) {<span class="badge">{{ name }}</span>}<span class="badge">{{ t.notes.length }} notes</span></span>
          <span class="s">{{ t.summary || '' }}</span>
        </a>
      </li>
    }
  </ul>`,
  host: { style: 'display: block' },
})
export class TracksComponent {
  readonly player = inject(PlayerService);
  readonly album = input.required<Album>();
  readonly heard = input<Trace | null>(null);
  readonly play = input(false);

  following(track: string): boolean { return this.player.loaded() === key(this.album().id, track); }
  playing(track: string): boolean { return this.following(track) && !this.player.paused(); }
  toggle(track: string): void {
    const a = this.album().id;
    if (this.following(track)) this.player.toggle();
    else void this.player.play({ album: a, track, at: this.player.savedPos(a, track) });
  }
}

/** "What was written": each excerpt with its why line, its citation, a link out, and its moment. An empty heading
 * shows the list alone (the unfold puts it under its own summary line). */
@Component({
  selector: 'app-written',
  imports: [InlinePipe, MdComponent, ChipsComponent],
  template: `@if (items().length) {
    @if (heading()) {<div class="h2">{{ heading() }}</div>}
    <ul class="written">
      @for (e of items(); track e.id) {
        <li>
          <div class="why" [innerHTML]="e.why | inline"></div>
          <blockquote><app-md [text]="'“' + e.quote + '”'"/></blockquote>
          <div class="cite"><span [innerHTML]="e.cite | inline"></span>@if (e.href) { · <a [href]="e.href" target="_blank" rel="noopener">Source ↗</a>}</div>
          @if (linkOf(e); as l) {<a class="at" [href]="l.href">{{ l.label }} →</a>}
          <app-chips [ids]="e.concepts"/>
        </li>
      }
    </ul>
  }`,
})
export class WrittenComponent {
  readonly items = input<Excerpt[]>([]);
  readonly heading = input('What was written');
  /** The album the list belongs to. Without one, each excerpt names its own album. */
  readonly album = input<Album | null>(null);

  linkOf(e: Excerpt): { href: string; label: string } | null {
    const a = this.album();
    const albumId = a?.id || e.album;
    if (!albumId || (!e.track && !e.album)) return null;
    const at = e.t != null ? `${this.fmt(e.t)} in ` : '';
    if (a) {
      if (!e.track) return null;
      const title = a.tracks.find((t) => t.id === e.track)?.title || e.track;
      return { href: `#/album/${a.id}/${e.track}${e.t != null ? `?t=${e.t}` : ''}`, label: `${at}${title}` };
    }
    const href = `#/album/${e.album}${e.track ? `/${e.track}${e.t != null ? `?t=${e.t}` : ''}` : ''}`;
    return { href, label: `${at}${e.trackTitle || e.albumTitle || ''}` };
  }

  private fmt(t: number): string { return `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`; }
}
