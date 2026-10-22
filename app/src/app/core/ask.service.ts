// Ask more: what is on screen, and the suggested questions. The sheet pane is AskComponent.

import { Injectable, computed, inject } from '@angular/core';
import { DataService } from './data.service';
import { PlayerService } from './player.service';
import { RouteService } from './route.service';
import { fmt } from './util';
import { splitAt } from '../board/view';
import { parsePanes } from '../panel/panel.service';
import { PageService } from '../page/page.service';
import type { AskContext } from './types';

const ROUTES = new Set(['album', 'board', 'stops', 'threads']);
const quoted = (s: string) => `“${s}”`;

@Injectable({ providedIn: 'root' })
export class AskService {
  private readonly data = inject(DataService);
  private readonly player = inject(PlayerService);
  private readonly route = inject(RouteService);
  private readonly page = inject(PageService);

  /** What is on screen, from the route and the player. Null on routes without a subject. */
  readonly screen = computed<AskContext | null>(() => {
    const { parts: p, query } = this.route.parts();
    if (!ROUTES.has(p[0])) return null;
    if (p[0] === 'board') return this.board(query);
    if (p[0] === 'stops') return this.stops(query);
    if (p[0] === 'threads') return this.threads(p[1], query);
    if (!p[1]) return null;
    const ctx: AskContext = { route: 'album', player: this.playing() };
    if (p[0] === 'album' && p[2]) {
      ctx.route = 'track'; ctx.album = p[1]; ctx.track = p[2];
      const t = parseFloat(query.get('t') ?? '');
      if (!Number.isNaN(t)) ctx.t = t;
    } else if (p[0] === 'album') { ctx.route = 'album'; ctx.album = p[1]; }
    return ctx;
  });

  /** The top pane that has a subject (not Ask, not an era): a concept, a thread, a stop's theory, an excerpt's or a pairing's album. */
  private pane(query: URLSearchParams): AskContext | null {
    const lib = this.data.lib(), player = this.playing();
    const top = [...parsePanes((query.get('p') || '').split(',').filter(Boolean))].reverse().find((x) => x.kind !== 'ask' && x.kind !== 'text');
    if (!top?.id) return null;
    if (top.kind === 'concept') return { route: 'concept', concept: top.id, player };
    if (top.kind === 'thread') return { route: 'thread', thread: top.id, player };
    if (top.kind === 'stop' || top.kind === 'theory') return { route: top.kind, stop: top.id, player };
    if (top.kind === 'excerpt') return { route: 'album', album: top.id.split(':')[0], player };
    if (top.kind === 'pair') { const x = lib?.pairings.find((q) => q.id === top.id); return x?.a ? { route: 'album', album: x.a.album, player } : null; }
    return null;
  }

  /** The page's subject: the top pane with one, else the block in view. Nothing at the head. */
  private stops(query: URLSearchParams): AskContext | null {
    const pane = this.pane(query);
    if (pane) return pane;
    const stop = this.page.current();
    return stop ? { route: 'stop', stop, player: this.playing() } : null;
  }

  /** The Threads tab's subject: the top pane with one, else the open thread. Nothing on the bare list. */
  private threads(id: string | undefined, query: URLSearchParams): AskContext | null {
    const pane = this.pane(query);
    if (pane) return pane;
    return id ? { route: 'thread', thread: id, player: this.playing() } : null;
  }

  /** The board's subject: the top pane with one, else the focused node: a track, a classic's stop, an album. */
  private board(query: URLSearchParams): AskContext | null {
    const pane = this.pane(query);
    if (pane) return pane;
    const lib = this.data.lib(), player = this.playing();
    const { record, track } = splitAt(query.get('at'));
    if (!record || !lib) return null;
    const album = lib.albums.find((a) => a.record === record);
    if (album && track && album.tracks.some((t) => t.id === track)) return { route: 'track', album: album.id, track, player };
    if (this.data.tl()?.records.find((r) => r.id === record)?.role === 'classic') return { route: 'stop', stop: record, player };
    return album ? { route: 'album', album: album.id, player } : null;
  }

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
