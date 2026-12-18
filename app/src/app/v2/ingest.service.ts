// The ingest requests of the user and their jobs (trane-a98). A job runs at home, with no session present
// (`trane/v2/ingest/`). This service starts a request, lists the requests that run or ended in the last day
// (`GET /api/library/ingests`), and follows each open one over server-sent events (`…/ingest/<id>/events`), as Ask
// more follows a run. When a job ends well, the bundle has a new record: the data service reads it again.
// Only a user with a Jellyfin user has requests (`MarksService.library`); the routes answer 403 for any other.

import { Injectable, computed, inject, signal } from '@angular/core';
import { store } from '../core/util';
import { V2DataService } from './v2-data.service';
import type { IngestRequest } from './types';

const ENDED = ['done', 'failed', 'stopped'];
const HIDDEN = 'trane.ingest.hidden';

const read = (): number[] => {
  try { const v = JSON.parse(store.get(HIDDEN) || '[]'); return Array.isArray(v) ? v.filter((x) => typeof x === 'number') : []; } catch { return []; }
};

@Injectable({ providedIn: 'root' })
export class IngestService {
  private readonly v2 = inject(V2DataService);
  private readonly all = signal<IngestRequest[]>([]);
  private readonly hidden = signal<number[]>(read());
  /** The job lines to show, the newest first: every open request, and the ended ones the user did not take away. */
  readonly requests = computed(() => this.all().filter((r) => !this.hidden().includes(r.id)));
  /** The albums with a request that has not ended. */
  readonly busy = computed(() => new Set(this.all().filter((r) => !ENDED.includes(r.job?.status ?? '')).map((r) => r.album)));
  /** Home does not answer; the jobs go on there. */
  readonly away = signal(false);
  private readonly streams = new Map<number, EventSource>();
  private asked = false;

  /** Read the list once per load, and follow what is open. */
  load(): void {
    if (this.asked) return;
    this.asked = true;
    fetch('/api/library/ingests', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((j: { requests: IngestRequest[] }) => {
        this.all.set(j.requests ?? []);
        for (const r of j.requests ?? []) if (!ENDED.includes(r.job?.status ?? '')) this.watch(r.id);
      })
      .catch(() => { this.asked = false; });
  }

  /** Ask home to ingest a Jellyfin album. `seed`: the words that bring the record in; they may be empty. */
  async start(album: string, seed: string): Promise<void> {
    const res = await fetch('/api/library/ingest', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ album, seed }) });
    if (!res.ok) throw new Error(String(res.status));
    const r = (await res.json()) as IngestRequest;
    this.put({ ...r, job: null });
    this.watch(r.id);
  }

  /** A request with the last lines of its log. */
  async detail(id: number): Promise<IngestRequest | null> {
    try { const r = await fetch(`/api/library/ingest/${id}`, { cache: 'no-store' }); return r.ok ? ((await r.json()) as IngestRequest) : null; } catch { return null; }
  }

  /** Take the line of an ended request away. The browser remembers it. */
  dismiss(id: number): void {
    const next = [...this.hidden().filter((x) => x !== id), id].slice(-50);
    this.hidden.set(next);
    store.set(HIDDEN, JSON.stringify(next));
  }

  private put(r: IngestRequest): void {
    this.all.update((list) => (list.some((x) => x.id === r.id) ? list.map((x) => (x.id === r.id ? r : x)) : [r, ...list]));
  }

  private watch(id: number): void {
    if (this.streams.has(id) || typeof EventSource === 'undefined') return;
    const es = new EventSource(`/api/library/ingest/${id}/events`);
    this.streams.set(id, es);
    es.onmessage = (e) => {
      this.away.set(false);
      let r: IngestRequest;
      try { r = JSON.parse(e.data) as IngestRequest; } catch { return; }
      const before = this.all().find((x) => x.id === id)?.job?.status;
      this.put(r);
      // The bundle has the new record and the new map: read it again, once.
      if (r.job?.status === 'done' && before !== 'done') void this.v2.refresh();
    };
    es.addEventListener('away', () => this.away.set(true));
    es.addEventListener('end', () => { es.close(); this.streams.delete(id); });
    // A lost stream comes back by itself. A stream the server refused stays closed.
    es.onerror = () => { if (es.readyState === EventSource.CLOSED) this.streams.delete(id); };
  }
}
