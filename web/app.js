// Trane: annotated listening. Vanilla ES module, hash routing, no build step.

const app = document.getElementById("app");
const sheet = document.getElementById("sheet");
const sheetBody = document.getElementById("sheet-body");

let LIB = null;
const ALBUMS = {};
const ANALYSIS = {};
let cleanup = null;

const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} },
};
let editMode = store.get("trane-edit") === "1";
let clickOn = store.get("trane-click") === "1";

/* ---------------- helpers ---------------- */

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function inline(s) {
  return esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*(.+?)\*/g, "<i>$1</i>");
}
function md(s) {
  if (!s) return "";
  return s.trim().split(/\n\s*\n/).map((block) => {
    const lines = block.split("\n").map((l) => l.trim());
    if (lines.every((l) => l.startsWith("- "))) return `<ul>${lines.map((l) => `<li>${inline(l.slice(2))}</li>`).join("")}</ul>`;
    const lead = lines.filter((l) => !l.startsWith("- "));
    const items = lines.filter((l) => l.startsWith("- "));
    return `<p>${inline(lead.join(" "))}</p>` + (items.length ? `<ul>${items.map((l) => `<li>${inline(l.slice(2))}</li>`).join("")}</ul>` : "");
  }).join("");
}
const fmt = (t) => { t = Math.max(0, t || 0); return `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`; };
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const getJSON = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(`${u}: ${r.status}`); return r.json(); });
async function album(id) { return (ALBUMS[id] ??= await getJSON(`/api/album/${id}`)); }
async function analysis(a, t) { return (ANALYSIS[`${a}/${t}`] ??= await getJSON(`/api/analysis/${a}/${t}`)); }
const concept = (id) => LIB.concepts.find((c) => c.id === id);
function upperBound(arr, x) { let lo = 0, hi = arr.length; while (lo < hi) { const m = (lo + hi) >> 1; if (arr[m] <= x) lo = m + 1; else hi = m; } return lo; }
function nearest(arr, x) { const i = upperBound(arr, x); if (i === 0) return 0; if (i >= arr.length) return arr.length - 1; return x - arr[i - 1] < arr[i] - x ? i - 1 : i; }

const ICON = {
  play: '<svg viewBox="0 0 24 24"><path d="M7 4.5v15l13-7.5z"/></svg>',
  pause: '<svg viewBox="0 0 24 24"><path d="M6 4h4.5v16H6zM13.5 4H18v16h-4.5z"/></svg>',
  back: '<svg viewBox="0 0 24 24"><path d="M11 6 5 12l6 6v-4.5c4 0 7 1 9 4.5-.5-5-3.5-9-9-9.5z"/></svg>',
  prev: '<svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9 12z"/></svg>',
  next: '<svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l11-7z"/></svg>',
};

function chipsHTML(ids) {
  return (ids || []).map((id) => concept(id)).filter(Boolean)
    .map((c) => `<button class="chip" data-concept="${c.id}">${esc(c.name)}</button>`).join("");
}
app.addEventListener("click", (e) => {
  const c = e.target.closest("[data-concept]");
  if (c) { e.preventDefault(); openConcept(c.dataset.concept); }
});

/* ---------------- concept sheet ---------------- */

async function openConcept(id) {
  const c = concept(id);
  if (!c) return;
  const uses = [];
  for (const a of LIB.albums) {
    const full = await album(a.id);
    for (const t of full.tracks) for (const n of t.notes)
      if ((n.concepts || []).includes(id)) uses.push({ href: `#/album/${a.id}/${t.id}?t=${n.t}`, label: `${t.title} · ${fmt(n.t)} — ${n.title}` });
  }
  for (const p of LIB.pairings) if (p.concept === id) uses.unshift({ href: `#/pair/${p.id}`, label: `Pairing: ${p.title}` });
  sheetBody.innerHTML = `
    <h2 id="sheet-title">${esc(c.name)}</h2>
    <p class="short">${inline(c.short)}</p>
    <div class="md">${md(c.body)}</div>
    ${c.listen ? `<div class="box"><div class="caps">Listen for</div><div>${inline(c.listen)}</div></div>` : ""}
    ${c.later ? `<div class="box"><div class="caps">Where it goes next</div><div>${inline(c.later)}</div></div>` : ""}
    ${uses.length ? `<div class="used"><div class="caps muted" style="font-size:12px">Hear it</div>${uses.map((u) => `<a href="${u.href}" data-close>${esc(u.label)}</a>`).join("")}</div>` : ""}`;
  sheet.hidden = false;
  document.body.style.overflow = "hidden";
}
function closeSheet() { sheet.hidden = true; document.body.style.overflow = ""; }
sheet.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeSheet(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });

