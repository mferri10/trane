// A stop, as a placeholder until the stop screen is built: the classic and its cousin,
// their "why" lines, and doors to the annotated albums and the pairings they share.

import { app, esc } from "../util.js";
import { LIB, timeline } from "../data.js";
import { inline } from "../md.js";
import { gap } from "./timeline.js";

function card(r, label) {
  if (!r) return `<div class="stop-rec tl-none"><span>no cousin chosen yet</span></div>`;
  return `<div class="stop-rec${r.state === "not_owned" ? " off" : ""}">
    <img class="tl-cover" src="/api/cover/${r.id}" alt="">
    <div>
      <div class="by caps">${label} · <span class="num">${r.year}</span></div>
      <h2>${esc(r.title)}${r.heard ? ' <span class="tl-heard" title="Heard">●</span>' : ""}</h2>
      <div class="muted">${esc(r.artist)}</div>
      ${r.why ? `<p>${inline(r.why)}</p>` : ""}
      ${r.album ? `<a class="pill" href="#/album/${r.album}">Open the album</a>` : r.state === "not_owned" ? `<p class="muted">Not on the drive.</p>` : `<p class="muted">On the drive. Not annotated yet.</p>`}
    </div>
  </div>`;
}

export async function stopView(id) {
  const T = await timeline();
  const c = T.records.find((r) => r.id === id && r.role === "classic");
  if (!c) throw new Error(`no stop ${id}`);
  const cousin = T.records.find((r) => r.id === c.cousin) || null;
  document.title = `${c.title} · Trane`;
  const albums = [c.album, cousin?.album].filter(Boolean);
  const pairs = LIB.pairings.filter((p) => albums.includes(p.a?.album) || albums.includes(p.b?.album));
  app.innerHTML = `<div class="wrap stop">
    <div class="topbar"><a class="back" href="#/">← Timeline</a></div>
    ${c.question ? `<p class="question">${inline(c.question)}</p>` : ""}
    ${card(c, "Classic")}
    ${card(cousin, cousin ? `Avant cousin · ${gap(cousin.year - c.year)}` : "Avant cousin")}
    ${pairs.length ? `<div class="h2">Pairings</div><ul class="tl-links">${pairs.map((p) => `<li><a href="#/pair/${p.id}">${esc(p.title)}</a></li>`).join("")}</ul>` : ""}
    <div style="height:64px"></div>
  </div>`;
}
