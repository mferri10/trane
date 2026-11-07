// The album page's tab strip (docs/ux-map.md, "The album page"; trane-a72): Intro, then one tab per track, the number
// and the title. It sticks under the player bar (and the rail line on a narrow window), so a long intro can still
// switch. On a narrow window it scrolls sideways and keeps the open tab in view. The tab of the track the player
// holds carries a play mark; a heard track carries the dot. Each tab is a link: `#/album/<id>` for the intro,
// `#/album/<id>/<track>` for a track. The left and right arrow keys step one tab (roving focus, as an ARIA tab list).

import { Component, ElementRef, afterRenderEffect, inject, input, output } from '@angular/core';
import { HeardComponent } from '../shared/chips';
import { key } from '../core/util';
import type { Album, Trace } from '../core/types';

@Component({
  selector: 'app-album-tabs',
  imports: [HeardComponent],
  template: `
    <a role="tab" class="tab intro" [href]="'#/album/' + a().id" [class.on]="open() === null" [attr.aria-selected]="open() === null" [attr.tabindex]="open() === null ? 0 : -1" (click)="pick($event, null)">Intro</a>
    @for (t of a().tracks; track t.id; let i = $index) {
      <a role="tab" class="tab" [href]="'#/album/' + a().id + '/' + t.id" [attr.data-tab]="t.id" [class.on]="open() === t.id" [class.playing]="playing() === key(a().id, t.id)"
        [attr.aria-selected]="open() === t.id" [attr.tabindex]="open() === t.id ? 0 : -1" [title]="t.title" (click)="pick($event, t.id)"><span class="n num">{{ i + 1 }}</span><span class="tt">{{ t.title }}</span><app-heard [on]="heard()?.tracks?.[key(a().id, t.id)]"/></a>
    }`,
  styles: `
    :host { position: sticky; top: calc(var(--bar-h, 0px) + var(--rail-h, 0px)); z-index: 3; display: flex; gap: 4px; overflow-x: auto; scrollbar-width: none;
      background: var(--bg); border-bottom: 1px solid var(--rule); margin: 0 -4px; padding: 0 4px; scroll-padding: 0 24px; }
    :host::-webkit-scrollbar { display: none; }
    .tab { flex: none; display: flex; align-items: baseline; gap: 6px; max-width: 220px; padding: 12px 10px 10px; text-decoration: none; color: var(--muted);
      font: 500 13px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; border-bottom: 2px solid transparent; margin-bottom: -1px; }
    .tab:hover { color: var(--ink); }
    .tab.on { color: var(--ink); border-bottom-color: var(--accent); }
    .tab .n { color: var(--faint); }
    .tab.on .n, .tab.playing .n { color: var(--accent); }
    .tab.playing .n::before { content: "▶ "; font-size: 9px; vertical-align: 1px; }
    .tt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
  `,
  host: { role: 'tablist', 'aria-label': 'Album tabs', '(keydown)': 'onKey($event)' },
})
export class AlbumTabsComponent {
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly key = key;
  readonly a = input.required<Album>();
  /** The open tab: a track id, or null for the intro. */
  readonly open = input.required<string | null>();
  /** "<album>/<track>" that the player holds, or null. */
  readonly playing = input<string | null>(null);
  readonly heard = input<Trace | null>(null);
  /** A tab was picked (a tap or an arrow key): the page changes the URL. */
  readonly pick$ = output<string | null>({ alias: 'pick' });

  constructor() {
    // The open tab stays in view in a strip that scrolls sideways; the page itself does not move.
    afterRenderEffect(() => {
      const id = this.open(), el = this.tabEl(id);
      if (!el) return;
      const strip = this.host.nativeElement, l = el.offsetLeft - strip.offsetLeft, r = l + el.offsetWidth;
      if (l < strip.scrollLeft + 24) strip.scrollTo({ left: Math.max(0, l - 24) });
      else if (r > strip.scrollLeft + strip.clientWidth - 24) strip.scrollTo({ left: r - strip.clientWidth + 24 });
    });
  }

  private tabEl(id: string | null): HTMLElement | null {
    const strip = this.host.nativeElement;
    return id === null ? strip.querySelector<HTMLElement>('.tab.intro') : strip.querySelector<HTMLElement>(`.tab[data-tab="${CSS.escape(id)}"]`);
  }

  pick(e: MouseEvent, id: string | null): void {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    this.pick$.emit(id);
  }

  onKey(e: KeyboardEvent): void {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    const ids: (string | null)[] = [null, ...this.a().tracks.map((t) => t.id)];
    const j = ids.indexOf(this.open()) + (e.key === 'ArrowRight' ? 1 : -1);
    if (j < 0 || j >= ids.length) return;
    e.preventDefault();
    this.pick$.emit(ids[j]);
    queueMicrotask(() => this.tabEl(ids[j])?.focus());
  }
}
