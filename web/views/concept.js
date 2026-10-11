import { app, esc, fmt } from "../util.js";
import { LIB, concept, conceptUses } from "../data.js";
import { inline, md, gloss } from "../md.js";
import { hearHTML } from "../concepts.js";

/** A concept's own page: the definition, every moment that names it, its threads, pairings and literature. */
export async function conceptView(id) {
  const c = concept(id);
  if (!c) return void location.replace("#/");
  const { notes, excerpts } = await conceptUses(id);
  document.title = `${c.name} · Trane`;
  const threads = (LIB.threads || []).filter((t) => t.concept === id);
  const pairings = LIB.pairings.filter((p) => p.concept === id);
  const byAlbum = [];
  for (const n of notes) {
    const last = byAlbum[byAlbum.length - 1];
    if (last?.album === n.album) last.notes.push(n);
    else byAlbum.push({ album: n.album, head: n, notes: [n] });
  }

  app.innerHTML = `<div class="wrap concept-page">
    <div class="topbar"><a class="back" href="#/">← Trane</a></div>
    <div class="album-head">
      <div class="by">${c.tier === "term" ? "Term" : "Concept"}</div>
      <h1>${esc(c.name)}</h1>
      ${c.short ? `<p class="short">${inline(c.short)}</p>` : ""}
    </div>
    ${hearHTML(c)}
    ${c.body ? `<div class="md">${md(c.body, { skip: id })}</div>` : ""}
    ${c.listen ? `<div class="box"><div class="caps">Listen for</div><div>${gloss(inline(c.listen), id)}</div></div>` : ""}
    ${c.later ? `<div class="box"><div class="caps">Where it goes next</div><div>${gloss(inline(c.later), id)}</div></div>` : ""}
    ${threads.length ? `<div class="h2">Threads</div>
      <ul class="tl-links">${threads.map((t) => `<li><a href="#/thread/${t.id}">${esc(t.title)}</a> <span class="muted">${t.clips.length} clips</span></li>`).join("")}</ul>` : ""}
    ${pairings.length ? `<div class="h2">Pairings</div>
      <ul class="tl-links">${pairings.map((p) => `<li><a href="#/pair/${p.id}">${esc(p.title)}</a> <span class="muted num">${esc(p.years || "")}</span></li>`).join("")}</ul>` : ""}
    ${byAlbum.length ? `<div class="h2">In the music</div>
      ${byAlbum.map((g) => `<div class="uses">
        <a class="uses-album" href="#/album/${g.album}">${esc(g.head.albumTitle)}</a> <span class="muted">${esc(g.head.artist)} · ${g.head.year || ""}</span>
        <ul>${g.notes.map((n) => `<li>
          <button class="at-play" data-play="${n.album}/${n.track}/${n.t}">${esc(n.title)}<span class="at-t num">${fmt(n.t)}</span></button>
          <a class="at-open" href="#/album/${n.album}/${n.track}?t=${n.t}" aria-label="Open ${esc(n.trackTitle)} at ${fmt(n.t)}">${esc(n.trackTitle)} ↗</a>
        </li>`).join("")}</ul></div>`).join("")}` : ""}
    ${excerpts.length ? `<div class="h2">What was written</div>
      <ul class="written">${excerpts.map((e) => `<li>
        <div class="why">${inline(e.why)}</div>
        <blockquote class="md">${md(`“${e.quote}”`)}</blockquote>
        <div class="cite">${inline(e.cite)}${e.href ? ` · <a href="${esc(e.href)}" target="_blank" rel="noopener">Source ↗</a>` : ""}</div>
        <a class="at" href="#/album/${e.album}${e.track ? `/${e.track}${e.t != null ? `?t=${e.t}` : ""}` : ""}">${e.t != null ? `${fmt(e.t)} in ` : ""}${esc(e.trackTitle || e.albumTitle)} →</a>
      </li>`).join("")}</ul>` : ""}
    <div style="height:64px"></div>
  </div>`;
}
