// Trane: annotated listening. Vanilla ES modules, hash routing, no build step.

import { app, esc } from "./util.js";
import { loadLibrary } from "./data.js";
import { openConcept, closeSheet } from "./concepts.js";
import { homeView } from "./views/home.js";
import { albumView } from "./views/album.js";
import { trackView } from "./views/track.js";
import { pairView } from "./views/pair.js";
import { restore } from "./player.js";
import "./bar.js";

let cleanup = null;

app.addEventListener("click", (e) => {
  const c = e.target.closest("[data-concept]");
  if (c) { e.preventDefault(); openConcept(c.dataset.concept); }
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
    homeView();
  } catch (err) {
    app.innerHTML = `<div class="wrap loading">Something went wrong: ${esc(err.message)}</div>`;
  }
}
window.addEventListener("hashchange", route);
app.innerHTML = '<div class="loading caps">Loading…</div>';
route();
restore();