/* ---------------- canvas drawing ---------------- */

const KIND = { sax: "--k-sax", piano: "--k-piano", bass: "--k-bass", drums: "--k-drums", head: "--k-head" };
const VIZ_H = 112;
const L = { strip: [0, 6], wave: [12, 74], curve: [84, 112] };

function sizeCanvas(cv) {
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth;
  if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(VIZ_H * dpr); }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w };
}

// opts: {an, from, to, now, sections, notes, chorusLines, activeNote}
function drawViz(cv, o) {
  const { ctx, w } = sizeCanvas(cv);
  const span = o.to - o.from;
  const X = (t) => ((t - o.from) / span) * w;
  ctx.clearRect(0, 0, w, VIZ_H);

  // section strip
  const secs = o.sections || [];
  secs.forEach((s, i) => {
    const end = secs[i + 1]?.start ?? o.an.duration;
    const x0 = Math.max(0, X(s.start)), x1 = Math.min(w, X(end));
    if (x1 <= x0) return;
    ctx.fillStyle = css(KIND[s.kind] || "--k-head");
    ctx.globalAlpha = o.now >= s.start && o.now < end ? 1 : 0.55;
    ctx.fillRect(x0, L.strip[0], Math.max(1, x1 - x0 - 1.5), L.strip[1]);
  });
  ctx.globalAlpha = 1;

  // chorus lines
  ctx.fillStyle = css("--faint");
  for (const t of o.chorusLines || []) { if (t > o.from && t < o.to) ctx.fillRect(Math.round(X(t)), L.wave[0], 1, L.wave[1] - L.wave[0]); }

  // waveform
  const peaks = o.an.peaks, P = peaks.length, dur = o.an.duration;
  const mid = (L.wave[0] + L.wave[1]) / 2, half = (L.wave[1] - L.wave[0]) / 2;
  const step = 3, bw = 2;
  const cWave = css("--wave"), cPlayed = css("--wave-played");
  for (let x = 0; x < w; x += step) {
    const t0 = o.from + (x / w) * span, t1 = o.from + ((x + step) / w) * span;
    const i0 = Math.floor((t0 / dur) * P), i1 = Math.max(i0 + 1, Math.ceil((t1 / dur) * P));
    let m = 0; for (let i = i0; i < i1 && i < P; i++) m = Math.max(m, peaks[i]);
    const hgt = Math.max(1, Math.pow(m, 0.8) * half);
    ctx.fillStyle = t0 < o.now ? cPlayed : cWave;
    ctx.fillRect(x, mid - hgt, bw, hgt * 2);
  }

  // note markers
  for (const n of o.notes || []) {
    if (n.t < o.from || n.t > o.to) continue;
    const x = X(n.t);
    ctx.fillStyle = css("--accent");
    ctx.globalAlpha = n.id === o.activeNote ? 1 : 0.6;
    ctx.beginPath(); ctx.moveTo(x, L.wave[1] - 1); ctx.lineTo(x - 5, L.wave[1] + 6); ctx.lineTo(x + 5, L.wave[1] + 6); ctx.closePath(); ctx.fill();
  }
  ctx.globalAlpha = 1;

  // steadiness curve
  const pulse = o.an.pulse, st = o.an.curveStep;
  const [cy0, cy1] = L.curve, ch = cy1 - cy0;
  ctx.strokeStyle = css("--rule"); ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(0, cy1 - 0.5); ctx.lineTo(w, cy1 - 0.5); ctx.stroke();
  ctx.beginPath();
  for (let x = 0; x <= w; x += 2) {
    const t = o.from + (x / w) * span;
    const v = pulse[Math.min(pulse.length - 1, Math.floor(t / st))] ?? 0;
    const y = cy1 - v * ch;
    x === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  }
  const curve = css("--curve");
  ctx.strokeStyle = curve; ctx.lineWidth = 1.5; ctx.stroke();
  ctx.lineTo(w, cy1); ctx.lineTo(0, cy1); ctx.closePath();
  ctx.globalAlpha = 0.18; ctx.fillStyle = curve; ctx.fill(); ctx.globalAlpha = 1;

  // playhead
  if (o.now >= o.from && o.now <= o.to) {
    ctx.fillStyle = css("--ink");
    ctx.fillRect(Math.round(X(o.now)) - 1, 0, 2, VIZ_H);
  }
}

