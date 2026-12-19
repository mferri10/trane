// The user's listened marks in one place (trane-a76): who is logged in and what they marked, from `GET /api/me`, once
// per load. A toggle shows at once and is sent to the server; the server's answer is the truth, and a failed write puts
// the mark back as it was. A mark is the user's own tap: nothing marks itself.

import { Injectable, computed, signal } from '@angular/core';
import type { MarkKind, Marks } from './types';

const EMPTY: Marks = { stop: {}, clip: {}, album: {}, record: {}, path: {} };

interface Me { auth: boolean; name: string | null; marks?: Marks; library?: boolean }

@Injectable({ providedIn: 'root' })
export class MarksService {
  private readonly me = signal<Me | null>(null);
  /** The marks; empty until `/api/me` answers. */
  readonly marks = computed<Marks>(() => ({ ...EMPTY, ...this.me()?.marks }));
  /** The logged-in name, or null when the login is off (the home service) or not known yet. */
  readonly loggedIn = computed(() => (this.me()?.auth ? this.me()!.name : null));
  /** The user has a Jellyfin user: the library search and the ingest are theirs (trane-a98). Today only Marco. */
  readonly library = computed(() => !!this.me()?.library);
  /** Whose marks these are; null when nobody can mark (no answer yet, or no user). */
  readonly user = computed(() => this.me()?.name ?? null);

  constructor() {
    fetch('/api/me', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).then((m: Me | null) => m && this.me.set(m)).catch(() => null);
  }

  has(kind: MarkKind, id: string | null | undefined): boolean { return !!id && !!this.marks()[kind][id]; }

  /** Set or take off a mark. */
  async toggle(kind: MarkKind, id: string): Promise<void> {
    const before = this.me();
    if (!before?.name) return;
    const on = !this.has(kind, id);
    const next = { ...before.marks || EMPTY, [kind]: { ...(before.marks || EMPTY)[kind] } };
    if (on) next[kind][id] = new Date().toISOString().slice(0, 10); else delete next[kind][id];
    this.me.set({ ...before, marks: next });
    try {
      const r = await fetch(`/api/mark/${kind}/${id.split('/').map(encodeURIComponent).join('/')}`, { method: on ? 'POST' : 'DELETE' });
      if (!r.ok) throw new Error(String(r.status));
      const j = (await r.json()) as { marks: Marks };
      this.me.update((m) => (m ? { ...m, marks: j.marks } : m));
    } catch {
      this.me.update((m) => (m ? { ...m, marks: before.marks } : m));
    }
  }
}
