// The one player. It owns the only <audio> element, the Media Session, the click track
// and the now-playing state, as signals. Views ask it to play; they never create their own Audio.

import { Injectable, computed, inject, signal } from '@angular/core';
import { DataService } from './data.service';
import { V2DataService } from '../v2/v2-data.service';
import { GRID_KINDS, gridPos, spanAt, spanBars, type GridSpan } from './viz';
import { key, store, upperBound } from './util';
import type { Album, Span, Track } from './types';

export interface Clip { key: string; start: number; end: number; label: string }

/** A request to play: a track, from `at` or from the clip's start. `queue` holds clips still to play after. */
export interface PlayReq {
  album: string;
  track: string;
  at?: number | null;
  clip?: Clip | null;
  queue?: PlayReq[];
  from?: string | null;
  /** A track of the new version (trane-a97): `album` is the record's id and `track` the track's slug. The player then
   * reads the record from the v2 bundle: every track of the record, also one that legacy never annotated. */
  v2?: boolean;
  /** The run this request is a step of (trane-a111). Any other request ends the run. */
  run?: Run | null;
}

/** An ordered list of steps that the player holds while it plays them (trane-a111: a path). A step is a clip or a
 * whole track. After a step the next one starts, also after a whole track: a run never goes on into the album. */
export interface Run {
  /** `path:<path>`, or `era:<era>:<n>` for "Hear it" of a dispute (trane-a122). */
  key: string;
  /** What the bar calls it: "Path" when absent. */
  what?: string;
  label: string;
  /** Where the bar leads back to. */
  href: string;
  items: PlayReq[];
  at: number;
}

interface Grid { spans: Span[]; grids: GridSpan[]; beats: number[]; downbeats: number[]; meter: number | null }

const src = (albumId: string, trackId: string) => `/audio/${albumId}/${trackId}`;

@Injectable({ providedIn: 'root' })
export class PlayerService {
  private readonly data = inject(DataService);
  private readonly v2data = inject(V2DataService);
  private readonly audio = new Audio();

  readonly album = signal<string | null>(null);
  readonly track = signal<string | null>(null);
  readonly a = signal<Album | null>(null);
  readonly t = signal<Track | null>(null);
  readonly clip = signal<Clip | null>(null);
  /** The run that plays, and its step. Null when a single clip, a chain or a track plays. */
  readonly run = signal<Run | null>(null);
  /** True when the loaded track was asked for as a track of the new version: the bar then leads back to its record page. */
  readonly v2 = signal(false);
  /** "<album>/<track>" when the player moved on from that track by itself or by a track button, so the
   * track view of that track can follow. Any other load clears it. */
  readonly from = signal<string | null>(null);
  readonly time = signal(0);
  readonly duration = signal(0);
  readonly paused = signal(true);
  readonly clickOn = signal(store.get('trane-click') === '1');
  readonly loaded = computed(() => (this.album() && this.track() ? key(this.album()!, this.track()!) : null));

  private queue: PlayReq[] = [];
  private positions: Record<string, number> = {};
  private lastSave = 0;
  private grid: Grid | null = null;
  private lastPos: string | null = null;
  private audioCtx: AudioContext | null = null;
  /** The play requests that still load their track or seek to their start. */
  private loads = 0;
  /** The full track whose start went to the server (trane-a95). Its stop goes when it ends, when another track or a
   * clip loads, or when the page goes away. A clip never reports. */
  private reported: { album: string; track: string; duration: number } | null = null;

  constructor() {
    const au = this.audio;
    au.preload = 'metadata';
    // In the document, so devtools and smokes can read it. No controls: nothing shows.
    au.hidden = true;
    document.body.appendChild(au);
    try { this.positions = JSON.parse(store.get('trane-pos') || '{}') || {}; } catch { /* fresh */ }
    au.addEventListener('play', () => { this.paused.set(false); this.setPlaybackState(); this.reportStart(); });
    au.addEventListener('pause', () => { this.savePos(true); this.paused.set(true); this.setPlaybackState(); });
    au.addEventListener('timeupdate', () => { this.savePos(false); if (au.paused) this.time.set(au.currentTime); });
    au.addEventListener('seeking', () => { this.lastPos = null; this.time.set(au.currentTime); });
    au.addEventListener('loadedmetadata', () => this.duration.set(au.duration || this.t()?.duration || 0));
    au.addEventListener('durationchange', () => this.duration.set(au.duration || this.t()?.duration || 0));
    au.addEventListener('ended', () => { this.savePos(true); this.reportStop(au.duration || au.currentTime); this.next(); });
    window.addEventListener('pagehide', () => this.reportStop());
    // Jellyfin's session wants a progress report now and then while a track plays, as its own clients send.
    setInterval(() => {
      const r = this.reported;
      if (r && !this.audio.paused) this.report('progress', r.album, r.track, this.audio.currentTime, this.audio.duration || r.duration);
    }, 60_000);
    requestAnimationFrame(this.frame);
    if ('mediaSession' in navigator) {
      navigator.mediaSession.setActionHandler('play', () => this.play());
      navigator.mediaSession.setActionHandler('pause', () => this.pause());
      // The lock screen moves by track, through the album; by step while a run plays.
      navigator.mediaSession.setActionHandler('previoustrack', () => this.skip(-1));
      navigator.mediaSession.setActionHandler('nexttrack', () => this.skip(1));
      try { navigator.mediaSession.setActionHandler('seekto', (d) => this.seek(d.seekTime ?? 0)); } catch { /* unsupported */ }
    }
  }

