// Concept chips, the glossary tooltip, and the concept bottom sheet. The full page is views/concept.js.

import { esc, fmt, ICON } from "./util.js";
import { LIB, album, concept } from "./data.js";
import { inline, md, gloss } from "./md.js";
import * as player from "./player.js";

const sheet = document.getElementById("sheet");
const sheetBody = document.getElementById("sheet-body");

export function chipsHTML(ids) {
  return (ids || []).map((id) => concept(id)).filter(Boolean)
    .map((c) => `<button class="chip" data-concept="${c.id}">${esc(c.name)}</button>`).join("");
}

/** Play a concept's clip through the one player. */
function hear(c) {
  const k = c.clip;
  player.play({ album: k.album, track: k.track, clip: { key: `concept:${c.id}`, start: k.start, end: k.end, label: k.label || c.name } });
}
export const hearHTML = (c) => (c.clip ? `<button class="hear" data-hear="${c.id}">${ICON.play}<span>Hear it</span><small>${esc(c.clip.label || "")}</small></button>` : "");

/* ---------------- sheet ---------------- */

export async function openConcept(id) {
  const c = concept(id);
  if (!c) return;
  hideTip();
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
    <a class="sheet-page" href="#/concept/${c.id}" data-close>Open the page →</a>
    <button type="button" class="sheet-page sheet-ask" data-ask-concept="${c.id}">Ask more →</button>
    ${hearHTML(c)}
    <div class="md">${md(c.body, { skip: id })}</div>
    ${c.listen ? `<div class="box"><div class="caps">Listen for</div><div>${gloss(inline(c.listen), id)}</div></div>` : ""}
    ${c.later ? `<div class="box"><div class="caps">Where it goes next</div><div>${gloss(inline(c.later), id)}</div></div>` : ""}
    ${uses.length ? `<div class="used"><div class="caps muted" style="font-size:12px">In the notes</div>${uses.map((u) => `<a href="${u.href}" data-close>${esc(u.label)}</a>`).join("")}</div>` : ""}`;
  sheet.hidden = false;
  document.body.style.overflow = "hidden";
}

export function closeSheet() { sheet.hidden = true; document.body.style.overflow = ""; }
sheet.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeSheet(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { hideTip(); closeSheet(); } });

/* ---------------- glossary tooltip ---------------- */
// Hover (mouse) or first tap (touch) shows the tooltip. A tap on the same term while its
// tooltip is open, or a click with a mouse, opens the sheet.

const tip = document.createElement("div");
tip.className = "tip";
tip.setAttribute("role", "tooltip");
tip.hidden = true;
document.body.appendChild(tip);
let tipFor = null; // the <dfn> the tooltip belongs to
let hoverTimer = null;

function showTip(el) {
  const c = concept(el.dataset.term);
  if (!c) return;
  tipFor = el;
  tip.innerHTML = `<div class="tip-name">${esc(c.name)}</div><div class="tip-short">${inline(c.short)}</div>
    <div class="tip-actions">${hearHTML(c)}<button class="tip-more" data-more="${c.id}">More →</button></div>`;
  tip.hidden = false;
  place(el);
}

function place(el) {
  const r = el.getBoundingClientRect();
  const gutter = 16, w = Math.min(320, window.innerWidth - 2 * gutter);
  tip.style.width = `${w}px`;
  const left = Math.min(Math.max(gutter, r.left + r.width / 2 - w / 2), window.innerWidth - gutter - w);
  const below = r.bottom + 8, h = tip.offsetHeight;
  const top = below + h > window.innerHeight - gutter && r.top - 8 - h > gutter ? r.top - 8 - h : below;
  tip.style.left = `${left + window.scrollX}px`;
  tip.style.top = `${top + window.scrollY}px`;
}

function hideTip() { tip.hidden = true; tipFor = null; }

const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");

document.addEventListener("click", (e) => {
  const hearBtn = e.target.closest("[data-hear]");
  if (hearBtn) { e.preventDefault(); hear(concept(hearBtn.dataset.hear)); return; }
  const more = e.target.closest("[data-more]");
  if (more) { e.preventDefault(); openConcept(more.dataset.more); return; }
  const term = e.target.closest("dfn[data-term]");
  if (term) {
    e.preventDefault();
    if (tipFor === term || finePointer.matches) openConcept(term.dataset.term);
    else showTip(term);
    return;
  }
  if (!e.target.closest(".tip")) hideTip();
});
document.addEventListener("keydown", (e) => {
  const term = e.target.closest?.("dfn[data-term]");
  if (term && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); tipFor === term ? openConcept(term.dataset.term) : showTip(term); }
});
document.addEventListener("mouseover", (e) => {
  if (!finePointer.matches) return;
  const term = e.target.closest("dfn[data-term]");
  if (term) { clearTimeout(hoverTimer); if (tipFor !== term) hoverTimer = setTimeout(() => showTip(term), 150); return; }
  if (e.target.closest(".tip")) { clearTimeout(hoverTimer); return; }
  if (tipFor) { clearTimeout(hoverTimer); hoverTimer = setTimeout(hideTip, 250); }
});
window.addEventListener("hashchange", hideTip);
window.addEventListener("resize", () => tipFor && place(tipFor));