function bindScrub(el, from, to, seek) {
  let down = false;
  const at = (e) => { const r = el.getBoundingClientRect(); return from() + Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * (to() - from()); };
  el.addEventListener("pointerdown", (e) => { down = true; el.setPointerCapture(e.pointerId); seek(at(e), false); });
  el.addEventListener("pointermove", (e) => { if (down) seek(at(e), false); });
  el.addEventListener("pointerup", (e) => { if (down) { down = false; seek(at(e), true); } });
  el.addEventListener("pointercancel", () => { down = false; });
}

/* ---------------- form grid ---------------- */

function barStarts(form, beats) {
  const bpb = Math.max(1, Math.round(form.beatsPerBar));
  const i0 = nearest(beats, form.anchor);
  const starts = [form.anchor];
  for (let i = i0 + bpb; i < beats.length; i += bpb) starts.push(beats[i]);
  return starts;
}
function gridPos(starts, form, t) {
  if (t < starts[0]) return null;
  const i = upperBound(starts, t) - 1;
  const len = (starts[i + 1] ?? starts[i] + (starts[i] - (starts[i - 1] ?? starts[i] - 2))) - starts[i];
  const frac = Math.min(0.999, Math.max(0, (t - starts[i]) / len));
  return { bar: i, chorus: Math.floor(i / form.bars) + 1, inChorus: i % form.bars, beat: Math.floor(frac * 4) };
}

/* ---------------- click track ---------------- */

let audioCtx = null;
function blip(accent) {
  audioCtx ??= new (window.AudioContext || window.webkitAudioContext)();
  const o = audioCtx.createOscillator(), g = audioCtx.createGain(), t = audioCtx.currentTime;
  o.frequency.value = accent ? 1760 : 1175;
  g.gain.setValueAtTime(accent ? 0.35 : 0.12, t);
  g.gain.exponentialRampToValueAtTime(0.0001, t + 0.06);
  o.connect(g).connect(audioCtx.destination); o.start(t); o.stop(t + 0.07);
}

/* ---------------- saving edits ---------------- */

