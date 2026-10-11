// A stop: one classic and its avant cousin on one screen, read top to bottom (docs/ux-map.md).
// Layer 0 is the question and its two clips, 1 the classic, 2 the cousin and any record whose
// `stop_of` names this classic, 3 the branch, 4 the albums.
// Hear first, then read (docs/pedagogy.md, 1 and 6). An empty field hides its section; no placeholder text.

import { app, esc, fmt, ICON } from "../util.js";
import { LIB, timeline, trace, album, analysis, evidence } from "../data.js";
import { inline, md } from "../md.js";
import { KIND, formPanel } from "../viz.js";
import { listeningStrip } from "../strip.js";
import { tracksHTML } from "./album.js";
import { gap } from "./timeline.js";
import * as player from "../player.js";

const quiet = (p) => p.catch(() => null);

/** A reference list from source ids. Closed by default on the stop, open on the theory page. */
export function refsHTML(ids, sources, { open = false, heading = "Sources" } = {}) {
  const list = (ids || []).map((i) => sources[i]).filter(Boolean);
  if (!list.length) return "";
  return `<details class="refs"${open ? " open" : ""}><summary class="caps">${esc(heading)}</summary>
    <ol>${list.map((s) => `<li>${inline(s.cite)}${s.href ? ` · <a href="${esc(s.href)}" target="_blank" rel="noopener">Source ↗</a>` : ""}</li>`).join("")}</ol></details>`;
}

const offDrive = (r) => (r.state === "not_owned" ? "Not on the drive." : "On the drive. Not annotated yet.");

/* ---------------- layer 0: the question ---------------- */

function questionHTML(c, p) {
  const clips = p && c.album
    ? `<div class="q-clips">${[p.a, p.b].map((s, i) => `<button class="q-clip" data-i="${i}">
        <span class="tbtn play">${ICON.play}</span>
        <span><span class="letter">${"AB"[i]}</span> ${esc(s.label)}<small class="num">${fmt(s.start)}–${fmt(s.end)}</small></span></button>`).join("")}</div>`
    : c.question && !c.album ? `<p class="muted">${offDrive(c)} The clips cannot play.</p>` : "";
  return `<section class="q0${c.question ? " full" : ""}">
    <div class="topbar"><a class="back" href="#/">← Timeline</a></div>
    <div class="q0-in">
      <div class="caps muted">${c.year}${c.cousinYear ? ` · ${c.cousinYear}` : ""}</div>
      ${c.question ? `<p class="question">${inline(c.question)}</p>` : `<h1>${esc(c.title)}</h1>`}
      ${clips}
    </div>
    <button class="q0-down caps">Read on ↓</button>
  </section>`;
}

/* ---------------- the featured track as a listening strip ---------------- */

function stripHTML(k, a, t, an) {
  return `<div class="strip" data-k="${k}">
    <div class="strip-head"><span class="caps muted">Featured track</span><b>${esc(t.title)}</b><span class="now-section"></span></div>
    <div class="viz"><canvas></canvas></div>
    <div class="transport">
      <span class="time num cur">0:00</span>
      <div class="tbtns"><button class="tbtn play" aria-label="Play">${ICON.play}</button></div>
      <span class="time r num">${fmt(an.duration)}</span>
    </div>
    ${t.form.length ? `<div class="panel">
      <div class="panel-head"><span class="lbl"></span><span class="chorus-n"></span></div>
      <div class="gridbox"></div>
      <div class="grid-note"></div>
      <div class="panel-head" style="margin-top:10px"><span></span><button class="pill click" aria-pressed="${player.click.on}">Click on beats</button></div>
    </div>` : ""}
    <div class="note-now"></div>
    <a class="pill" href="#/album/${a.id}/${t.id}">Open the track</a>
  </div>`;
}

/** Wire one strip. Returns its per-frame update. It follows the player while the player holds its track. */
function bindStrip(el, a, t, an, ev) {
  const q = (s) => el.querySelector(s);
  const playBtn = q(".play"), cur = q(".cur");
  const following = () => player.isLoaded(a.id, t.id);
  let now = player.savedPos(a.id, t.id), lastNote = null, lastSec = null;
  const panel = t.form.length ? formPanel(q(".panel"), t.form, an, esc) : null;
  const steps = t.notes.filter((n) => n.kind !== "literature");
  const noteAt = (time) => { let n = null; for (const x of steps) if (x.t <= time + 0.05) n = x; return n || steps[0]; };
  const sectionAt = (time) => { let s = null; for (const x of t.sections) if (x.start <= time) s = x; return s; };

  const playing = () => following() && !player.now().paused;
  playBtn.onclick = () => {
    if (playing()) return player.pause();
    if (following() && !player.now().clip) return player.play();
    player.play({ album: a.id, track: t.id, at: now });
  };
  const strip = listeningStrip(q(".viz"), {
    an, ev, notes: t.notes, sections: t.sections, lines: () => panel?.lines || [],
    seek: (tm, commit) => {
      now = tm;
      if (commit) following() ? player.seek(tm) : player.play({ album: a.id, track: t.id, at: tm });
    },
  });
  const click = q(".click");
  if (click) click.onclick = () => { player.click.set(!player.click.on); click.setAttribute("aria-pressed", player.click.on); };

  return () => {
    if (following()) now = player.now().time;
    cur.textContent = fmt(now);
    const n = noteAt(now);
    const next = steps[steps.indexOf(n) + 1];
    strip.draw(now, { activeNote: n?.id, noteSpan: n ? [n.t, next ? next.t : an.duration] : null });
    playBtn.innerHTML = playing() ? ICON.pause : ICON.play;
    playBtn.setAttribute("aria-label", playing() ? "Pause" : "Play");
    const sec = sectionAt(now);
    if (sec !== lastSec) {
      lastSec = sec;
      q(".now-section").innerHTML = sec ? `<span class="dot" style="background:var(${KIND[sec.kind] || "--k-head"})"></span>${esc(sec.label)}` : "";
    }
    panel?.update(now);
    if (n !== lastNote) {
      lastNote = n;
      q(".note-now").innerHTML = n ? `<div class="when">${fmt(n.t)}</div><h3>${esc(n.title)}</h3><div class="md">${md(n.text)}</div>` : "";
    }
  };
}

/* ---------------- layers 1 and 2: the records ---------------- */

function cardHTML(r, a, label, strip) {
  const personnel = r.personnel.length ? r.personnel : a?.personnel || [];
  return `<div class="stop-rec">
      <img class="tl-cover" src="/api/cover/${r.id}" alt="">
      <div>
        <div class="by caps">${label} · <span class="num">${r.year}</span></div>
        <h2>${esc(r.title)}${r.heard ? ' <span class="tl-heard" title="Heard">●</span>' : ""}</h2>
        <div class="muted">${esc(r.artist)}</div>
      </div>
    </div>
    ${personnel.length ? `<ul class="personnel">${personnel.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}
    ${r.history ? `<div class="md">${md(r.history)}</div>` : !r.reception && !r.importance && r.why ? `<div class="md">${md(r.why)}</div>` : ""}
    ${r.reception ? `<h3 class="caps">At the time</h3><div class="md">${md(r.reception)}</div>` : ""}
    ${r.importance ? `<h3 class="caps">Why it matters</h3><div class="md">${md(r.importance)}</div>` : ""}
    ${strip || (r.album ? "" : `<p class="muted">${offDrive(r)}</p>`)}`;
}

function alsoHTML(c, byId) {
  const items = c.also_hear.map((h) => ({ ...h, r: byId[h.id] })).filter((h) => h.r);
  if (!items.length) return "";
  return `<h3 class="caps">Also hear</h3><ul class="also">${items.map(({ r, why }) => `<li>
    <b>${esc(r.title)}</b> <span class="muted">${esc(r.artist)} · <span class="num">${r.year}</span></span>${why ? `<div class="md">${md(why)}</div>` : ""}</li>`).join("")}</ul>`;
}

function linksHTML(records) {
  const links = records.flatMap((r) => r.links.map((l) => ({ ...l, rec: r.title })));
  if (!links.length) return "";
  return `<div class="h2">Find more</div><ul class="tl-links">${links.map((l) =>
    `<li><a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.label)}</a> <span class="muted">· ${esc(l.rec)}${l.kind ? ` · ${esc(l.kind)}` : ""}</span></li>`).join("")}</ul>`;
}

/* ---------------- the view ---------------- */

export async function stopView(id, query) {
  const [T, heard] = await Promise.all([timeline(), trace()]);
  const c = T.records.find((r) => r.id === id && r.role === "classic");
  if (!c) throw new Error(`no stop ${id}`);
  const byId = Object.fromEntries(T.records.map((r) => [r.id, r]));
  const cousin = byId[c.cousin] || null;
  const others = c.others.map((x) => byId[x]).filter(Boolean);
  document.title = `${c.title} · Trane`;
  const p = LIB.pairings.find((x) => x.id === c.pairing) || null;
  const [ca, va, ...oa] = await Promise.all([c, cousin, ...others].map((r) => (r?.album ? quiet(album(r.album)) : null)));
  const feat = async (r, a) => {
    const t = a?.tracks.find((x) => x.id === r.featured);
    const [an, ev] = t ? await Promise.all([quiet(analysis(a.id, t.id)), evidence(a.id, t.id)]) : [null, null];
    return t && an ? { a, t, an, ev } : null;
  };
  const [cf, vf, ...xf] = await Promise.all([feat(c, ca), cousin ? feat(cousin, va) : null, ...others.map((r, i) => feat(r, oa[i]))]);
  const albums = [ca, va, ...oa].filter(Boolean);
  const morePairs = LIB.pairings.filter((x) => x !== p && albums.some((a) => x.a?.album === a.id || x.b?.album === a.id));
  const returns = c.returns.map((x) => (typeof x === "string" ? { id: x, why: "" } : x)).filter((x) => byId[x.id]);
  const threads = (LIB.threads || []).filter((t) => t.clips.some((x) => albums.some((a) => a.id === x.album)));
  const theory = c.essay || albums.some((a) => a.literature?.length);
  const refs = [...new Set([c, cousin, ...others].flatMap((r) => r?.refs || []))];

  app.innerHTML = `<div class="wrap stop">
    ${questionHTML({ ...c, cousinYear: cousin?.year }, p)}

    <section class="layer" id="l1">
      ${cardHTML(c, ca, "Classic", cf && stripHTML(0, cf.a, cf.t, cf.an))}
    </section>

    <section class="layer" id="l2">
      ${cousin ? `<div class="gap caps">${gap(cousin.year - c.year)}</div>
        ${cardHTML(cousin, va, "Avant cousin", vf && stripHTML(1, vf.a, vf.t, vf.an))}
        ${cousin.relation ? `<h3 class="caps">The two records</h3><div class="md">${md(cousin.relation)}</div>` : ""}` : `<p class="muted">No avant cousin chosen yet.</p>`}
      ${others.map((r, i) => `<div class="gap caps">${gap(r.year - c.year)}</div>
        ${cardHTML(r, oa[i], "Another answer", xf[i] && stripHTML(2 + i, xf[i].a, xf[i].t, xf[i].an))}
        ${r.relation ? `<h3 class="caps">The records together</h3><div class="md">${md(r.relation)}</div>` : ""}`).join("")}
      ${alsoHTML(c, byId)}
    </section>

    ${c.canon ? `<div class="canon md">${md(c.canon)}</div>` : ""}
    ${returns.length ? `<div class="h2">Heard before</div><ul class="tl-links">${returns.map((x) =>
      `<li><a href="#/stop/${x.id}">${esc(byId[x.id].title)}</a>${x.why ? ` · ${inline(x.why)}` : ""}</li>`).join("")}</ul>` : ""}

    ${theory || p || threads.length ? `<section class="layer" id="branch">
      <div class="h2">Go deeper</div>
      <div class="doors">
        ${theory ? `<a class="door" href="#/stop/${c.id}/theory"><span class="caps">Theory</span><b>What was written</b><span>What the critics and the literature say about both records, and where each one sits in the history.</span></a>` : ""}
        ${p ? `<a class="door" href="#/pair/${p.id}"><span class="caps">Pairing</span><b>${esc(p.title)}</b><span>${inline(p.question)}</span></a>` : ""}
      </div>
      ${morePairs.length || threads.length ? `<ul class="tl-links">${morePairs.map((x) => `<li><a href="#/pair/${x.id}">Pairing: ${esc(x.title)}</a></li>`).join("")}${threads.map((t) => `<li><a href="#/thread/${t.id}">Thread: ${esc(t.title)}</a></li>`).join("")}</ul>` : ""}
    </section>` : ""}

    ${albums.length ? `<section class="layer" id="l4">
      <div class="h2">The albums</div>
      ${albums.map((a) => `<div class="stop-album">
        <div class="by">${esc(a.artist)} · ${a.year}</div>
        <h3><a href="#/album/${a.id}">${esc(a.title)}</a></h3>
        ${tracksHTML(a, heard)}
      </div>`).join("")}
    </section>` : ""}

    ${linksHTML([c, cousin, ...others].filter(Boolean))}
    ${refsHTML(refs, T.sources)}
    <div style="height:64px"></div>
  </div>`;

  // Layer 0: each clip plays through the one player. The key matches the pairing view's, so
  // the pairing door shows the same clip as loaded.
  const clipOf = (i) => {
    const s = [p.a, p.b][i];
    return { album: s.album, track: s.track, clip: { key: `pair:${p.id}:${i}`, start: s.start, end: s.end, label: `${"AB"[i]} · ${s.label}` } };
  };
  app.querySelector(".q0-down").onclick = () => app.querySelector("#l1").scrollIntoView({ behavior: "smooth" });
  const qButtons = [...app.querySelectorAll(".q-clip")];
  qButtons.forEach((b, i) => (b.onclick = () => {
    const s = player.now();
    if (s.clip?.key === clipOf(i).clip.key) s.paused ? player.play() : player.pause();
    else player.play(clipOf(i));
  }));

  const strips = [cf, vf, ...xf].map((f, k) => {
    const el = app.querySelector(`.strip[data-k="${k}"]`);
    return f && el ? bindStrip(el, f.a, f.t, f.an, f.ev) : null;
  }).filter(Boolean);

  let raf;
  const loop = () => {
    const s = player.now();
    qButtons.forEach((b, i) => {
      const on = s.clip?.key === clipOf(i).clip.key && !s.paused;
      b.classList.toggle("playing", on);
      b.querySelector(".play").innerHTML = on ? ICON.pause : ICON.play;
    });
    strips.forEach((fn) => fn());
    raf = requestAnimationFrame(loop);
  };
  raf = requestAnimationFrame(loop);

  // The theory page links back to the branch it opened from.
  if (new URLSearchParams(query || "").get("at") === "branch") app.querySelector("#branch")?.scrollIntoView();
  return () => cancelAnimationFrame(raf);
}
