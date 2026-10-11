// The one player. It owns the only <audio> element, the Media Session, the click track
// and the now-playing state. Views ask it to play; they never create their own Audio.

import { store, upperBound } from "./util.js";
import { album, analysis } from "./data.js";
import { GRID_KINDS, spanAt, spanBars, gridPos } from "./viz.js";

const audio = new Audio();
audio.preload = "metadata";

// Now playing. clip: {key, start, end, label} or null. queue: clips still to play after this one.
// from: "<album>/<track>" when the player moved on from that track by itself or by a track button, so the
// track view of that track can follow. Any other load clears it.
const state = { album: null, track: null, a: null, t: null, clip: null, queue: [], from: null };
const subs = new Set();
const emit = () => subs.forEach((fn) => fn(state));

const key = (albumId, trackId) => `${albumId}/${trackId}`;
const src = (albumId, trackId) => `/audio/${albumId}/${trackId}`;

/* ---------------- resume ---------------- */

let positions = {};
try { positions = JSON.parse(store.get("trane-pos") || "{}") || {}; } catch {}
let lastSave = 0;
function savePos(force) {
  if (!state.track || (!force && Date.now() - lastSave < 2000)) return;
  lastSave = Date.now();
  const d = audio.duration || state.t?.duration || 0;
  const t = audio.currentTime;
  positions[key(state.album, state.track)] = d && t > d - 5 ? 0 : Math.round(t * 10) / 10;
  store.set("trane-pos", JSON.stringify(positions));
  store.set("trane-last", key(state.album, state.track));
}

/** Last saved position of a track, in seconds. 0 when none. */
export const savedPos = (albumId, trackId) => positions[key(albumId, trackId)] || 0;

/* ---------------- click track ---------------- */

let audioCtx = null;
export function blip(accent) {
  audioCtx ??= new (window.AudioContext || window.webkitAudioContext)();
  const o = audioCtx.createOscillator(), g = audioCtx.createGain(), t = audioCtx.currentTime;
  o.frequency.value = accent ? 1760 : 1175;
  g.gain.setValueAtTime(accent ? 0.35 : 0.12, t);
  g.gain.exponentialRampToValueAtTime(0.0001, t + 0.06);
  o.connect(g).connect(audioCtx.destination); o.start(t); o.stop(t + 0.07);
}

let clickOn = store.get("trane-click") === "1";
let grid = null; // {spans, grids, beats, downbeats, meter} for the loaded track, or null
let lastPos = null;

export const click = {
  get on() { return clickOn; },
  set(on) { clickOn = on; store.set("trane-click", on ? "1" : "0"); if (on) blip(true); },
};

/** Recompute bar starts after Edit mode moves a span's anchor or beats per bar. The spans are the album's
 * own objects, so the edit is already in them. */
export function regrid() {
  if (grid) grid.grids = spanBars(grid.spans, grid.beats, grid.downbeats, grid.meter);
  lastPos = null;
}

async function loadGrid(albumId, trackId, t) {
  grid = null;
  if (!t?.form?.length) return;
  try {
    const an = await analysis(albumId, trackId);
    if (state.album === albumId && state.track === trackId) {
      grid = { spans: t.form, beats: an.beats, downbeats: an.downbeats ?? [], meter: an.meter };
      regrid();
    }
  } catch {}
}

/** Where the click is at time t: "<span>:<bar>:<beat>" with an accent on bar 1, a plain beat in a break, or
 * null (before the form, free time, rubato). */
function clickAt(t) {
  const s = spanAt(grid.spans, t);
  if (!s || t < s.start) return null;
  if (GRID_KINDS.includes(s.kind)) {
    const g = grid.grids.find((x) => x.span === s);
    const pos = g && gridPos(g.starts, s, t);
    return pos && { key: `${s.id}:${pos.bar}:${pos.beat}`, accent: pos.beat === 0 };
  }
  if (s.kind === "break") return { key: `${s.id}:${upperBound(grid.beats, t)}`, accent: false };
  return null;
}

/* ---------------- loading and playing ---------------- */

async function load(albumId, trackId, at) {
  const same = state.album === albumId && state.track === trackId && audio.src.endsWith(src(albumId, trackId));
  if (!same) {
    savePos(true);
    const a = await album(albumId);
    const t = a.tracks.find((x) => x.id === trackId);
    Object.assign(state, { album: albumId, track: trackId, a, t });
    audio.src = src(albumId, trackId);
    lastPos = null;
    loadGrid(albumId, trackId, t);
    setMeta();
    store.set("trane-last", key(albumId, trackId));
  }
  if (at != null) {
    if (audio.readyState >= 1) audio.currentTime = at;
    else await new Promise((res) => {
      audio.addEventListener("loadedmetadata", () => { audio.currentTime = at; res(); }, { once: true });
      audio.addEventListener("error", res, { once: true });
    });
  }
}

/**
 * Play a track. opts: {album, track, at, clip}. With no album, resume what is loaded.
 * A clip ({key, start, end, label}) plays from start and stops at end. Without a clip, the full track plays.
 */
