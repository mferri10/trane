// Small shared helpers: time format, storage, search, icons, fetch.

export const fmt = (t: number | null | undefined): string => {
  const s = Math.max(0, t || 0);
  return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
};

export const esc = (s: unknown): string =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] as string);

export const store = {
  get(k: string): string | null {
    try { return localStorage.getItem(k); } catch { return null; }
  },
  set(k: string, v: string): void {
    try { localStorage.setItem(k, v); } catch { /* storage blocked */ }
  },
};

/** First index whose value is greater than x, in a sorted array. */
export function upperBound(arr: readonly number[], x: number): number {
  let lo = 0, hi = arr.length;
  while (lo < hi) {
    const m = (lo + hi) >> 1;
    if (arr[m] <= x) lo = m + 1; else hi = m;
  }
  return lo;
}

/** Index of the value nearest to x, in a sorted array. */
export function nearest(arr: readonly number[], x: number): number {
  const i = upperBound(arr, x);
  if (i === 0) return 0;
  if (i >= arr.length) return arr.length - 1;
  return x - arr[i - 1] < arr[i] - x ? i - 1 : i;
}

export const key = (albumId: string, trackId: string) => `${albumId}/${trackId}`;

// The bundle version the shell carries (trane/server.py `version`). A `/content/` URL with it is immutable: a warm
// load reads it from the cache with no round trip, and the shell's preloads use the same URL. An Edit moves it.
let bundleV = typeof document !== 'undefined' ? document.querySelector('meta[name="trane-v"]')?.getAttribute('content') ?? '' : '';
export const setBundleV = (v: string | null | undefined) => { if (v) bundleV = v; };
export const contentUrl = (path: string) => `/content/${path}${bundleV ? `?v=${bundleV}` : ''}`;

export async function getJSON<T>(u: string): Promise<T> {
  const r = await fetch(u);
  if (!r.ok) throw new Error(`${u}: ${r.status}`);
  return r.json() as Promise<T>;
}

/** Icon paths on a 24 × 24 grid. */
export const ICON: Record<string, string> = {
  play: 'M7 4.5v15l13-7.5z',
  pause: 'M6 4h4.5v16H6zM13.5 4H18v16h-4.5z',
  back: 'M11 6 5 12l6 6v-4.5c4 0 7 1 9 4.5-.5-5-3.5-9-9-9.5z',
  // previous / next note: a chevron; previous / next track: a skip mark
  prev: 'M15.5 4.5 8 12l7.5 7.5 1.6-1.6L11.2 12l5.9-5.9z',
  next: 'M8.5 4.5 16 12l-7.5 7.5-1.6-1.6 5.9-5.9-5.9-5.9z',
  prevTrack: 'M6 5h2v14H6zM20 5v14L9 12z',
  nextTrack: 'M16 5h2v14h-2zM4 5v14l11-7z',
};

export type IconName = keyof typeof ICON;

const SOURCE: Record<string, string> = { analysis: 'From the analysis', dataset: 'From a dataset', literature: 'From the literature' };

/** Where an item comes from, and whether it was checked. A literature note is a quote, verified in its source text. */
export function trustLine(x: { kind?: string; source?: string; checked?: boolean }): string {
  if (x.kind === 'literature') return 'From the literature · quote verified in the source text';
  const from = SOURCE[x.source || ''] || 'From the annotation';
  return x.checked === true ? `${from} · checked` : x.checked === false ? `${from} · not checked` : from;
}