const pending = {};
function saveEdit(albumId, trackId, itemId, fields, flash) {
  clearTimeout(pending[itemId]);
  pending[itemId] = setTimeout(async () => {
    await fetch(`/api/edit/${albumId}/${trackId}/${itemId}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(fields) });
    delete ALBUMS[albumId];
    if (flash) { flash.classList.add("on"); setTimeout(() => flash.classList.remove("on"), 1200); }
  }, 500);
}

/* ---------------- views ---------------- */

function homeView() {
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

async function albumView(id) {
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

async function trackView(albumId, trackId, startAt) {
  const a = await album(albumId);
  const t = a.tracks.find((x) => x.id === trackId);
  if (!t) return homeView();
  const an = await analysis(albumId, trackId);
  document.title = `${t.title} · Trane`;
  const form = t.form;
  let starts = form ? barStarts(form, an.beats) : null;
  const chorusLines = () => (starts ? starts.filter((_, i) => i % form.bars === 0) : []);

  const audio = new Audio(`/audio/${albumId}/${trackId}`);
  audio.preload = "metadata";
  if ("mediaSession" in navigator) {
    navigator.mediaSession.metadata = new MediaMetadata({ title: t.title, artist: a.artist, album: a.title });
  }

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
        <button class="pill" id="click" aria-pressed="${clickOn}">Click on beats</button>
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
  let now = startAt || 0, scrubbing = false, activeNote = null, lastSection = null, lastPos = null, lastNotesKey = "";

  const sectionAt = (time) => { let s = null; for (const x of t.sections) if (x.start <= time) s = x; return s; };
  const noteAt = (time) => { let n = null; for (const x of t.notes) if (x.t <= time + 0.05) n = x; return n || t.notes[0]; };

  function seek(time, commit) {
    now = Math.max(0, Math.min(an.duration - 0.1, time));
    if (commit || !scrubbing) audio.currentTime = now;
    scrubbing = !commit;
    tick(true);
  }
  function play(at) {
    if (at != null) { audio.currentTime = at; now = at; }
    audio.play().catch(() => {});
  }
  bindScrub($("#viz"), () => 0, () => an.duration, seek);
  playBtn.onclick = () => (audio.paused ? play() : audio.pause());
  audio.onplay = () => { playBtn.innerHTML = ICON.pause; playBtn.setAttribute("aria-label", "Pause"); };
  audio.onpause = () => { playBtn.innerHTML = ICON.play; playBtn.setAttribute("aria-label", "Play"); };
  $("#prevn").onclick = () => { const prev = [...t.notes].reverse().find((n) => n.t < now - 2); play(prev ? prev.t : 0); };
  $("#nextn").onclick = () => { const nx = t.notes.find((n) => n.t > now + 0.5); if (nx) play(nx.t); };
  if ("mediaSession" in navigator) {
    navigator.mediaSession.setActionHandler("play", () => play());
    navigator.mediaSession.setActionHandler("pause", () => audio.pause());
    navigator.mediaSession.setActionHandler("previoustrack", () => $("#prevn").click());
    navigator.mediaSession.setActionHandler("nexttrack", () => $("#nextn").click());
  }
  const onKey = (e) => { if (e.code === "Space" && e.target === document.body) { e.preventDefault(); playBtn.click(); } };
  document.addEventListener("keydown", onKey);
  $("#edit").onclick = (e) => { editMode = !editMode; store.set("trane-edit", editMode ? "1" : "0"); e.currentTarget.setAttribute("aria-pressed", editMode); renderNotes(); renderEditors(); };
  const clickBtn = $("#click");
  if (clickBtn) clickBtn.onclick = () => { clickOn = !clickOn; store.set("trane-click", clickOn ? "1" : "0"); clickBtn.setAttribute("aria-pressed", clickOn); if (clickOn) blip(true); };

  /* notes list */
  function renderNotes() {
    const tl = $("#timeline");
    tl.innerHTML = t.notes.map((n) => `<li data-id="${n.id}">
      <button class="row"><span class="tm">${fmt(n.t)}</span><span class="tt">${esc(n.title)}${n.edited ? '<span class="edited-mark">EDITED</span>' : ""}</span></button>
      ${editMode ? `<div class="edit-bar">${nudgeButtons(n.t)}<span class="saved">Saved</span></div>` : ""}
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
      const v = b.dataset.set !== undefined ? audio.currentTime : get() + parseFloat(b.dataset.d);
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
        form.anchor = v; starts = barStarts(form, an.beats);
        bar.querySelector(".val").textContent = v.toFixed(2);
        saveEdit(albumId, trackId, "form", { anchor: v, beatsPerBar: form.beatsPerBar }, bar.querySelector(".saved"));
        tick(true);
      });
      const sel = fe.querySelector("#bpb");
      if (sel) sel.onchange = () => {
        form.beatsPerBar = +sel.value; starts = barStarts(form, an.beats);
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
    if (!scrubbing) now = audio.currentTime || now;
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
        if (clickOn && !audio.paused && pos && lastPos && lastPos !== "idle" && !force) blip(pos.beat === 0);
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
      $("#notenow").innerHTML = n ? `<div class="when">${now + 0.05 >= n.t ? "Now" : "Coming up"} · ${fmt(n.t)}</div>
        <h2>${esc(n.title)}</h2><div class="md">${md(n.text)}</div><div class="chips">${chipsHTML(n.concepts)}</div>` : "";
      app.querySelectorAll("#timeline li").forEach((li) => {
        const x = t.notes.find((q) => q.id === li.dataset.id);
        li.classList.toggle("active", x === n);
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
  if (startAt) { audio.addEventListener("loadedmetadata", () => { audio.currentTime = startAt; }, { once: true }); }
  raf = requestAnimationFrame(loop);

  cleanup = () => {
    cancelAnimationFrame(raf);
    audio.pause(); audio.src = "";
    window.removeEventListener("resize", onResize);
    document.removeEventListener("keydown", onKey);
  };
}

async function pairView(id) {
  const p = LIB.pairings.find((x) => x.id === id);
  if (!p) return homeView();
  document.title = `${p.title} · Trane`;
  const sides = [p.a, p.b];
  const meta = await Promise.all(sides.map(async (s) => {
    const a = await album(s.album);
    return { s, a, t: a.tracks.find((x) => x.id === s.track), an: await analysis(s.album, s.track) };
  }));
  const avg = (m) => { const st = m.an.curveStep, xs = m.an.pulse.slice(Math.floor(m.s.start / st), Math.ceil(m.s.end / st)); return xs.reduce((q, v) => q + v, 0) / xs.length; };

  app.innerHTML = `<div class="wrap">
    <div class="topbar"><a class="back" href="#/">← Trane</a></div>
    <div class="pair-head"><div class="years">${esc(p.years)}</div><h1>${esc(p.title)}</h1><p class="question">${inline(p.question)}</p></div>
    <div class="sides">${meta.map((m, i) => `
      <div class="side" data-i="${i}">
        <div class="lab"><span class="letter">${"AB"[i]}</span><span class="num muted">${fmt(m.s.start)}–${fmt(m.s.end)}</span></div>
        <div class="who">${esc(m.s.label)}</div>
        <a class="src" href="#/album/${m.a.id}/${m.t.id}">${esc(m.a.artist)} · ${esc(m.a.title)} (${m.a.year}) →</a>
        <div class="viz"><canvas style="height:${VIZ_H}px"></canvas></div>
        <div class="stat"><div><div class="v">${Math.round(avg(m) * 100)}</div><div class="k">avg steadiness / 100</div></div>
          <button class="tbtn play" aria-label="Play ${"AB"[i]}">${ICON.play}</button></div>
      </div>`).join("")}</div>
    <button class="both" id="both">Play A, then B</button>
    <div class="h2">What to listen for</div>
    <div class="md">${md(p.text)}</div>
    <div class="chips" style="margin:16px 0 64px">${chipsHTML([p.concept])}</div>
  </div>`;

  const audio = new Audio();
  audio.preload = "metadata";
  let active = -1, chain = false;
  const cards = [...app.querySelectorAll(".side")];
  const url = (m) => `/audio/${m.s.album}/${m.s.track}`;

  function start(i, at) {
    const m = meta[i];
    active = i;
    const go = () => { audio.currentTime = at ?? m.s.start; audio.play().catch(() => {}); };
    if (!audio.src.endsWith(url(m))) { audio.src = url(m); audio.addEventListener("loadedmetadata", go, { once: true }); audio.load(); }
    else go();
  }
  function stop() { audio.pause(); active = -1; chain = false; }
  cards.forEach((c, i) => {
    c.querySelector(".play").onclick = () => { chain = false; if (active === i && !audio.paused) stop(); else start(i); };
    const m = meta[i];
    bindScrub(c.querySelector(".viz"), () => m.s.start, () => m.s.end, (tm, commit) => { if (commit) { chain = false; start(i, tm); } });
  });
  app.querySelector("#both").onclick = () => { chain = true; start(0); };

  let raf;
  const loop = () => {
    if (active >= 0 && !audio.paused && audio.currentTime >= meta[active].s.end) {
      if (chain && active === 0) start(1); else stop();
    }
    meta.forEach((m, i) => {
      const nowT = i === active ? audio.currentTime : m.s.start;
      drawViz(cards[i].querySelector("canvas"), { an: m.an, from: m.s.start, to: m.s.end, now: nowT, sections: m.t.sections, notes: m.t.notes });
      cards[i].classList.toggle("playing", i === active && !audio.paused);
      cards[i].querySelector(".play").innerHTML = i === active && !audio.paused ? ICON.pause : ICON.play;
    });
    raf = requestAnimationFrame(loop);
  };
  raf = requestAnimationFrame(loop);
  cleanup = () => { cancelAnimationFrame(raf); audio.pause(); audio.src = ""; };
}

/* ---------------- router ---------------- */

async function route() {
  if (cleanup) { cleanup(); cleanup = null; }
  closeSheet();
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
  const parts = path.split("/").filter(Boolean);
  const startAt = query ? parseFloat(new URLSearchParams(query).get("t")) : null;
  try {
    LIB ??= await getJSON("/api/library");
    window.scrollTo(0, 0);
    if (parts[0] === "album" && parts[2]) return await trackView(parts[1], parts[2], startAt);
    if (parts[0] === "album") return await albumView(parts[1]);
    if (parts[0] === "pair") return await pairView(parts[1]);
    homeView();
  } catch (err) {
    app.innerHTML = `<div class="wrap loading">Something went wrong: ${esc(err.message)}</div>`;
  }
}
window.addEventListener("hashchange", route);
app.innerHTML = '<div class="loading caps">Loading…</div>';
route();
