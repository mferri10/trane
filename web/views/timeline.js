// The timeline: the single entry. Classics on the top strand, each avant cousin under its classic.
// Two modes on one component: "strip" (a scroll-snap carousel, one stop per screen on a phone)
// and "map" (every cover on one screen, no text). It opens on the app's question, at the right end.

import { app, esc } from "../util.js";
import { LIB, timeline } from "../data.js";
import { inline, md } from "../md.js";

const KEY = "trane-tl"; // session storage: {mode, at, y}
const wide = () => matchMedia("(min-width: 900px) and (hover: hover)").matches;

function saved() {
  try { return JSON.parse(sessionStorage.getItem(KEY) || "null"); } catch { return null; }
}
function save(v) {
  try { sessionStorage.setItem(KEY, JSON.stringify(v)); } catch {}
}

export const gap = (n) => (n === 0 ? "same year" : n === 1 ? "1 year later" : n > 0 ? `${n} years later` : `${-n} years earlier`);
const eraYears = (e) => (e.to == null ? `${e.from} –` : e.from === e.to ? `${e.from}` : `${e.from} – ${e.to}`);
// The folder name the library matcher expects for a record that is not on disk yet.
const folderHint = (r) => [r.artist, r.year, r.title].map((s) => String(s).replace(/[^\p{L}\p{N}]+/gu, "_").replace(/^_|_$/g, "")).join("__");

/** Stops and eras in time order. An era sits before the first stop of its span. */
export function sequence(records, eras) {
  const byId = Object.fromEntries(records.map((r) => [r.id, r]));
  const stops = records.filter((r) => r.role === "classic").map((c) => ({ kind: "stop", year: c.year, classic: c, cousin: byId[c.cousin] || null }));
  const marks = eras.map((e) => ({ kind: "era", year: e.from, era: e }));
  return [...marks, ...stops].sort((a, b) => a.year - b.year || (a.kind === "era" ? -1 : 1));
}

// The classic's cover and title are the one real link to the stop. The cell itself is not an anchor:
// the canon text holds time links, and an <a> inside an <a> makes the parser split the cell into pieces.
function recordCard(r, side, classic) {
  if (!r) return `<div class="tl-rec tl-none"><span>no cousin chosen yet</span></div>`;
  const off = r.state === "not_owned";
  const annotated = r.state && !["owned", "not_owned"].includes(r.state);
  const when = side === "avant" ? `${r.year} · ${gap(r.year - classic.year)}` : `${r.year}`;
  const href = side === "classic" ? `#/stop/${classic.id}` : "";
  const link = (html) => (href ? `<a class="tl-open" href="${href}">${html}</a>` : html);
  return `<div class="tl-rec${off ? " off" : ""}" data-side="${side}">
    ${link(`<img class="tl-cover" src="/api/cover/${r.id}" alt="${esc(side === "classic" ? `${r.title}, ${r.year}` : "")}" loading="lazy" title="${esc(`${r.artist}, ${r.title} (${r.year})`)}">`)}
    <div class="tl-meta">
      <div class="tl-by">${esc(r.artist)}</div>
      <div class="tl-title">${link(esc(r.title))}${r.heard ? ' <span class="tl-heard" title="Heard">●</span>' : ""}</div>
      <div class="tl-when num">${when}${annotated ? ' · <span class="tl-ann">annotated</span>' : ""}</div>
      ${r.canon ? `<p class="tl-canon">${inline(r.canon)}</p>` : ""}
      ${off ? `<p class="tl-why">${inline(r.why)}</p><p class="tl-folder">Not on the drive. Folder: <code>${esc(folderHint(r))}</code></p>` : ""}
    </div>
  </div>`;
}

function stopCell(s) {
  const c = s.classic;
  return `<div class="tl-cell tl-stop" id="tl-${c.id}" data-at="${c.id}">
    ${recordCard(c, "classic", c)}
    <div class="tl-axis"><span class="num">${c.year}</span></div>
    ${recordCard(s.cousin, "avant", c)}
  </div>`;
}

