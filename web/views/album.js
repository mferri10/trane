import { app, esc, fmt } from "../util.js";
import { LIB, album, trace } from "../data.js";
import { md, inline } from "../md.js";
import { chipsHTML } from "../concepts.js";

export async function albumView(id) {
  const [a, heard] = await Promise.all([album(id), trace()]);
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
    ${tracksHTML(a, heard)}
    ${aroundHTML(a)}
    ${writtenHTML(a)}
    <div style="height:64px"></div>
  </div>`;
}

/** Where else the album is heard: its stop, its pairings, the threads that pass through it. */
function aroundHTML(a) {
  const pairs = LIB.pairings.filter((p) => p.a?.album === a.id || p.b?.album === a.id);
  const threads = (LIB.threads || []).filter((t) => t.clips.some((c) => c.album === a.id));
  const items = [
    ...(a.stop ? [`<li><a href="#/stop/${a.stop}">The stop</a> <span class="muted">this record on the timeline</span></li>`] : []),
    ...pairs.map((p) => `<li><a href="#/pair/${p.id}">${esc(p.title)}</a> <span class="muted">pairing</span></li>`),
    ...threads.map((t) => `<li><a href="#/thread/${t.id}">${esc(t.title)}</a> <span class="muted">thread</span></li>`),
  ];
  return items.length ? `<div class="h2">Around this record</div><ul class="tl-links">${items.join("")}</ul>` : "";
}

/** A plain mark for a heard track. Nothing is counted. */
export const heardMark = (on) => (on ? ' <span class="tl-heard" title="Heard">●</span>' : "");

/** The annotated tracks of an album, each a link to its track view. `heard` is the trace. */
export function tracksHTML(a, heard) {
  return `<ul class="tracks">${a.tracks.map((t, i) => `
      <li><a href="#/album/${a.id}/${t.id}">
        <span class="n">${i + 1}</span><span class="t">${esc(t.title)}${heardMark(heard?.tracks?.[`${a.id}/${t.id}`])}</span>
        <span class="badges">${t.form[0]?.name ? `<span class="badge">${esc(t.form[0].name)}</span>` : ""}<span class="badge">${t.notes.length} notes</span></span>
        <span class="s">${esc(t.summary || "")}</span>
      </a></li>`).join("")}</ul>`;
}

/** "What was written": each excerpt with its why line, its citation, a link out, and its moment. */
export function writtenHTML(a, heading = "What was written") {
  const lit = a.literature || [];
  if (!lit.length) return "";
  const title = (id) => a.tracks.find((t) => t.id === id)?.title || id;
  return `<div class="h2">${esc(heading)}</div>
    <ul class="written">${lit.map((e) => `<li>
      <div class="why">${inline(e.why)}</div>
      <blockquote class="md">${md(`“${e.quote}”`)}</blockquote>
      <div class="cite">${inline(e.cite)}${e.href ? ` · <a href="${esc(e.href)}" target="_blank" rel="noopener">Source ↗</a>` : ""}</div>
      ${e.track ? `<a class="at" href="#/album/${a.id}/${e.track}${e.t != null ? `?t=${e.t}` : ""}">${e.t != null ? `${fmt(e.t)} in ` : ""}${esc(title(e.track))} →</a>` : ""}
      ${e.concepts.length ? `<div class="chips">${chipsHTML(e.concepts)}</div>` : ""}
    </li>`).join("")}</ul>`;
}