  isLoaded(albumId: string, trackId: string): boolean { return this.album() === albumId && this.track() === trackId; }

  /* ---------------- resume ---------------- */

  private savePos(force: boolean): void {
    const albumId = this.album(), trackId = this.track();
    if (!trackId || !albumId || (!force && Date.now() - this.lastSave < 2000)) return;
    this.lastSave = Date.now();
    const d = this.audio.duration || this.t()?.duration || 0;
    const t = this.audio.currentTime;
    this.positions[key(albumId, trackId)] = d && t > d - 5 ? 0 : Math.round(t * 10) / 10;
    store.set('trane-pos', JSON.stringify(this.positions));
    store.set('trane-last', key(albumId, trackId));
  }

  /** Last saved position of a track, in seconds. 0 when none. */
  savedPos(albumId: string, trackId: string): number { return this.positions[key(albumId, trackId)] || 0; }

  /* ---------------- play reports (trane-a95) ---------------- */

  // The server counts the play in Jellyfin for a user mapped to a Jellyfin user, and ignores the rest. keepalive lets
  // the stop leave with a closing page.
  private report(event: 'start' | 'progress' | 'stop', album: string, track: string, position: number, duration: number): void {
    void fetch('/api/play', {
      method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ album, track, event, position: Math.round(position * 10) / 10, duration: Math.round(duration * 10) / 10 }),
    }).catch(() => { /* offline: this play does not count */ });
  }

  private reportStart(): void {
    const albumId = this.album(), trackId = this.track();
    if (!albumId || !trackId || this.clip()) return;
    if (this.reported?.album === albumId && this.reported.track === trackId) return;
    this.reportStop();
    const duration = this.audio.duration || this.t()?.duration || 0;
    this.reported = { album: albumId, track: trackId, duration };
    this.report('start', albumId, trackId, this.audio.currentTime, duration);
  }

  private reportStop(position?: number): void {
    const r = this.reported;
    if (!r) return;
    this.reported = null;
    this.report('stop', r.album, r.track, position ?? this.audio.currentTime, this.audio.duration || r.duration);
  }

  /* ---------------- click track ---------------- */

  blip(accent: boolean): void {
    this.audioCtx ??= new AudioContext();
    const c = this.audioCtx, o = c.createOscillator(), g = c.createGain(), t = c.currentTime;
    o.frequency.value = accent ? 1760 : 1175;
    g.gain.setValueAtTime(accent ? 0.35 : 0.12, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.06);
    o.connect(g).connect(c.destination);
    o.start(t);
    o.stop(t + 0.07);
  }

  setClick(on: boolean): void {
    this.clickOn.set(on);
    store.set('trane-click', on ? '1' : '0');
    if (on) this.blip(true);
  }

  /** Recompute bar starts after Edit mode moves a span's anchor or beats per bar. The spans are the album's
   * own objects, so the edit is already in them. */
  regrid(): void {
    if (this.grid) this.grid.grids = spanBars(this.grid.spans, this.grid.beats, this.grid.downbeats, this.grid.meter);
    this.lastPos = null;
  }

  private async loadGrid(albumId: string, trackId: string, t: Track): Promise<void> {
    this.grid = null;
    if (!t.form?.length) return;
    try {
      const an = await this.data.analysis(albumId, trackId);
      if (this.isLoaded(albumId, trackId)) {
        this.grid = { spans: t.form, grids: [], beats: an.beats, downbeats: an.downbeats ?? [], meter: an.meter ?? null };
        this.regrid();
      }
    } catch { /* no analysis: no click */ }
  }

  /** Where the click is at time t: "<span>:<bar>:<beat>" with an accent on bar 1, a plain beat in a break, or
   * null (before the form, free time, rubato). */
  private clickAt(t: number): { key: string; accent: boolean } | null {
    const grid = this.grid!;
    const s = spanAt(grid.spans, t);
    if (!s || t < s.start) return null;
    if (GRID_KINDS.includes(s.kind)) {
      const g = grid.grids.find((x) => x.span === s);
      const pos = g && gridPos(g.starts, s, t);
      return pos ? { key: `${s.id}:${pos.bar}:${pos.beat}`, accent: pos.beat === 0 } : null;
    }
    if (s.kind === 'break') return { key: `${s.id}:${upperBound(grid.beats, t)}`, accent: false };
    return null;
  }

  /* ---------------- loading and playing ---------------- */

  private async load(albumId: string, trackId: string, at: number | null, v2 = false): Promise<void> {
    const au = this.audio;
    const same = this.isLoaded(albumId, trackId) && au.src.endsWith(src(albumId, trackId));
    // The same audio asked for from the other version keeps playing; only what the player knows about it changes.
    if (!same || this.v2() !== v2) {
      const a = await (v2 ? this.v2data.asAlbum(albumId) : this.data.album(albumId));
      const t = a.tracks.find((x) => x.id === trackId);
      if (!t) return;
      if (!same) { this.reportStop(); this.savePos(true); }
      this.album.set(albumId); this.track.set(trackId); this.a.set(a); this.t.set(t); this.v2.set(v2);
      if (!same) {
        this.duration.set(t.duration || 0);
        au.src = src(albumId, trackId);
      }
      this.lastPos = null;
      void this.loadGrid(albumId, trackId, t);
      this.setMeta();
      store.set('trane-last', key(albumId, trackId));
      store.set('trane-last-v2', v2 ? '1' : '0');
    }
    if (at != null) {
      if (au.readyState >= 1) au.currentTime = at;
      else await new Promise<void>((res) => {
        au.addEventListener('loadedmetadata', () => { au.currentTime = at; res(); }, { once: true });
        au.addEventListener('error', () => res(), { once: true });
      });
      this.time.set(at);
    }
  }

  /**
   * Play a track. With no request, resume what is loaded.
   * A clip plays from its start and stops at its end. Without a clip, the full track plays.
   */
  async play(opts?: PlayReq): Promise<void> {
    if (opts?.album) {
      // A clip interrupts a full play, even of the same track.
      if (opts.clip) this.reportStop();
      this.from.set(opts.from || null);
      this.clip.set(opts.clip || null);
      this.queue = opts.queue || [];
      this.run.set(opts.run ?? null);
      this.loads++;
      try { await this.load(opts.album, opts.track, opts.at ?? opts.clip?.start ?? null, !!opts.v2); } finally { this.loads--; }
    }
    if (!this.track()) return;
    // The audio of a clip that gives way to its whole track plays on, with no `play` event: report the start here too.
    this.audio.play().then(() => this.reportStart(), () => { /* blocked autoplay */ });
  }

  /** Play clips one after another. */
  chain(items: PlayReq[]): Promise<void> {
    const [first, ...rest] = items;
    return this.play({ ...first, queue: rest });
  }

  /* ---------------- a run (trane-a111) ---------------- */

  /** Play step `at` of a run, and the steps after it. `over` changes this one step: another start, or no clip. */
  playRun(run: Omit<Run, 'at'>, at: number, over: Partial<PlayReq> = {}): void {
    const item = run.items[at];
    if (item) void this.play({ ...item, ...over, run: { ...run, at } });
  }

  /** Give the run that plays other items for the same steps (clips or whole tracks). To whole tracks: the music runs
   * on. To clips: the music goes to the clip, unless it is inside it. A paused player stays paused. */
  setRunItems(items: PlayReq[]): void {
    const r = this.run(), item = r && items[r.at];
    if (!r || !item) return;
    const next = { ...r, items };
    if (this.loads) { this.playRun(next, r.at); return; }
    this.run.set(next);
    const c = item.clip ?? null, t = this.audio.currentTime;
    if (c) {
      this.reportStop();
      if (t < c.start || t >= c.end) this.seek(c.start);
    }
    this.clip.set(c);
    if (!c && !this.audio.paused) this.reportStart();
  }

  hasStep(d: number): boolean { const r = this.run(); return !!r?.items[r.at + d]; }

  /** Next or previous: by step while a run plays, else by track. Back goes to the start of the step when more than
   * 3 s are over, as a track does. */
  skip(d: 1 | -1): void {
    const r = this.run();
    if (!r) { d > 0 ? this.nextTrack() : this.prevTrack(); return; }
    const from = this.clip()?.start ?? 0;
    if (d < 0 && (this.audio.currentTime > from + 3 || !this.hasStep(-1))) this.seek(from);
    else this.playRun(r, r.at + d);
  }

  pause(): void { this.audio.pause(); }
  toggle(): void { this.audio.paused ? void this.play() : this.pause(); }
  stop(): void { this.queue = []; this.audio.pause(); }

  /** Seek within the loaded track. The clip, if any, stays. */
  seek(t: number): void {
    if (!this.track()) return;
    const au = this.audio;
    au.currentTime = Math.max(0, Math.min((au.duration || Infinity) - 0.1, t));
    this.time.set(au.currentTime);
    this.lastPos = null;
  }

  /** Seek a track that may not be loaded: load it, keep play or pause as it was. */
  async cue(albumId: string, trackId: string, at: number, v2 = false): Promise<void> {
    const wasPlaying = !this.audio.paused;
    this.clip.set(null); this.queue = []; this.run.set(null); this.from.set(null);
    await this.load(albumId, trackId, at, v2);
    if (wasPlaying) this.audio.play().catch(() => { /* blocked */ });
  }

  // In a run: its next step, else stop. After a clip: the next queued clip, else stop. After a full track: the next
  // track of the album.
  private next(): void {
    const r = this.run();
    if (r) {
      if (this.hasStep(1)) this.playRun(r, r.at + 1);
      else { this.run.set(null); this.clip.set(null); this.audio.pause(); }
      return;
    }
    const n = this.queue.shift();
    if (n) void this.play({ ...n, queue: this.queue });
    else if (!this.clip() && this.neighbour(1)) this.step(1, true);
    else { this.clip.set(null); this.audio.pause(); }
  }

  /* ---------------- album flow ---------------- */

  private neighbour(d: number): Track | null {
    const ts = this.a()?.tracks || [];
    return ts[ts.findIndex((x) => x.id === this.track()) + d] || null;
  }

  // Load the track d places away in the album at 0:00. It plays when the player played (or when `go`).
  private step(d: number, go = false): void {
    const n = this.neighbour(d);
    if (!n) return;
    const playing = go || !this.audio.paused;
    const from = key(this.album()!, this.track()!);
    if (playing) void this.play({ album: this.album()!, track: n.id, at: 0, from, v2: this.v2() });
    else void this.cue(this.album()!, n.id, 0, this.v2()).then(() => this.from.set(from));
  }

  /** The next track of the album. */
  nextTrack(): void { this.step(1); }

  /** Back to 0:00 when more than 3 s in, else the previous track of the album. */
  prevTrack(): void {
    if (this.audio.currentTime > 3 || !this.neighbour(-1)) this.seek(0);
    else this.step(-1);
  }

  hasTrack(d: number): boolean { return !!this.neighbour(d); }

  /* ---------------- per-frame: time, clip end and click ---------------- */

  private readonly frame = (): void => {
    const au = this.audio;
    if (!au.paused) {
      const t = au.currentTime;
      this.time.set(t);
      const clip = this.clip();
      // While a request loads, the audio still plays the old place: it says nothing about the end of the new clip
      // (trane-a99: a tap on an earlier clip of a path jumped over it).
      if (clip && !this.loads && t >= clip.end) this.next();
      if (this.grid) {
        const c = this.clickAt(t);
        const k = c ? c.key : 'idle';
        if (k !== this.lastPos) {
          if (this.clickOn() && c && this.lastPos && this.lastPos !== 'idle') this.blip(c.accent);
          this.lastPos = k;
        }
      }
    }
    requestAnimationFrame(this.frame);
  };

  /* ---------------- Media Session ---------------- */

  private setMeta(): void {
    const a = this.a(), t = this.t();
    if (!('mediaSession' in navigator) || !a || !t) return;
    const artwork = a.record ? [{ src: this.data.coverUrl(a.record, '640'), sizes: '640x640' }] : [];
    navigator.mediaSession.metadata = new MediaMetadata({ title: t.title, artist: a.artist, album: a.title, artwork });
  }

  private setPlaybackState(): void {
    if ('mediaSession' in navigator) navigator.mediaSession.playbackState = this.audio.paused ? 'paused' : 'playing';
  }

  /* ---------------- restore after reload ---------------- */

  /** Load the last track at its saved position, paused. Browsers block autoplay. */
  async restore(): Promise<void> {
    const last = store.get('trane-last');
    if (!last || this.track()) return;
    const [albumId, trackId] = last.split('/');
    const v2 = store.get('trane-last-v2') === '1';
    try {
      const a = await (v2 ? this.v2data.asAlbum(albumId) : this.data.album(albumId));
      if (!a.tracks.some((x) => x.id === trackId)) return;
      await this.load(albumId, trackId, this.savedPos(albumId, trackId), v2);
    } catch { /* the track is gone */ }
  }
}
