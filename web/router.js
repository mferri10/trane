// Trane: annotated listening. Vanilla ES modules, hash routing, no build step.

import { app, esc } from "./util.js";
import { loadLibrary } from "./data.js";
import { openConcept, closeSheet } from "./concepts.js";
import { timelineView } from "./views/timeline.js";
import { stopView } from "./views/stop.js";
import { theoryView } from "./views/theory.js";
import { albumView } from "./views/album.js";
import { trackView } from "./views/track.js";
import { pairView } from "./views/pair.js";
import { threadView } from "./views/thread.js";
import { conceptView } from "./views/concept.js";
import { restore, play } from "./player.js";
import "./bar.js";
import "./ask.js";

let cleanup = null;

app.addEventListener("click", (e) => {
  const c = e.target.closest("[data-concept]");
  if (c) { e.preventDefault(); openConcept(c.dataset.concept); }
  // A note marker or its back link scrolls in place. Its #hash would re-route.
  // A time link in a text plays its moment in place. The full track keeps playing after it.
  const at = e.target.closest("[data-play]");
  if (at) { const [album, track, t] = at.dataset.play.split("/"); play({ album, track, at: parseFloat(t) }); }
  const f = e.target.closest("[data-fn]");
  if (f) { e.preventDefault(); document.getElementById(f.dataset.fn)?.scrollIntoView({ behavior: "smooth", block: "center", inline: "nearest" }); }
});

async function route() {
  if (cleanup) { cleanup(); cleanup = null; }
  closeSheet();
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
  const parts = path.split("/").filter(Boolean);
  const startAt = query ? parseFloat(new URLSearchParams(query).get("t")) : null;
  try {
    await loadLibrary();
    window.scrollTo(0, 0);
    if (parts[0] === "album" && parts[2]) return (cleanup = (await trackView(parts[1], parts[2], startAt)) || null);
    if (parts[0] === "album") return await albumView(parts[1]);
    if (parts[0] === "pair") return (cleanup = (await pairView(parts[1])) || null);
    if (parts[0] === "thread") return (cleanup = (await threadView(parts[1])) || null);
    if (parts[0] === "concept") return await conceptView(parts[1]);
    if (parts[0] === "stop" && parts[2] === "theory") return await theoryView(parts[1]);
    if (parts[0] === "stop") return (cleanup = (await stopView(parts[1], query)) || null);
    cleanup = (await timelineView()) || null;
  } catch (err) {
    app.innerHTML = `<div class="wrap loading">Something went wrong: ${esc(err.message)}</div>`;
  }
}
window.addEventListener("hashchange", route);
app.innerHTML = '<div class="loading caps">Loading…</div>';
route();
restore();
