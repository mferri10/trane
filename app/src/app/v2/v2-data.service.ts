// The v2 bundle (`/content/v2/*.json`), cached for the app's life. The manifest gives the bundle's version first, so
// every other file is asked with `?v=` and comes from the browser's cache on a warm load.

import { Injectable, inject, signal } from '@angular/core';
import { DataService } from '../core/data.service';
import { getJSON } from '../core/util';
import type { Album } from '../core/types';
import type { V2About, V2Claims, V2Connections, V2Cover, V2Eras, V2Map, V2PathFile, V2PathLine, V2Player, V2Record, V2RecordLine, V2Search, V2Strips, V2TagFile, V2TagLine } from './types';

const ROOT = '/content/v2/';

@Injectable({ providedIn: 'root' })
export class V2DataService {
  private readonly data = inject(DataService);
  private readonly cache = new Map<string, Promise<unknown>>();
  private v: Promise<string> | null = null;
  /** It moves when the bundle moved under the app (an ingest ended): a screen that reads it loads its files again. */
  readonly epoch = signal(0);

  /** The bundle's version; empty when the manifest does not answer (the files are then revalidated on each read). */
  private version(): Promise<string> {
    return (this.v ??= fetch(`${ROOT}manifest.json`, { cache: 'no-cache' })
      .then((r) => (r.ok ? r.json() : null)).then((m: { version?: string } | null) => m?.version || '').catch(() => ''));
  }

  private get<T>(path: string): Promise<T> {
    let p = this.cache.get(path) as Promise<T> | undefined;
    if (!p) {
      p = this.version().then((v) => getJSON<T>(`${ROOT}${path}${v ? `?v=${v}` : ''}`));
      p.catch(() => this.cache.delete(path));
      this.cache.set(path, p);
    }
    return p;
  }

  private covers(id: string, c: V2Cover | null): void {
    if (c) this.data.addCovers({ [id]: { '160': ROOT + c['160'], '320': ROOT + c['320'], '640': ROOT + c['640'] } });
  }

  /** Read the manifest again. When the bundle has a new version, drop every cached file and move `epoch`
   * (trane-a98: after an ingest the new record and the new map show with no reload). */
  async refresh(): Promise<boolean> {
    const before = await this.version();
    this.v = null;
    const now = await this.version();
    if (!now || now === before) return false;
    this.cache.clear();
    this.epoch.update((n) => n + 1);
    return true;
  }

  /** The map: a place per record and the lines between them. */
  map(): Promise<V2Map> { return this.get<V2Map>('map.json'); }

  /** What the search box reads: the people and the tags of each record. */
  searchIndex(): Promise<V2Search> { return this.get<V2Search>('search.json'); }

  /** Every record, one line each, by first session date. */
  async records(): Promise<V2RecordLine[]> {
    const list = (await this.get<{ records: V2RecordLine[] }>('records.json')).records;
    for (const r of list) this.covers(r.id, r.cover);
    return list;
  }

  async record(id: string): Promise<V2Record> {
    const r = await this.get<V2Record>(`record/${encodeURIComponent(id)}.json`);
    this.covers(r.record.id, r.cover);
    return r;
  }

  /** The stems of every track of a record, for the light strips (trane-a110). */
  strips(id: string): Promise<V2Strips> { return this.get<V2Strips>(`strips/${encodeURIComponent(id)}.json`); }

  connections(id: string): Promise<V2Connections> {
    return this.get<V2Connections>(`connections/${encodeURIComponent(id)}.json`);
  }

  /** Every tag, one line each: the glossary (trane-a112). */
  async tags(): Promise<V2TagLine[]> { return (await this.get<{ tags: V2TagLine[] }>('tags.json')).tags; }

  /** The people of the Players page, the most records first (trane-a112). */
  async people(): Promise<V2Player[]> { return (await this.get<{ people: V2Player[] }>('people.json')).people; }

  /** A tag by its id, `<type>:<slug>`. */
  tag(id: string): Promise<V2TagFile> {
    const i = id.indexOf(':');
    return this.get<V2TagFile>(`tag/${encodeURIComponent(id.slice(0, i))}/${encodeURIComponent(id.slice(i + 1))}.json`);
  }

  /** Every claim of the literature about a tag (trane-a107); the tag's own file holds the first ones. */
  claims(id: string): Promise<V2Claims> {
    const i = id.indexOf(':');
    return this.get<V2Claims>(`claims/${encodeURIComponent(id.slice(0, i))}/${encodeURIComponent(id.slice(i + 1))}.json`);
  }

  /** The paths, the one that changed last first (trane-a99). An older bundle has no such file: no path. */
  async paths(): Promise<V2PathLine[]> {
    return (await this.get<{ paths: V2PathLine[] }>('paths.json').catch(() => ({ paths: [] }))).paths;
  }

  /** The eras, the home of each record and the texts (trane-a122). A bundle from before them has no such file: null. */
  async eras(): Promise<V2Eras | null> {
    const e = await this.get<V2Eras>('eras.json').catch(() => null);
    return e?.eras.length ? e : null;
  }

  /** What the About page reads (trane-a114). A bundle from before it has no such file: null. */
  about(): Promise<V2About | null> { return this.get<V2About>('about.json').catch(() => null); }

  path(id: string): Promise<V2PathFile> { return this.get<V2PathFile>(`path/${encodeURIComponent(id)}.json`); }

  /** A record as the player's album: every track of the record, by its slug. It has no form, no sections, no legacy
   * notes: the click and the section strip are legacy scaffolds. */
  async asAlbum(id: string): Promise<Album> {
    const r = await this.record(id);
    return {
      id: r.record.id, title: r.record.title, artist: r.record.artist, year: r.record.year ?? 0, record: r.record.id,
      recorded: r.record.recorded ?? undefined,
      tracks: r.tracks.map((t) => ({ id: t.slug, title: t.title, duration: t.duration ?? undefined, form: [], sections: [], notes: [] })),
    };
  }
}
