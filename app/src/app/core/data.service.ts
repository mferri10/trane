// The content bundle (`/content/*.json`) and the live API (analysis, evidence), cached for the app's life. Edit saves.

import { Injectable, signal } from '@angular/core';
import { contentUrl, getJSON, key, setBundleV } from './util';
import type { About, Album, Analysis, Concept, ConceptUses, CoverWidth, Evidence, Landing, Library, Stop, TextPane, Timeline } from './types';

@Injectable({ providedIn: 'root' })
export class DataService {
  /** The library, set once before the first route renders. */
  readonly lib = signal<Library | null>(null);

  private readonly albums = new Map<string, Promise<Album>>();
  private readonly stops = new Map<string, Promise<Stop>>();
  private readonly texts = new Map<string, Promise<TextPane>>();
  private readonly analyses = new Map<string, Promise<Analysis>>();
  private readonly evidences = new Map<string, Promise<Evidence | null>>();
  private readonly uses = new Map<string, Promise<ConceptUses>>();
  private readonly index = new Map<string, Promise<Timeline>>();
  private readonly landings = new Map<string, Promise<Landing>>();
  private readonly abouts = new Map<string, Promise<About>>();

  async loadLibrary(): Promise<Library> {
    if (!this.lib()) this.lib.set(await getJSON<Library>(contentUrl('library.json')));
    return this.lib()!;
  }

  /** The timeline once it is loaded, for the parts of the shell that read the page's place (Ask more, the pane links). */
  readonly tl = signal<Timeline | null>(null);

  /** The timeline: every record and era, one line each. */
  timeline(): Promise<Timeline> {
    return this.cached(this.index, 'timeline', async () => { const T = await getJSON<Timeline>(contentUrl('timeline.json')); this.tl.set(T); return T; });
  }

  /** One stop in full: the classic, its cousin, its further answers, the pairing, the albums' tracks, the sources. */
  stop(id: string): Promise<Stop> {
    return this.cached(this.stops, id, () => getJSON<Stop>(contentUrl(`stop/${id}.json`)));
  }

  album(id: string): Promise<Album> {
    return this.cached(this.albums, id, () => getJSON<Album>(contentUrl(`record/${id}.json`)));
  }

  /** The landing's text and the ids its pictures use. */
  landing(): Promise<Landing> {
    return this.cached(this.landings, 'landing', () => getJSON<Landing>(contentUrl('landing.json')));
  }

  /** The About tab's annotation part: the track its pictures use, the steps (trane-a84). */
  about(): Promise<About> {
    return this.cached(this.abouts, 'about', () => getJSON<About>(contentUrl('about.json')));
  }

  /** The intro or an era in full. */
  text(id: string): Promise<TextPane> {
    return this.cached(this.texts, id, () => getJSON<TextPane>(contentUrl(`text/${id}.json`)));
  }

  analysis(albumId: string, trackId: string): Promise<Analysis> {
    return this.cached(this.analyses, key(albumId, trackId), () => getJSON<Analysis>(`/api/analysis/${albumId}/${trackId}`));
  }

  /** Slim evidence (lanes, notes), or null when the track has none. */
  evidence(albumId: string, trackId: string): Promise<Evidence | null> {
    return this.cached(this.evidences, key(albumId, trackId), () =>
      getJSON<Evidence>(`/api/evidence/${albumId}/${trackId}`).catch(() => null));
  }

  /** A concept with every note and excerpt that names it. */
  conceptUses(id: string): Promise<ConceptUses> {
    return this.cached(this.uses, id, () => getJSON<ConceptUses>(contentUrl(`concept/${id}.json`)));
  }

  concept(id: string | null | undefined): Concept | null {
    return (id && this.lib()?.concepts.find((c) => c.id === id)) || null;
  }

  /** The covers of the records of the new version, as full URLs (trane-a97): a record that only the new version holds
   * has no cover in the legacy library. `V2DataService` fills it as it reads the v2 bundle. */
  private readonly v2covers = signal<Record<string, Record<CoverWidth, string>>>({});
  addCovers(m: Record<string, Record<CoverWidth, string>>): void {
    const have = this.v2covers();
    if (Object.keys(m).some((k) => !have[k])) this.v2covers.set({ ...have, ...m });
  }

  /** A record's cover at each width, as URLs: the legacy bundle's, else the v2 bundle's. */
  private coverOf(record: string): Record<CoverWidth, string> | null {
    const c = this.lib()?.covers?.[record];
    if (c) return { '160': `/content/${c['160']}`, '320': `/content/${c['320']}`, '640': `/content/${c['640']}` };
    return this.v2covers()[record] ?? null;
  }

  /** The bundle's cover at one width, or the live route when the record has no bundled cover yet. */
  coverUrl(record: string, width: CoverWidth = '320'): string {
    return this.coverOf(record)?.[width] ?? `/api/cover/${record}`;
  }

  /** The three widths as a `srcset`, or null without a bundled cover. */
  coverSet(record: string): string | null {
    const c = this.coverOf(record);
    return c ? Object.entries(c).map(([w, p]) => `${p} ${w}w`).join(', ') : null;
  }

  private readonly pending = new Map<string, ReturnType<typeof setTimeout>>();

  /** Save an Edit-mode change half a second after the last nudge. Resolves when the server has it. */
  saveEdit(albumId: string, trackId: string, itemId: string, fields: Record<string, number>): Promise<void> {
    clearTimeout(this.pending.get(itemId));
    return new Promise((resolve) => {
      this.pending.set(itemId, setTimeout(async () => {
        // The edit rebuilt the bundle: its new version keeps the next reads off the old cached files.
        await fetch(`/api/edit/${albumId}/${trackId}/${itemId}`, {
          method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(fields),
        }).then((r) => r.json()).then((j) => setBundleV(j?.v)).catch(() => null);
        this.albums.delete(albumId);
        this.stops.clear();
        resolve();
      }, 500));
    });
  }

  private cached<T>(map: Map<string, Promise<T>>, k: string, load: () => Promise<T>): Promise<T> {
    let p = map.get(k);
    if (!p) {
      p = load();
      p.catch(() => map.delete(k));
      map.set(k, p);
    }
    return p;
  }
}
