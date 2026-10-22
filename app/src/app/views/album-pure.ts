// The album page's pure part: the one route for `#/album/<id>` and `#/album/<id>/<track>`, the URL the scroll writes,
// and the order the VERBATIM belt takes its cards in. Tested in album-pure.spec.ts.

import type { UrlMatchResult, UrlSegment } from '@angular/router';
import type { Excerpt } from '../core/types';

/** `album/<id>` and `album/<id>/<track>` as ONE route, so a scroll that names a track (or the head) keeps the page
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
