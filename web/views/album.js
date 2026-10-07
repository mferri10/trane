import { app, esc } from "../util.js";
import { album } from "../data.js";
import { md } from "../md.js";

export async function albumView(id) {
  const a = await album(id);
  document.title = `${a.title} · Trane`;
  app.innerHTML = `<div class="wrap">
    <div class="topbar"><a class="back" href="#/">← Trane</a></div>
    <div class="album-head">
      <div class="by">${esc(a.artist)} · ${a.year}</div>
      <h1>${esc(a.title)}</h1>
      ${a.recorded ? `<div class="rec">${esc(a.recorded)}</div>` : ""}
      ${a.personnel ? `<ul class="personnel">${a.personnel.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}
      <div class="intro md">${md(a.intro)}</div>
    </div>
    <div class="h2">Tracks</div>
    <ul class="tracks">${a.tracks.map((t, i) => `
      <li><a href="#/album/${a.id}/${t.id}">
        <span class="n">${i + 1}</span><span class="t">${esc(t.title)}</span>
        <span class="badges">${t.form ? `<span class="badge">${esc(t.form.name)}</span>` : ""}<span class="badge">${t.notes.length} notes</span></span>
        <span class="s">${esc(t.summary || "")}</span>
      </a></li>`).join("")}</ul>
    <div style="height:64px"></div>
  </div>`;
}
