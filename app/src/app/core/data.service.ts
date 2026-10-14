// Library, album, analysis and evidence fetches, cached for the app's life. Edit saves.

import { Injectable, signal } from '@angular/core';
import { getJSON, key } from './util';
import type { Album, Analysis, Concept, ConceptUses, Evidence, Library, Timeline, Trace } from './types';

@Injectable({ providedIn: 'root' })
export class DataService {
  /** The library, set once before the first route renders. */
  readonly lib = signal<Library | null>(null);

  private readonly albums = new Map<string, Promise<Album>>();
  private readonly analyses = new Map<string, Promise<Analysis>>();
  private readonly evidences = new Map<string, Promise<Evidence | null>>();
  private readonly uses = new Map<string, Promise<ConceptUses>>();

  async loadLibrary(): Promise<Library> {
    if (!this.lib()) this.lib.set(await getJSON<Library>('/api/library'));
    return this.lib()!;
  }

  album(id: string): Promise<Album> {
    return this.cached(this.albums, id, () => getJSON<Album>(`/api/album/${id}`));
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
    return this.cached(this.uses, id, () => getJSON<ConceptUses>(`/api/concept/${id}`));
  }

  concept(id: string | null | undefined): Concept | null {
    return (id && this.lib()?.concepts.find((c) => c.id === id)) || null;
  }

  // Not cached: the trace changes while the app is open.
  timeline(): Promise<Timeline> { return getJSON<Timeline>('/api/timeline'); }

  /** What was heard: {records: {id: date}, tracks: {"<album>/<track>": date}}. Not cached either. */
  trace(): Promise<Trace> { return getJSON<Trace>('/api/trace').catch(() => ({ records: {}, tracks: {} })); }

  private readonly pending = new Map<string, ReturnType<typeof setTimeout>>();

  /** Save an Edit-mode change half a second after the last nudge. Resolves when the server has it. */
  saveEdit(albumId: string, trackId: string, itemId: string, fields: Record<string, number>): Promise<void> {
    clearTimeout(this.pending.get(itemId));
    return new Promise((resolve) => {
      this.pending.set(itemId, setTimeout(async () => {
        await fetch(`/api/edit/${albumId}/${trackId}/${itemId}`, {
          method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(fields),
        }).catch(() => null);
        this.albums.delete(albumId);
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
