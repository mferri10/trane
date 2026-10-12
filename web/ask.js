// Ask more: one question about what is on screen, one short answer from the literature on this machine.
// The server runs a small tool loop (POST /api/ask) and streams its steps and the answer (GET /api/ask/<run>).
// Every quote and every time in the answer passed a code check. Nothing here is counted or scored.

import { esc, fmt } from "./util.js";
import { LIB, concept } from "./data.js";
import { inline } from "./md.js";
import * as player from "./player.js";

const sheet = document.getElementById("sheet");
const sheetBody = document.getElementById("sheet-body");
const ROUTES = new Set(["album", "stop", "thread", "concept"]);

const btn = document.createElement("button");
btn.id = "askbtn";
btn.className = "askbtn";
btn.type = "button";
btn.textContent = "Ask more";
btn.hidden = true;
document.body.appendChild(btn);

/** What is on screen, from the route and the player. Null on routes without a subject (the timeline). */
function screen() {
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
  const p = path.split("/").filter(Boolean);
  if (!ROUTES.has(p[0]) || !p[1]) return null;
  const ctx = { player: playing() };
  if (p[0] === "album" && p[2]) {
    ctx.route = "track"; ctx.album = p[1]; ctx.track = p[2];
    const t = query ? parseFloat(new URLSearchParams(query).get("t")) : NaN;
    if (!Number.isNaN(t)) ctx.t = t;
  } else if (p[0] === "album") { ctx.route = "album"; ctx.album = p[1]; }
  else if (p[0] === "stop") { ctx.route = p[2] === "theory" ? "theory" : "stop"; ctx.stop = p[1]; }
  else if (p[0] === "thread") { ctx.route = "thread"; ctx.thread = p[1]; }
  else if (p[0] === "concept") { ctx.route = "concept"; ctx.concept = p[1]; }
  return ctx;
}

function playing() {
  const now = player.now();
  return now.album ? { album: now.album, track: now.track, t: Math.round(now.time * 10) / 10 } : {};
}

const quoted = (s) => `“${s}”`;

/** Two or three questions built from the context. No model call. */
function suggestions(ctx) {
  const albumOf = (id) => LIB.albums.find((a) => a.id === id);
  if (ctx.route === "track") {
    const a = albumOf(ctx.album), t = a?.tracks.find((x) => x.id === ctx.track);
    const at = ctx.player.album === ctx.album && ctx.player.track === ctx.track ? ctx.player.t : ctx.t;
    const out = [];
    if (at != null) out.push(`What happens at ${fmt(at)}?`);
    if (t) out.push(`What did critics write about ${quoted(t.title)}?`, `How was ${quoted(t.title)} recorded?`);
    return out;
  }
  if (ctx.route === "album") {
    const a = albumOf(ctx.album);
    return a ? [`How was ${a.title} received when it came out?`, `What did the musicians say about ${a.title}?`] : [];
  }
  if (ctx.route === "stop" || ctx.route === "theory") {
    const a = LIB.albums.find((x) => x.record === ctx.stop);
    const name = a ? a.title : "this record";
    return [`Why does ${name} matter?`, `What do the two records of this stop share?`];
  }
  if (ctx.route === "thread") {
    const th = LIB.threads.find((x) => x.id === ctx.thread);
    return th ? [`What have writers said about this? (${th.title})`] : [];
  }
  if (ctx.route === "concept") {
    const c = concept(ctx.concept);
    return c ? [`Who first wrote about ${c.name.toLowerCase()}?`, `What do musicians say about ${c.name.toLowerCase()}?`] : [];
  }
  return [];
}

const VERB = { search: "Searched", read: "Read", excerpts: "Checked quotes on", notes: "Read the notes of", listen: "Listened to" };

let source = null; // the open EventSource

function stopStream() { if (source) { source.close(); source = null; } }

export function openAsk(ctx = screen()) {
  if (!ctx) return;
  stopStream();
  const sugg = suggestions(ctx);
  sheetBody.innerHTML = `
    <h2 id="sheet-title">Ask more</h2>
    <p class="short">From the literature on this machine. Every quote and every time is checked against its source; the sentences between them are the model's.</p>
    <form class="ask-form" id="askform">
      <textarea id="askq" rows="3" maxlength="500" placeholder="Ask about what you see or hear" aria-label="Your question"></textarea>
      ${sugg.length ? `<div class="ask-sugg">${sugg.map((s) => `<button type="button" class="chip" data-sugg>${esc(s)}</button>`).join("")}</div>` : ""}
      <button type="submit" class="ask-go">Ask</button>
    </form>
    <ol class="ask-steps" id="asksteps"></ol>
    <div class="ask-answer" id="askanswer" aria-live="polite"></div>`;
  const form = sheetBody.querySelector("#askform"), q = sheetBody.querySelector("#askq");
  sheetBody.querySelectorAll("[data-sugg]").forEach((b) => (b.onclick = () => { q.value = b.textContent; q.focus(); }));
  form.onsubmit = (e) => { e.preventDefault(); if (q.value.trim()) ask(q.value.trim(), ctx); };
  q.onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } };
  sheet.hidden = false;
  document.body.style.overflow = "hidden";
  if (window.matchMedia("(hover: hover)").matches) q.focus();
}