export async function play(opts = {}) {
  if (opts.album) {
    state.from = opts.from || null;
    state.clip = opts.clip || null;
    state.queue = opts.queue || [];
    await load(opts.album, opts.track, opts.at ?? opts.clip?.start ?? null);
  }
  if (!state.track) return;
  emit();
  audio.play().catch(() => {});
}

/** Play clips one after another: [{album, track, clip}, …]. */
export function chain(items) {
  const [first, ...rest] = items;
  return play({ ...first, queue: rest });
}

export function pause() { audio.pause(); }
export function toggle() { audio.paused ? play() : pause(); }
export function stop() { state.queue = []; audio.pause(); }

/** Seek within the loaded track. The clip, if any, stays. */
export function seek(t) {
  if (!state.track) return;
  audio.currentTime = Math.max(0, Math.min((audio.duration || Infinity) - 0.1, t));
  lastPos = null;
}

/** Seek a track that may not be loaded: load it, keep play or pause as it was. */
export async function cue(albumId, trackId, at) {
  const wasPlaying = !audio.paused;
  state.clip = null; state.queue = []; state.from = null;
  await load(albumId, trackId, at);
  emit();
  if (wasPlaying) audio.play().catch(() => {});
}

export const now = () => ({ ...state, time: audio.currentTime, duration: audio.duration || state.t?.duration || 0, paused: audio.paused });
export const isLoaded = (albumId, trackId) => state.album === albumId && state.track === trackId;
export function subscribe(fn) { subs.add(fn); return () => subs.delete(fn); }

audio.addEventListener("play", () => { emit(); setPlaybackState(); });
audio.addEventListener("pause", () => { savePos(true); emit(); setPlaybackState(); });
audio.addEventListener("timeupdate", () => savePos(false));
audio.addEventListener("seeking", () => { lastPos = null; });
audio.addEventListener("ended", () => { savePos(true); markHeard(); next(); });

// The trace: a full track that plays to its end marks the track and its record as heard. A clip never does.
function markHeard() {
  if (state.clip || !state.track) return;
  fetch(`/api/heard/${state.album}/${state.track}`, { method: "POST" }).catch(() => {});
}

// After a clip: the next queued clip, else stop. After a full track: the next track of the album.
function next() {
  const n = state.queue.shift();
  if (n) play({ ...n, queue: state.queue });
  else if (!state.clip && neighbour(1)) step(1, true);
  else { state.clip = null; audio.pause(); emit(); }
}

/* ---------------- album flow ---------------- */

const neighbour = (d) => { const ts = state.a?.tracks || []; return ts[ts.findIndex((x) => x.id === state.track) + d] || null; };

// Load the track d places away in the album at 0:00. It plays when the player played (or when `go`).
function step(d, go) {
  const n = neighbour(d);
  if (!n) return;
  const playing = go || !audio.paused;
  const from = key(state.album, state.track);
  if (playing) return play({ album: state.album, track: n.id, at: 0, from });
  return cue(state.album, n.id, 0).then(() => { state.from = from; emit(); });
}

/** The next track of the album. */
export function nextTrack() { step(1); }
/** Back to 0:00 when more than 3 s in, else the previous track of the album. */
export function prevTrack() {
  if (audio.currentTime > 3 || !neighbour(-1)) { seek(0); emit(); }
  else step(-1);
}
export const hasTrack = (d) => !!neighbour(d);

/* ---------------- per-frame: clip end and click ---------------- */

function frame() {
  if (!audio.paused) {
    const t = audio.currentTime;
    if (state.clip && t >= state.clip.end) next();
    if (grid) {
      const c = clickAt(t);
      const k = c ? c.key : "idle";
      if (k !== lastPos) {
        if (clickOn && c && lastPos && lastPos !== "idle") blip(c.accent);
        lastPos = k;
      }
    }
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);

/* ---------------- Media Session ---------------- */

function setMeta() {
  if (!("mediaSession" in navigator) || !state.t) return;
  const artwork = state.a.record ? [{ src: `/api/cover/${state.a.record}`, sizes: "500x500" }] : [];
  navigator.mediaSession.metadata = new MediaMetadata({ title: state.t.title, artist: state.a.artist, album: state.a.title, artwork });
}
function setPlaybackState() {
  if ("mediaSession" in navigator) navigator.mediaSession.playbackState = audio.paused ? "paused" : "playing";
}
if ("mediaSession" in navigator) {
  navigator.mediaSession.setActionHandler("play", () => play());
  navigator.mediaSession.setActionHandler("pause", () => pause());
  // The lock screen moves by track, through the album.
  navigator.mediaSession.setActionHandler("previoustrack", () => prevTrack());
  navigator.mediaSession.setActionHandler("nexttrack", () => nextTrack());
  try {
    navigator.mediaSession.setActionHandler("seekto", (d) => seek(d.seekTime));
  } catch {}
}

/* ---------------- restore after reload ---------------- */

/** Load the last track at its saved position, paused. Browsers block autoplay. */
export async function restore() {
  const last = store.get("trane-last");
  if (!last || state.track) return;
  const [albumId, trackId] = last.split("/");
  try {
    const a = await album(albumId);
    if (!a.tracks.some((x) => x.id === trackId)) return;
    await load(albumId, trackId, savedPos(albumId, trackId));
    emit();
  } catch {}
}
