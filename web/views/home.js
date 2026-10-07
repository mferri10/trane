import { app, esc } from "../util.js";
import { LIB } from "../data.js";
import { inline } from "../md.js";
import { chipsHTML } from "../concepts.js";

export function homeView() {
  document.title = "Trane";
  const main = LIB.albums.filter((a) => !a.companion);
  const comp = LIB.albums.filter((a) => a.companion);
  app.innerHTML = `<div class="wrap">
    <div class="mast"><h1>Tra<span>ne</span></h1>
      <p>Listening backwards from free jazz: the forms, grooves and habits the avant-garde was built on, and broke.</p></div>
    <div class="h2">Albums</div>
    <div class="cards">${main.map((a) => `
      <a class="card album-card" href="#/album/${a.id}">
        <div class="sleeve"><small>${esc(a.artist)}</small>${esc(a.title)}</div>
        <div><div class="by">${esc(a.artist)} · ${a.year}</div><h3>${esc(a.title)}</h3><p>${esc(a.blurb || "")}</p></div>
      </a>`).join("")}
      <div class="card muted" style="box-shadow:none;background:none;border-style:dashed">
        <div class="by">Next up</div>
        <p style="margin-top:4px">Brilliant Corners · Jazz at Massey Hall · Never No Lament. Already on the drive, annotations still to write. <a href="/downloads">Records still to get →</a></p>
      </div>
    </div>
    <div class="h2">Pairings</div>
    <div class="cards">${LIB.pairings.map((p) => `
      <a class="card pair-card" href="#/pair/${p.id}">
        <div class="years">${esc(p.years)}</div><h3>${esc(p.title)}</h3><p>${inline(p.question)}</p>
      </a>`).join("")}</div>
    <div class="h2">Companions</div>
    <div class="cards">${comp.map((a) => `
      <a class="card album-card" href="#/album/${a.id}">
        <div class="sleeve alt"><small>${esc(a.artist)}</small>${esc(a.title)}</div>
        <div><div class="by">${esc(a.artist)} · ${a.year}</div><h3>${esc(a.title)}</h3><p>${esc(a.blurb || "")}</p></div>
      </a>`).join("")}</div>
    <div class="h2">Concepts</div>
    <div class="chips">${chipsHTML(LIB.concepts.map((c) => c.id))}</div>
    <p class="foot">Timings come from audio analysis and can be nudged in Edit mode. <a href="/downloads">Records to get</a>.</p>
  </div>`;
}