async function ask(question, ctx) {
  const steps = sheetBody.querySelector("#asksteps"), out = sheetBody.querySelector("#askanswer");
  const go = sheetBody.querySelector(".ask-go");
  steps.innerHTML = ""; out.innerHTML = "";
  go.disabled = true; go.textContent = "Asking…";
  const done = () => { go.disabled = false; go.textContent = "Ask again"; stopStream(); };
  let run;
  try {
    const r = await fetch("/api/ask", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ question, context: ctx }) });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.detail || `${r.status}`);
    run = body.run;
  } catch (err) {
    out.innerHTML = `<p class="ask-error">Ask failed: ${esc(err.message)}</p>`;
    return done();
  }
  stopStream();
  source = new EventSource(`/api/ask/${run}`);
  source.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    if (ev.type === "step") {
      steps.insertAdjacentHTML("beforeend", `<li${ev.ok ? "" : ' class="bad"'}>${VERB[ev.tool] || esc(ev.tool)} <span>${esc(ev.arg)}</span></li>`);
    } else if (ev.type === "answer") {
      out.innerHTML = answerHTML(ev);
      out.querySelector("[data-copy]").onclick = (e) => copy(ev, e.currentTarget);
    } else if (ev.type === "error") {
      out.innerHTML = `<p class="ask-error">${esc(ev.message)}</p>`;
    }
  };
  source.addEventListener("end", done);
  source.onerror = () => { if (!out.innerHTML) out.innerHTML = '<p class="ask-error">The connection to the server dropped.</p>'; done(); };
}

const sup = (html) => html.replace(/\[(\d+)\](?!\()/g, '<sup class="ask-n">$1</sup>');

function answerHTML(ev) {
  const paras = ev.paragraphs.map((p) => `<p>${sup(inline(p))}</p>`).join("");
  const cites = ev.citations.map((c) => `<li><span class="ask-n">${c.n}</span> ${inline(c.cite)}${c.pages ? `, ${esc(c.pages)}` : ""}${c.href ? ` <a href="${esc(c.href)}" target="_blank" rel="noopener">↗</a>` : ""}</li>`).join("");
  return `<div class="md${ev.grounded ? "" : " ask-none"}">${paras}</div>
    ${cites ? `<ol class="ask-cites">${cites}</ol>` : ""}
    <div class="ask-foot"><button type="button" class="pill" data-copy>Copy</button></div>`;
}

function plain(ev) {
  const text = ev.paragraphs.map((p) => p.replace(/\[([^\]]+)\]\(#\/album\/[^)]+\)/g, "$1").replace(/\*\*?([^*]+)\*\*?/g, "$1")).join("\n\n");
  const cites = ev.citations.map((c) => `[${c.n}] ${c.cite.replace(/\*/g, "")}${c.pages ? `, ${c.pages}` : ""}${c.href ? ` ${c.href}` : ""}`).join("\n");
  return cites ? `${text}\n\n${cites}` : text;
}

async function copy(ev, b) {
  try { await navigator.clipboard.writeText(plain(ev)); b.textContent = "Copied"; }
  catch { b.textContent = "Copy failed"; }
  setTimeout(() => (b.textContent = "Copy"), 1500);
}

// A time link inside the sheet plays its moment in place, as it does on the page.
sheet.addEventListener("click", (e) => {
  const at = e.target.closest("[data-play]");
  if (at) { const [album, track, t] = at.dataset.play.split("/"); player.play({ album, track, at: parseFloat(t) }); }
  if (e.target.closest("[data-close]")) stopStream();
  const a = e.target.closest("[data-ask-concept]");
  if (a) { e.preventDefault(); openAsk({ route: "concept", concept: a.dataset.askConcept, player: playing() }); }
});

btn.onclick = () => openAsk();
function show() { btn.hidden = !screen(); }
window.addEventListener("hashchange", show);
show();
