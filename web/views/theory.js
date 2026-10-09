// The theory door of a stop: the essay on both records, its sources, and what was written
// about each album of the stop, the third record's too. The player keeps playing; the back link returns to the stop's branch.

import { app, esc } from "../util.js";
import { timeline, album } from "../data.js";
import { md } from "../md.js";
import { writtenHTML } from "./album.js";
import { refsHTML } from "./stop.js";

export async function theoryView(id) {
  const T = await timeline();
  const c = T.records.find((r) => r.id === id && r.role === "classic");
  if (!c) throw new Error(`no stop ${id}`);
  const cousin = T.records.find((r) => r.id === c.cousin) || null;
  document.title = `Theory · ${c.title} · Trane`;
  const others = c.others.map((x) => T.records.find((r) => r.id === x)).filter(Boolean);
  const albums = (await Promise.all([c, cousin, ...others].map((r) => (r?.album ? album(r.album).catch(() => null) : null)))).filter(Boolean);
  app.innerHTML = `<div class="wrap theory">
    <div class="topbar"><a class="back" href="#/stop/${c.id}?at=branch">← ${esc(c.title)}</a></div>
    <div class="by caps">Theory · ${esc(c.title)}${cousin ? ` and ${esc(cousin.title)}` : ""}</div>
    <h1>What was written</h1>
    ${c.essay ? `<div class="md essay">${md(c.essay)}</div>${refsHTML(c.essay_refs, T.sources, { open: true })}` : ""}
    ${albums.map((a) => writtenHTML(a, `What was written · ${a.title}`)).join("")}
    <div style="height:64px"></div>
  </div>`;
}
