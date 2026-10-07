import { app, esc, fmt, store, ICON } from "../util.js";
import { album, analysis, saveEdit } from "../data.js";
import { md } from "../md.js";
import { chipsHTML } from "../concepts.js";
import { KIND, VIZ_H, drawViz, bindScrub, barStarts, gridPos } from "../viz.js";
import * as player from "../player.js";

let editMode = store.get("trane-edit") === "1";

export async function trackView(albumId, trackId, startAt) {
  if (!Number.isFinite(startAt)) startAt = null;
  const a = await album(albumId);
  const t = a.tracks.find((x) => x.id === trackId);
  if (!t) return void location.replace("#/");
  const an = await analysis(albumId, trackId);
  document.title = `${t.title} · Trane`;
  const form = t.form;
  let starts = form ? barStarts(form, an.beats) : null;
  const chorusLines = () => (starts ? starts.filter((_, i) => i % form.bars === 0) : []);

  // The view follows the player while the player holds this track. Otherwise it keeps its own
  // position, and Play loads this track there.
  const following = () => player.isLoaded(albumId, trackId);

  const idx = a.tracks.indexOf(t);
  app.innerHTML = `<div class="wrap">
    <div class="player">
      <div class="topbar"><a class="back" href="#/album/${a.id}">← ${esc(a.title)}</a>
        <button class="pill" id="edit" aria-pressed="${editMode}">Edit</button></div>
      <div class="player-title"><h1>${esc(t.title)}</h1><span class="now-section" id="nowsec"></span></div>
      <div class="viz" id="viz"><canvas id="cv" style="height:${VIZ_H}px"></canvas></div>
      <div class="viz-legend"><span>Sections · waveform · notes ▲</span><button data-concept="pulse">Steadiness of beat (?)</button></div>
      <div class="transport">
        <span class="time num" id="cur">0:00</span>
        <div class="tbtns">
          <button class="tbtn" id="prevn" aria-label="Previous note">${ICON.prev}</button>
          <button class="tbtn play" id="play" aria-label="Play">${ICON.play}</button>
          <button class="tbtn" id="nextn" aria-label="Next note">${ICON.next}</button>
        </div>
        <span class="time r num">${fmt(an.duration)}</span>
      </div>
    </div>
    ${form ? `<div class="panel" id="formpanel">
      <div class="panel-head">
        <span class="lbl">${esc(form.name)}${form.key ? ` · ${esc(form.key)}` : ""}</span>
        <span class="chorus-n" id="chorusn"></span>
      </div>
      <div class="grid" id="grid" style="grid-template-columns:repeat(${form.perRow || 4},1fr)">
        ${Array.from({ length: form.bars }, (_, i) => `<div class="bar${form.bars === 12 && (i === 4 || i === 8) ? " landmark" : ""}">
          <span class="bn">${i + 1}</span>${form.chords ? `<span class="ch">${esc(form.chords[i])}</span>` : ""}
          <span class="beats"><i></i><i></i><i></i><i></i></span></div>`).join("")}
      </div>
      <div class="grid-note" id="gridnote"></div>
      <div class="panel-head" style="margin-top:10px">
        <span class="grid-note" style="margin:0">${form.chordsNote ? esc(form.chordsNote) : `Each square is one bar. ${chipsHTML(["chorus"])}`}</span>
        <button class="pill" id="click" aria-pressed="${player.click.on}">Click on beats</button>
      </div>
      <div id="formedit"></div>
    </div>` : ""}
    <div class="note-now" id="notenow"></div>
    <div class="h2">Listening notes</div>
    <ul class="timeline" id="timeline"></ul>
    <div id="secedit"></div>
    <div class="topbar" style="margin:28px 0 64px">
      ${idx > 0 ? `<a class="back" href="#/album/${a.id}/${a.tracks[idx - 1].id}">← ${esc(a.tracks[idx - 1].title)}</a>` : "<span></span>"}
      ${idx < a.tracks.length - 1 ? `<a class="back" href="#/album/${a.id}/${a.tracks[idx + 1].id}">${esc(a.tracks[idx + 1].title)} →</a>` : ""}
    </div>
  </div>`;

  const $ = (s) => app.querySelector(s);
  const cv = $("#cv"), playBtn = $("#play"), cur = $("#cur");
  let now = startAt ?? player.savedPos(albumId, trackId), scrubbing = false, activeNote = null, lastSection = null, lastPos = null, lastNotesKey = "";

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
  bindScrub($("#viz"), () => 0, () => an.duration, seek);
  const playing = () => following() && !player.now().paused;
  playBtn.onclick = () => (playing() ? player.pause() : play());
  function showState() {
    playBtn.innerHTML = playing() ? ICON.pause : ICON.play;
    playBtn.setAttribute("aria-label", playing() ? "Pause" : "Play");
    player.setNav(following() ? { prev: () => $("#prevn").click(), next: () => $("#nextn").click() } : null);
  }
  const unsubscribe = player.subscribe(showState);
  showState();
  $("#prevn").onclick = () => { const prev = [...t.notes].reverse().find((n) => n.t < now - 2); play(prev ? prev.t : 0); };
  $("#nextn").onclick = () => { const nx = t.notes.find((n) => n.t > now + 0.5); if (nx) play(nx.t); };
  const onKey = (e) => { if (e.code === "Space" && e.target === document.body) { e.preventDefault(); playBtn.click(); } };
  document.addEventListener("keydown", onKey);
  $("#edit").onclick = (e) => { editMode = !editMode; store.set("trane-edit", editMode ? "1" : "0"); e.currentTarget.setAttribute("aria-pressed", editMode); renderNotes(); renderEditors(); };
  const clickBtn = $("#click");
  if (clickBtn) clickBtn.onclick = () => { player.click.set(!player.click.on); clickBtn.setAttribute("aria-pressed", player.click.on); };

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
  function renderEditors() {
    const fe = $("#formedit");
    if (fe) {
      fe.innerHTML = editMode ? `<div class="edit-bar flush">
        <span class="lbl caps" style="font-size:11px;width:100%">Bar 1 of chorus 1 (anchor)</span>
        ${nudgeButtons(form.anchor).replaceAll('data-d="-1"', 'data-d="-0.5"').replace("−1s", "−.5").replaceAll('data-d="1"', 'data-d="0.5"').replace("+1s", "+.5").replace('data-d="-0.2"', 'data-d="-0.05"').replace("−.2", "−.05").replace('data-d="0.2"', 'data-d="0.05"').replace("+.2", "+.05")}
        <label class="caps" style="font-size:11px;display:flex;gap:6px;align-items:center">Tracked beats per bar
          <select id="bpb">${[1, 2, 3, 4, 6, 8].map((n) => `<option ${n === Math.round(form.beatsPerBar) ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <span class="saved">Saved</span>
        <span class="grid-note" style="width:100%">Turn on the click: it should land on every beat, with the high click on bar 1. If it ticks twice per beat, raise beats per bar. If half as often, lower it.</span>
      </div>` : "";
      const bar = fe.querySelector(".edit-bar");
      bindNudge(bar, () => form.anchor, (v) => {
        form.anchor = v; starts = barStarts(form, an.beats); if (following()) player.regrid(form);
        bar.querySelector(".val").textContent = v.toFixed(2);
        saveEdit(albumId, trackId, "form", { anchor: v, beatsPerBar: form.beatsPerBar }, bar.querySelector(".saved"));
        tick(true);
      });
      const sel = fe.querySelector("#bpb");
      if (sel) sel.onchange = () => {
        form.beatsPerBar = +sel.value; starts = barStarts(form, an.beats); if (following()) player.regrid(form);
        saveEdit(albumId, trackId, "form", { anchor: form.anchor, beatsPerBar: form.beatsPerBar }, bar.querySelector(".saved"));
        tick(true);
      };
    }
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
  const gridCells = form ? [...app.querySelectorAll("#grid .bar")] : [];
  function tick(force) {
    if (!scrubbing && following()) now = player.now().time;
    cur.textContent = fmt(now);
    const n = noteAt(now);
    drawViz(cv, { an, from: 0, to: an.duration, now, sections: t.sections, notes: t.notes, chorusLines: chorusLines(), activeNote: n?.id });

    const sec = sectionAt(now);
    if (sec !== lastSection || force) {
      lastSection = sec;
      $("#nowsec").innerHTML = sec ? `<span class="dot" style="background:var(${KIND[sec.kind] || "--k-head"})"></span>${esc(sec.label)}` : "";
    }

    if (form) {
      const pos = gridPos(starts, form, now);
      const key = pos ? `${pos.bar}:${pos.beat}` : "idle";
      if (key !== lastPos || force) {
        lastPos = key;
        $("#grid").classList.toggle("idle", !pos);
        gridCells.forEach((c, i) => {
          c.classList.toggle("cur", !!pos && i === pos.inChorus);
          c.classList.toggle("past", !!pos && i < pos.inChorus);
          c.querySelectorAll(".beats i").forEach((b, j) => b.classList.toggle("on", !!pos && i === pos.inChorus && j <= pos.beat));
        });
        $("#chorusn").innerHTML = pos ? `Chorus <b>${pos.chorus}</b> · bar ${pos.inChorus + 1}` : "";
        $("#gridnote").textContent = pos ? "" : `${form.before || "Before the form"}: the grid starts at ${fmt(starts[0])}.`;
      }
    }

    const notesKey = n ? n.id + (editMode ? "e" : "") : "";
    if (notesKey !== lastNotesKey) {
      lastNotesKey = notesKey;
      activeNote = n;
      const lit = litFor(n);
      $("#notenow").innerHTML = n ? `<div class="when">${now + 0.05 >= n.t ? "Now" : "Coming up"} · ${fmt(n.t)}${isLit(n) ? " · What was written" : ""}</div>
        <h2>${esc(n.title)}</h2><div class="md${isLit(n) ? " lit" : ""}">${md(n.text)}</div>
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
    player.setNav(null);
    window.removeEventListener("resize", onResize);
    document.removeEventListener("keydown", onKey);
  };
}
