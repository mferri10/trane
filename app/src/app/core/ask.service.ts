// Ask more: what is on screen, and the suggested questions. The sheet pane is AskComponent.

import { Injectable, computed, inject } from '@angular/core';
import { DataService } from './data.service';
import { PlayerService } from './player.service';
import { RouteService } from './route.service';
import { fmt } from './util';
import type { AskContext } from './types';

const ROUTES = new Set(['album', 'stop', 'thread', 'concept']);
const quoted = (s: string) => `“${s}”`;

@Injectable({ providedIn: 'root' })
export class AskService {
  private readonly data = inject(DataService);
  private readonly player = inject(PlayerService);
  private readonly route = inject(RouteService);

  /** What is on screen, from the route and the player. Null on routes without a subject. */
  readonly screen = computed<AskContext | null>(() => {
    const { parts: p, query } = this.route.parts();
    if (!ROUTES.has(p[0]) || !p[1]) return null;
    const ctx: AskContext = { route: 'album', player: this.playing() };
    if (p[0] === 'album' && p[2]) {
      ctx.route = 'track'; ctx.album = p[1]; ctx.track = p[2];
      const t = parseFloat(query.get('t') ?? '');
      if (!Number.isNaN(t)) ctx.t = t;
    } else if (p[0] === 'album') { ctx.route = 'album'; ctx.album = p[1]; }
    else if (p[0] === 'stop') { ctx.route = p[2] === 'theory' ? 'theory' : 'stop'; ctx.stop = p[1]; }
    else if (p[0] === 'thread') { ctx.route = 'thread'; ctx.thread = p[1]; }
    else if (p[0] === 'concept') { ctx.route = 'concept'; ctx.concept = p[1]; }
    return ctx;
  });

  playing(): AskContext['player'] {
    const album = this.player.album(), track = this.player.track();
    return album && track ? { album, track, t: Math.round(this.player.time() * 10) / 10 } : {};
  }

  /** Two or three questions built from the context. No model call. */
  suggestions(ctx: AskContext): string[] {
    const lib = this.data.lib();
    if (!lib) return [];
    const albumOf = (id?: string) => lib.albums.find((a) => a.id === id);
    if (ctx.route === 'track') {
      const a = albumOf(ctx.album), t = a?.tracks.find((x) => x.id === ctx.track);
      const at = ctx.player.album === ctx.album && ctx.player.track === ctx.track ? ctx.player.t : ctx.t;
      const out: string[] = [];
      if (at != null) out.push(`What happens at ${fmt(at)}?`);
      if (t) out.push(`What did critics write about ${quoted(t.title)}?`, `How was ${quoted(t.title)} recorded?`);
      return out;
    }
    if (ctx.route === 'album') {
      const a = albumOf(ctx.album);
      return a ? [`How was ${a.title} received when it came out?`, `What did the musicians say about ${a.title}?`] : [];
    }
    if (ctx.route === 'stop' || ctx.route === 'theory') {
      const a = lib.albums.find((x) => x.record === ctx.stop);
      const name = a ? a.title : 'this record';
      return [`Why does ${name} matter?`, `What do the two records of this stop share?`];
    }
    if (ctx.route === 'thread') {
      const th = lib.threads.find((x) => x.id === ctx.thread);
      return th ? [`What have writers said about this? (${th.title})`] : [];
    }
    if (ctx.route === 'concept') {
      const c = this.data.concept(ctx.concept);
      return c ? [`Who first wrote about ${c.name.toLowerCase()}?`, `What do musicians say about ${c.name.toLowerCase()}?`] : [];
    }
    return [];
  }
}