function listHTML(items) {
  // Places, people and sources from eras.yaml: a string, or an object with a name and a link.
  return `<ul>${items.map((x) => {
    if (typeof x === "string") return `<li>${inline(x)}</li>`;
    const name = x.name || x.label || x.title || "";
    const url = x.url || x.link || "";
    const note = x.note || x.why || x.line || "";
    return `<li>${url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(name)}</a>` : esc(name)}${note ? ` · ${inline(note)}` : ""}</li>`;
  }).join("")}</ul>`;
}

function eraCell(e) {
  const more = e.body || e.places.length || e.people.length || e.sources.length;
  return `<section class="tl-cell tl-era" id="tl-era-${esc(e.id)}" data-at="era-${esc(e.id)}">
    <div class="tl-era-pop">${e.short ? inline(e.short) : `${esc(e.title)} · ${eraYears(e)}`}</div>
    <div class="tl-era-in">
    <div class="tl-era-years num">${eraYears(e)}</div>
    <h2>${esc(e.title)}</h2>
    ${e.short ? `<p class="tl-era-short">${inline(e.short)}</p>` : ""}
    ${more ? `<button class="tl-more caps" aria-expanded="false">More</button>
    <div class="tl-era-body" hidden>
      ${e.body ? `<div class="md">${md(e.body)}</div>` : ""}
      ${e.places.length ? `<div class="caps tl-sub">Places</div>${listHTML(e.places)}` : ""}
      ${e.people.length ? `<div class="caps tl-sub">People</div>${listHTML(e.people)}` : ""}
      ${e.sources.length ? `<div class="caps tl-sub">Sources</div>${listHTML(e.sources)}` : ""}
    </div>` : ""}
    </div>
  </section>`;
}

function indexHTML() {
  const comp = LIB.albums.filter((a) => a.companion);
  return `<div class="wrap tl-index">
    <div class="h2">Pairings</div>
    <ul class="tl-links">${LIB.pairings.map((p) => `<li><a href="#/pair/${p.id}">${esc(p.title)}</a> <span class="muted num">${esc(p.years || "")}</span></li>`).join("")}</ul>
    ${comp.length ? `<div class="h2">Companions</div>
    <ul class="tl-links">${comp.map((a) => `<li><a href="#/album/${a.id}">${esc(a.title)}</a> <span class="muted">${esc(a.artist)} · ${a.year}</span></li>`).join("")}</ul>` : ""}
    ${LIB.threads?.length ? `<div class="h2">Threads</div>
    <ul class="tl-links">${LIB.threads.map((t) => `<li><a href="#/thread/${t.id}">${esc(t.title)}</a> <span class="muted">${t.clips.length} clips</span></li>`).join("")}</ul>` : ""}
    <div class="h2">Concepts</div>
    <div class="chips">${LIB.concepts.map((c) => `<a class="chip" href="#/concept/${c.id}">${esc(c.name)}</a>`).join("")}</div>
  </div>`;
}

export async function timelineView() {
  document.title = "Trane";
  const T = await timeline();
  const seq = sequence(T.records, T.eras);
  const first = seq.find((x) => x.kind === "stop");
  const prev = saved();
  let mode = prev?.mode || (wide() ? "map" : "strip");

  app.innerHTML = `<div class="tl" data-mode="${mode}">
    <div class="wrap tl-top">
      <div class="tl-brand">Tra<span>ne</span></div>
      <button class="pill tl-toggle" aria-pressed="${mode === "map"}">Overview</button>
    </div>
    <div class="wrap tl-ask">
      <p class="tl-question">Why does this sound like this?</p>
      <button class="pill tl-start">Start at ${esc(first ? first.classic.year : "the start")}</button>
    </div>
    <div class="tl-strip" tabindex="0">
      ${T.intro ? `<section class="tl-cell tl-intro" data-at="intro"><div class="caps tl-sub">Before the first record</div><div class="md">${md(T.intro)}</div></section>` : ""}
      ${seq.map((x) => (x.kind === "era" ? eraCell(x.era) : stopCell(x))).join("")}
      <section class="tl-cell tl-end" id="tl-end" data-at="end">
        <p class="tl-question">Why does this sound like this?</p>
        <p class="muted">The records on the left answer it, in time order. Start at the first one.</p>
        <button class="pill tl-start">Start at ${esc(first ? first.classic.year : "the start")}</button>
      </section>
    </div>
    ${indexHTML()}
  </div>`;

  const root = app.querySelector(".tl");
  const strip = root.querySelector(".tl-strip");
  const cells = [...strip.querySelectorAll(".tl-cell")];
  const cellAt = (at) => cells.find((c) => c.dataset.at === at);

  // The cell at the left edge of the strip: the position the listener returns to.
  function current() {
    const x = strip.scrollLeft + 8;
    let at = cells[0]?.dataset.at;
    for (const c of cells) if (c.offsetLeft - strip.offsetLeft <= x) at = c.dataset.at;
    return at;
  }
  function remember(at) { save({ mode, at: at ?? (mode === "strip" ? current() : prev?.at), y: window.scrollY }); }
  function goTo(at, smooth) {
    const c = cellAt(at);
    if (c) strip.scrollTo({ left: c.offsetLeft - strip.offsetLeft, behavior: smooth ? "smooth" : "instant" });
  }
  function setMode(m, at) {
    mode = m;
    root.dataset.mode = m;
    root.querySelector(".tl-toggle").setAttribute("aria-pressed", m === "map");
    if (m === "map") fit();
    if (m === "strip") { window.scrollTo(0, 0); goTo(at || "end"); }
    remember(at);
  }

  // Map mode: the largest cover size that fits every stop on one screen.
  // Map mode: the largest cover size that fits every stop on one screen. Lays out the wrap like flexbox does.
  function fit() {
    const W = strip.clientWidth - 32;
    const H = Math.max(280, window.innerHeight - (strip.getBoundingClientRect().top + window.scrollY) - 16);
    let size = 40;
    for (let s = 160; s >= 40; s -= 2) {
      let rows = 1, x = 0;
      for (const it of seq) {
        const w = it.kind === "era" ? 16 : s + 8;
        if (x + w > W && x > 0) { rows++; x = 0; }
        x += w;
      }
      if (rows * (2 * s + 18) <= H) { size = s; break; }
    }
    root.style.setProperty("--cov", `${size}px`);
  }
  fit();
  window.addEventListener("resize", fit);

  // Open where the listener left; else on the question, at the right end.
  if (prev?.at && cellAt(prev.at)) {
    if (mode === "strip") goTo(prev.at);
    window.scrollTo(0, prev.y || 0);
  } else if (mode === "strip") goTo("end");

  let t = null;
  const onScroll = () => { clearTimeout(t); t = setTimeout(() => mode === "strip" && remember(), 150); };
  strip.addEventListener("scroll", onScroll, { passive: true });

  root.addEventListener("click", (e) => {
    if (e.target.closest(".tl-toggle")) return setMode(mode === "map" ? "strip" : "map", mode === "strip" ? current() : null);
    if (e.target.closest(".tl-start")) {
      if (!first) return;
      if (mode === "map") return setMode("strip", first.classic.id);
      return goTo(first.classic.id, true);
    }
    const more = e.target.closest(".tl-more");
    if (more) {
      const body = more.nextElementSibling;
      body.hidden = !body.hidden;
      more.setAttribute("aria-expanded", String(!body.hidden));
      more.textContent = body.hidden ? "More" : "Less";
      return;
    }
    const stop = e.target.closest(".tl-stop");
    if (stop && mode === "map") { e.preventDefault(); return setMode("strip", stop.dataset.at); }
    if (stop) {
      remember(stop.dataset.at);
      // A tap on the cell, outside its link and its play buttons, opens the stop too.
      if (!e.target.closest("a, button")) location.hash = `#/stop/${stop.dataset.at}`;
    }
  });

  return () => { clearTimeout(t); window.removeEventListener("resize", fit); if (mode === "strip") remember(); else save({ mode, at: prev?.at, y: window.scrollY }); };
}
