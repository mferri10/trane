// Library, album and analysis fetches, cached for the page's life. Edit saves.

import { getJSON } from "./util.js";

export let LIB = null;
const ALBUMS = {};
const ANALYSIS = {};

export async function loadLibrary() { return (LIB ??= await getJSON("/api/library")); }
export async function album(id) { return (ALBUMS[id] ??= await getJSON(`/api/album/${id}`)); }
export async function analysis(a, t) { return (ANALYSIS[`${a}/${t}`] ??= await getJSON(`/api/analysis/${a}/${t}`)); }
const EVIDENCE = {};
/** Slim evidence (lanes, beats), or null when the track has none. */
export async function evidence(a, t) { return (EVIDENCE[`${a}/${t}`] ??= await getJSON(`/api/evidence/${a}/${t}`).catch(() => null)); }
// Not cached: the trace changes while the page is open.
export const timeline = () => getJSON("/api/timeline");
/** What was heard: {records: {id: date}, tracks: {"<album>/<track>": date}}. Not cached either. */
export const trace = () => getJSON("/api/trace").catch(() => ({ records: {}, tracks: {} }));
const USES = {};
/** A concept with every note and excerpt that names it. */
export async function conceptUses(id) { return (USES[id] ??= await getJSON(`/api/concept/${id}`)); }
export const concept = (id) => LIB.concepts.find((c) => c.id === id);

const pending = {};
export function saveEdit(albumId, trackId, itemId, fields, flash) {
  clearTimeout(pending[itemId]);
  pending[itemId] = setTimeout(async () => {
    await fetch(`/api/edit/${albumId}/${trackId}/${itemId}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(fields) });
    delete ALBUMS[albumId];
    if (flash) { flash.classList.add("on"); setTimeout(() => flash.classList.remove("on"), 1200); }
  }, 500);
}
