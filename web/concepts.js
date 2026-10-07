// Concept chips and the concept bottom sheet.

import { esc, fmt } from "./util.js";
import { LIB, album, concept } from "./data.js";
import { inline, md } from "./md.js";

const sheet = document.getElementById("sheet");
const sheetBody = document.getElementById("sheet-body");

export function chipsHTML(ids) {
  return (ids || []).map((id) => concept(id)).filter(Boolean)
    .map((c) => `<button class="chip" data-concept="${c.id}">${esc(c.name)}</button>`).join("");
}

export async function openConcept(id) {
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

export function closeSheet() { sheet.hidden = true; document.body.style.overflow = ""; }
sheet.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeSheet(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });
