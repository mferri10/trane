import { app, esc, fmt, store, ICON } from "../util.js";
import { album, analysis, evidence, trace, saveEdit } from "../data.js";
import { heardMark } from "./album.js";
import { md } from "../md.js";
import { chipsHTML } from "../concepts.js";
import { KIND, LANES, GRID_KINDS, formPanel } from "../viz.js";
import { listeningStrip } from "../strip.js";
import { noteRoll, motifsOf, motifLine } from "../roll.js";
import * as player from "../player.js";

let editMode = store.get("trane-edit") === "1";
// Listen blind hides the scaffold: grid, section strip, lanes, note markers and note texts. It stays on
// until the listener turns it off.
let blind = store.get("trane-blind") === "1";

const SOURCE = { analysis: "From the analysis", dataset: "From a dataset", literature: "From the literature" };
/** Where an item comes from, and whether it was checked. A literature note is a quote, verified in its source text. */
export function trustLine(x) {
  if (x.kind === "literature") return "From the literature · quote verified in the source text";
  const from = SOURCE[x.source] || "From the annotation";
  return x.checked === true ? `${from} · checked` : x.checked === false ? `${from} · not checked` : from;
}

export async function trackView(albumId, trackId, startAt) {
  if (!Number.isFinite(startAt)) startAt = null;
  const a = await album(albumId);
  const t = a.tracks.find((x) => x.id === trackId);
  if (!t) return void location.replace("#/");
  const [an, ev, heard] = await Promise.all([analysis(albumId, trackId), evidence(albumId, trackId), trace()]);
  document.title = `${t.title} · Trane`;
  const spans = t.form;

  // The view follows the player while the player holds this track. Otherwise it keeps its own
  // position, and Play loads this track there.
  const following = () => player.isLoaded(albumId, trackId);

  const idx = a.tracks.indexOf(t);
  const prevT = a.tracks[idx - 1], nextT = a.tracks[idx + 1];
  app.innerHTML = `<div class="wrap${blind ? " blind" : ""}" id="trackwrap">
    <div class="player">
      <div class="topbar"><a class="back" href="#/album/${a.id}">← ${esc(a.title)}</a>
        <button class="pill" id="edit" aria-pressed="${editMode}">Edit</button></div>
      <div class="player-title"><h1>${esc(t.title)}${heardMark(heard.tracks[`${albumId}/${trackId}`])}</h1><span class="now-section scaffold" id="nowsec"></span></div>
      <div class="tools">
        <button class="pill" id="blind" aria-pressed="${blind}">Listen blind</button>
        <button class="pill" id="click" aria-pressed="${player.click.on}">Click on beats</button>
      </div>
      <div class="blind-note" id="blindnote">Listening blind. The grid, the lanes and the notes are hidden. Tap “Listen blind” to bring them back.</div>
      <div class="viz" id="viz"><canvas id="cv"></canvas></div>
      <div class="viz-legend scaffold">
        <span class="lanes-key">${ev?.lanes ? LANES.map(([, c, label]) => `<i style="background:var(${c})"></i>${label}`).join(" ") : "No instrument lanes yet"}</span>
        <button data-concept="pulse">Tempo (?)</button>
      </div>
      <div class="viz-legend scaffold" id="zoomnote"><span>Double-tap: zoom to a chorus</span><span class="num" id="bpm"></span></div>
      ${ev?.notes ? `<div class="roll scaffold" id="roll"><canvas></canvas></div>
      <div class="viz-legend scaffold roll-legend"><span id="rollsrc"></span><button data-concept="motif">Motif (?)</button></div>
      <div class="roll-motif scaffold" id="rollmotif"></div>` : ""}
      <div class="transport">
        <span class="time num" id="cur">0:00</span>
        <div class="tbtns">
          <button class="tbtn sm" id="prevt" aria-label="Previous track" ${prevT ? "" : "disabled"}>${ICON.prevTrack}</button>
          <button class="tbtn scaffold-btn" id="prevn" aria-label="Previous note">${ICON.prev}</button>
          <button class="tbtn play" id="play" aria-label="Play">${ICON.play}</button>
          <button class="tbtn scaffold-btn" id="nextn" aria-label="Next note">${ICON.next}</button>
          <button class="tbtn sm" id="nextt" aria-label="Next track" ${nextT ? "" : "disabled"}>${ICON.nextTrack}</button>
        </div>
        <span class="time r num">${fmt(an.duration)}</span>
      </div>
    </div>
    ${spans.length ? `<div class="panel" id="formpanel">
      <div class="panel-head">
        <span class="lbl"></span>
        <span class="chorus-n"></span>
      </div>
      <div class="gridbox"></div>
      <div class="grid-note"></div>
      <div class="grid-note" id="chordsnote"></div>
      <div id="formedit"></div>
    </div>` : ""}
    <div class="note-now scaffold" id="notenow"></div>
    <div class="h2 scaffold">Listening notes</div>
    <ul class="timeline scaffold" id="timeline"></ul>
    <div id="secedit"></div>
    <div class="topbar" style="margin:28px 0 64px">
      ${prevT ? `<a class="back" href="#/album/${a.id}/${prevT.id}">← ${esc(prevT.title)}</a>` : "<span></span>"}
      ${nextT ? `<a class="back" href="#/album/${a.id}/${nextT.id}">${esc(nextT.title)} →</a>` : ""}
    </div>
  </div>`;

  const $ = (s) => app.querySelector(s);
  const playBtn = $("#play"), cur = $("#cur");
  let now = startAt ?? player.savedPos(albumId, trackId), scrubbing = false, activeNote = null, lastSection = null, lastNotesKey = "";

  const sectionAt = (time) => { let s = null; for (const x of t.sections) if (x.start <= time) s = x; return s; };
  // The current note is an authored note. Timed literature in its span shows under it, so a
  // quote never hides the note it comments on. A track with only literature falls back to it.
  const isLit = (x) => x.kind === "literature";
  const steps = t.notes.some((x) => !isLit(x)) ? t.notes.filter((x) => !isLit(x)) : t.notes;
  const noteAt = (time) => { let n = null; for (const x of steps) if (x.t <= time + 0.05) n = x; return n || steps[0]; };
  const litFor = (n) => {
    if (!n || isLit(n)) return [];
    const next = steps[steps.indexOf(n) + 1];
    return t.notes.filter((x) => isLit(x) && x.t >= (n === steps[0] ? 0 : n.t) && (!next || x.t < next.t));
  };

  function seek(time, commit) {
    now = Math.max(0, Math.min(an.duration - 0.1, time));
    if ((commit || !scrubbing) && following()) player.seek(now);
    scrubbing = !commit;
    tick(true);
  }
  function play(at) {
    if (at != null) now = at;
    if (following() && at == null && !player.now().clip) player.play();
    else player.play({ album: albumId, track: trackId, at: now });
  }
  const playing = () => following() && !player.now().paused;
  playBtn.onclick = () => (playing() ? player.pause() : play());
  // Track buttons: when this track is loaded, the player moves on (and keeps playing if it played).
  // Otherwise they open the neighbour track.
  const goTrack = (d, x) => () => {
    if (!x) return;
    if (following()) return d > 0 ? player.nextTrack() : player.prevTrack();
    location.hash = `#/album/${a.id}/${x.id}`;
  };
  $("#prevt").onclick = goTrack(-1, prevT);
  $("#nextt").onclick = goTrack(1, nextT);
  function showState() {
    const s = player.now();
    // The player moved on from this track (the track ended, or a track button): the view follows.
    if (s.from === `${albumId}/${trackId}` && s.album === albumId && s.track !== trackId) {
      location.hash = `#/album/${albumId}/${s.track}`;
      return;
    }
    playBtn.innerHTML = playing() ? ICON.pause : ICON.play;
    playBtn.setAttribute("aria-label", playing() ? "Pause" : "Play");
  }
  const unsubscribe = player.subscribe(showState);
  showState();
  $("#prevn").onclick = () => { const prev = [...t.notes].reverse().find((n) => n.t < now - 2); play(prev ? prev.t : 0); };
  $("#nextn").onclick = () => { const nx = t.notes.find((n) => n.t > now + 0.5); if (nx) play(nx.t); };
  const onKey = (e) => { if (e.code === "Space" && e.target === document.body) { e.preventDefault(); playBtn.click(); } };
  document.addEventListener("keydown", onKey);
  $("#blind").onclick = (e) => {
    blind = !blind;
    store.set("trane-blind", blind ? "1" : "0");
    e.currentTarget.setAttribute("aria-pressed", blind);
    $("#trackwrap").classList.toggle("blind", blind);
    tick(true);
  };
  $("#edit").onclick = (e) => { editMode = !editMode; store.set("trane-edit", editMode ? "1" : "0"); e.currentTarget.setAttribute("aria-pressed", editMode); renderNotes(); renderEditors(); };
  const clickBtn = $("#click");
  clickBtn.onclick = () => { player.click.set(!player.click.on); clickBtn.setAttribute("aria-pressed", player.click.on); };

  /* notes list */
  function renderNotes() {
    const tl = $("#timeline");
    tl.innerHTML = t.notes.map((n) => `<li data-id="${n.id}">
      <button class="row"><span class="tm">${fmt(n.t)}</span><span class="tt">${n.kind === "literature" ? '<span class="lit-mark">Written</span>' : ""}${esc(n.title)}${n.edited ? '<span class="edited-mark">EDITED</span>' : ""}</span></button>
      ${editMode && n.kind !== "literature" ? `<div class="edit-bar">${nudgeButtons(n.t)}<span class="saved">Saved</span></div>` : ""}
    </li>`).join("");
    tl.querySelectorAll("li").forEach((li) => {
      const n = t.notes.find((x) => x.id === li.dataset.id);
      li.querySelector(".row").onclick = () => play(n.t);
      bindNudge(li.querySelector(".edit-bar"), () => n.t, (v) => {
        n.t = v; n.edited = true;
        li.querySelector(".tm").textContent = fmt(v);
        li.querySelector(".val").textContent = v.toFixed(2);
        saveEdit(albumId, trackId, n.id, { t: v }, li.querySelector(".saved"));
        lastNotesKey = ""; tick(true);
      });
    });
    lastNotesKey = "";
    tick(true);
  }
  function nudgeButtons(v) {
    return `<button data-d="-1">−1s</button><button data-d="-0.2">−.2</button><button class="set" data-set>Set to ${"now"}</button><button data-d="0.2">+.2</button><button data-d="1">+1s</button><span class="val">${v.toFixed(2)}</span>`;
  }
  function bindNudge(bar, get, set) {
    if (!bar) return;
    bar.querySelectorAll("button").forEach((b) => b.onclick = () => {
      const v = b.dataset.set !== undefined ? now : get() + parseFloat(b.dataset.d);
      set(Math.max(0, Math.round(v * 100) / 100));
    });
  }

  /* form + section editors */
  // Edit mode moves bar 1 (anchor) and beats per bar of the span that holds the playhead.
  function renderFormEdit() {
    const fe = $("#formedit");
    const span = panel?.span;
    if (!fe || !span) return;
    if (!editMode || !GRID_KINDS.includes(span.kind)) { fe.innerHTML = ""; return; }
    fe.innerHTML = `<div class="edit-bar flush">
        <span class="lbl caps" style="font-size:11px;width:100%">Bar 1 of this span (anchor)${span.anchorBy ? ` · from ${esc(span.anchorBy)}` : ""}</span>
        ${nudgeButtons(span.anchor).replaceAll('data-d="-1"', 'data-d="-0.5"').replace("−1s", "−.5").replaceAll('data-d="1"', 'data-d="0.5"').replace("+1s", "+.5").replace('data-d="-0.2"', 'data-d="-0.05"').replace("−.2", "−.05").replace('data-d="0.2"', 'data-d="0.05"').replace("+.2", "+.05")}
        <label class="caps" style="font-size:11px;display:flex;gap:6px;align-items:center">Tracked beats per bar
          <select id="bpb">${[1, 2, 3, 4, 6, 8].map((n) => `<option ${n === Math.round(span.beatsPerBar) ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <span class="saved">Saved</span>
        <span class="grid-note" style="width:100%">Turn on the click: it should land on every beat, with the high click on bar 1. If it ticks twice per beat, raise beats per bar. If half as often, lower it.</span>
      </div>`;
    const bar = fe.querySelector(".edit-bar");
    const save = () => {
      panel.regrid(); if (following()) player.regrid();
      saveEdit(albumId, trackId, span.id, { anchor: span.anchor, beatsPerBar: span.beatsPerBar }, bar.querySelector(".saved"));
      tick(true);
    };
    bindNudge(bar, () => span.anchor, (v) => {
      span.anchor = Math.min(Math.max(v, span.start), (span.end ?? Infinity) - 0.01);
      bar.querySelector(".val").textContent = span.anchor.toFixed(2);
      save();
    });
    fe.querySelector("#bpb").onchange = (e) => { span.beatsPerBar = +e.target.value; save(); };
  }
  function renderEditors() {
    renderFormEdit();
    const se = $("#secedit");
    se.innerHTML = editMode && t.sections.length ? `<div class="h2">Sections</div><ul class="sections-list">${t.sections.map((s) => `
      <li data-id="${s.id}"><div class="sl"><span class="dot" style="background:var(${KIND[s.kind] || "--k-head"})"></span>${esc(s.label)}
        <span class="num muted" style="font-weight:400">${fmt(s.start)}</span>${s.edited ? '<span class="edited-mark">EDITED</span>' : ""}</div>
        <div class="edit-bar flush">${nudgeButtons(s.start)}<span class="saved">Saved</span></div></li>`).join("")}</ul>` : "";
    se.querySelectorAll("li").forEach((li) => {
      const s = t.sections.find((x) => x.id === li.dataset.id);
      const bar = li.querySelector(".edit-bar");
      bindNudge(bar, () => s.start, (v) => {
        s.start = v; s.edited = true;
        li.querySelector(".num").textContent = fmt(v);
        bar.querySelector(".val").textContent = v.toFixed(2);
        saveEdit(albumId, trackId, s.id, { start: v }, bar.querySelector(".saved"));
        tick(true);
      });
    });
  }

  /* per-frame update */
  const panel = spans.length ? formPanel($("#formpanel"), spans, an, esc, (span) => {
    const what = span.chordsNote ? esc(span.chordsNote) : GRID_KINDS.includes(span.kind) ? `Each square is one bar. ${chipsHTML(["chorus"])}` : "";
    $("#chordsnote").innerHTML = `${what}${what ? "<br>" : ""}<span class="trust">${esc(trustLine(span))}</span>`;
    renderFormEdit();
  }) : null;
  const strip = listeningStrip($("#viz"), {
    an, ev, notes: t.notes, sections: t.sections, lines: () => panel?.lines || [], seek,
    onZoom: (w) => { $("#zoomnote span").textContent = w ? `Zoomed ${fmt(w[0])}–${fmt(w[1])} · double-tap: out` : "Double-tap: zoom to a chorus"; },
  });
  const roll = ev?.notes ? noteRoll($("#roll"), {
    lane: ev.notes, motifs: motifsOf(t.notes), bars: () => panel?.bars || [], lines: () => panel?.lines || [], seek,
  }) : null;
  let lastRoll = "";
  const ROLL_SRC = {
    dataset: (s) => `Notes · hand transcription (WJazzD)${s ? ` · ${s.performer}` : ""}`,
    machine: () => "Notes · machine transcription · approximate",
  };
  function drawRoll(n) {
    if (!roll) return;
    const hit = roll.draw(now, { activeNote: n?.id, blind });
    const src = roll.sourceAt(now), solo = ev.notes.solos.find((s) => s.start <= now && now < s.end);
    const key = `${src}|${solo?.performer}|${motifLine(hit)}`;
    if (key === lastRoll) return;
    lastRoll = key;
    $("#rollsrc").textContent = src ? ROLL_SRC[src](solo) : "";
    $("#rollmotif").textContent = motifLine(hit);
  }
  if (strip.tempo) $("#bpm").textContent = `≈ ${strip.tempo.bpm} beats a minute`;
  const spanOf = (n) => {
    if (!n) return null;
    const next = steps[steps.indexOf(n) + 1];
    return [n.t, next ? next.t : an.duration];
  };
  function tick(force) {
    if (!scrubbing && following()) now = player.now().time;
    cur.textContent = fmt(now);
    const n = noteAt(now);
    strip.draw(now, { activeNote: n?.id, noteSpan: spanOf(n), blind });
    drawRoll(n);

    const sec = sectionAt(now);
    if (sec !== lastSection || force) {
      lastSection = sec;
      $("#nowsec").innerHTML = sec ? `<span class="dot" style="background:var(${KIND[sec.kind] || "--k-head"})"></span>${esc(sec.label)}` : "";
    }

    panel?.update(now, force);

    const notesKey = n ? n.id + (editMode ? "e" : "") : "";
    if (notesKey !== lastNotesKey) {
      lastNotesKey = notesKey;
      activeNote = n;
      const lit = litFor(n);
      $("#notenow").innerHTML = n ? `<div class="when">${now + 0.05 >= n.t ? "Now" : "Coming up"} · ${fmt(n.t)}${isLit(n) ? " · What was written" : ""}</div>
        <h2>${esc(n.title)}</h2><div class="trust${isLit(n) || n.checked === true ? "" : " hollow"}">${esc(trustLine(n))}</div><div class="md${isLit(n) ? " lit" : ""}">${md(n.text)}</div>
        ${n.href ? `<a class="lit-src" href="${esc(n.href)}" target="_blank" rel="noopener">Source ↗</a>` : ""}<div class="chips">${chipsHTML(n.concepts)}</div>
        ${lit.length ? `<div class="lit-under"><div class="when">What was written</div>${lit.map((x) => `<div class="lit-item" data-id="${x.id}">
          <div class="why">${esc(x.title)}</div><div class="md lit">${md(x.text)}</div>
          ${x.href ? `<a class="lit-src" href="${esc(x.href)}" target="_blank" rel="noopener">Source ↗</a>` : ""}</div>`).join("")}</div>` : ""}` : "";
      app.querySelectorAll("#timeline li").forEach((li) => {
        const x = t.notes.find((q) => q.id === li.dataset.id);
        li.classList.toggle("active", x === n || lit.includes(x));
        li.classList.toggle("past", x.t < n.t);
      });
    }
  }

  let raf;
  const loop = () => { tick(false); raf = requestAnimationFrame(loop); };
  const onResize = () => tick(true);
  window.addEventListener("resize", onResize);
  renderNotes();
  renderEditors();
  if (startAt != null && following()) player.seek(startAt);
  raf = requestAnimationFrame(loop);

  return () => {
    cancelAnimationFrame(raf);
    unsubscribe();
    window.removeEventListener("resize", onResize);
    document.removeEventListener("keydown", onKey);
  };
}
