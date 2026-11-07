// The album page's pure part: the one route for `#/album/<id>` and `#/album/<id>/<track>`, the URL a tab writes,
// the tab a swipe or an arrow key steps to, and the order the VERBATIM belt takes its cards in. Tested in
// album-pure.spec.ts.

import type { UrlMatchResult, UrlSegment } from '@angular/router';
import type { Excerpt } from '../core/types';

/** `album/<id>` and `album/<id>/<track>` as ONE route, so a tab change (the intro or a track) keeps the page
 * component: two route entries would rebuild it on every change between them. */
export function albumMatcher(segs: UrlSegment[]): UrlMatchResult | null {
  if (segs[0]?.path !== 'album' || segs.length < 2 || segs.length > 3) return null;
  const posParams: Record<string, UrlSegment> = { album: segs[1] };
  if (segs[2]) posParams['track'] = segs[2];
  return { consumed: segs, posParams };
}

/** `#/album/<id>[/<track>]?p=<panes>`: the commands and the query for the router. `t` is a landing only; the
 * page never writes it back. */
export function albumUrl(album: string, track: string | null, p?: string | null): { commands: string[]; queryParams: Record<string, string | null> } {
  return { commands: track ? ['/album', album, track] : ['/album', album], queryParams: { p: p || null, t: null } };
}

/** The belt's order (op5 A). While a track of this album plays: that track's excerpts first, the timed ones from the
 * playhead on (then the ones before it), then its untimed ones; then the album's general excerpts (no track); then
 * the other tracks' excerpts, in album order. Nothing plays here: the album's order. */
export function beltOrder(items: Excerpt[], playing: { track: string; t: number } | null): Excerpt[] {
  if (!playing) return [...items];
  const own = items.filter((e) => e.track === playing.track);
  const ahead = own.filter((e) => e.t != null && e.t >= playing.t - 5).sort((a, b) => a.t! - b.t!);
  const behind = own.filter((e) => e.t != null && e.t < playing.t - 5).sort((a, b) => a.t! - b.t!);
  const untimed = own.filter((e) => e.t == null);
  const general = items.filter((e) => !e.track);
  const rest = items.filter((e) => e.track && e.track !== playing.track);
  return [...ahead, ...untimed, ...behind, ...general, ...rest];
}

/** The open tab: the URL's track when the album has it, else the intro (null). An old link to a track that is gone
 * still lands, on the intro. */
export function openTab(tracks: { id: string }[], track: string | null | undefined): string | null {
  return track && tracks.some((t) => t.id === track) ? track : null;
}

/** The tab `d` steps from `cur` (null: the intro): the intro, then the tracks in order. None past either end. */
export function stepTab(tracks: { id: string }[], cur: string | null, d: -1 | 1): string | null | undefined {
  const tabs: (string | null)[] = [null, ...tracks.map((t) => t.id)];
  const i = tabs.indexOf(cur);
  const j = (i < 0 ? 0 : i) + d;
  return j >= 0 && j < tabs.length ? tabs[j] : undefined;
}

/** A swipe: at least 60 px across, and twice as far across as down, so a vertical scroll never turns a tab or an
 * album. -1 is a swipe to the left (the next one), 1 to the right (the previous one), 0 no swipe. */
export function swipeDir(dx: number, dy: number): -1 | 0 | 1 {
  if (Math.abs(dx) < 60 || Math.abs(dx) < 2 * Math.abs(dy)) return 0;
  return dx < 0 ? -1 : 1;
}
