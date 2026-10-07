// Light markdown: paragraphs, bullet lists, **bold**, *italic*.
// The glossary pass underlines the first match of each glossary alias per block.

import { esc } from "./util.js";
import { LIB } from "./data.js";

export function inline(s) {
  return esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*(.+?)\*/g, "<i>$1</i>");
}

/* ---------------- glossary pass ---------------- */

let matcher = null; // {re, byAlias} built once from the library's aliases

function getMatcher() {
  if (matcher || !LIB) return matcher;
  const byAlias = new Map();
  for (const c of LIB.concepts) for (const a of c.aliases || []) byAlias.set(String(a).toLowerCase(), c.id);
  if (!byAlias.size) return (matcher = { re: null, byAlias });
  // Longest alias first, so "walking bass" wins over "walking". Whole words only; a hyphen joins words.
  const alts = [...byAlias.keys()].sort((x, y) => y.length - x.length).map((a) => esc(a).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  return (matcher = { re: new RegExp(`(?<![\\w-])(${alts.join("|")})(?![\\w-])`, "gi"), byAlias });
}

// Tags whose text is never glossed.
const SKIP = /^(a|button|code|dfn|h[1-6])$/;

/**
 * Wrap the first match of each glossary entry in this HTML block in <dfn data-term>.
 * `skip` is a concept id that is never underlined (the sheet of that concept).
 */
export function gloss(html, skip) {
  const m = getMatcher();
  if (!m?.re) return html;
  const used = new Set(skip ? [skip] : []);
  const open = [];
  return html.split(/(<[^>]+>)/).map((part) => {
    if (part.startsWith("<")) {
      const tag = /^<\/?\s*([a-z0-9]+)/i.exec(part)?.[1]?.toLowerCase();
      if (tag && SKIP.test(tag)) part.startsWith("</") ? open.pop() : open.push(tag);
      return part;
    }
    if (open.length) return part;
    return part.replace(m.re, (word) => {
      const id = m.byAlias.get(word.toLowerCase());
      if (!id || used.has(id)) return word;
      used.add(id);
      return `<dfn class="term" data-term="${id}" tabindex="0">${word}</dfn>`;
    });
  }).join("");
}

/** Markdown to HTML. Each paragraph and each list item is one block for the glossary pass. */
export function md(s, { skip } = {}) {
  if (!s) return "";
  const li = (l) => `<li>${gloss(inline(l.slice(2)), skip)}</li>`;
  return s.trim().split(/\n\s*\n/).map((block) => {
    const lines = block.split("\n").map((l) => l.trim());
    if (lines.every((l) => l.startsWith("- "))) return `<ul>${lines.map(li).join("")}</ul>`;
    const lead = lines.filter((l) => !l.startsWith("- "));
    const items = lines.filter((l) => l.startsWith("- "));
    return `<p>${gloss(inline(lead.join(" ")), skip)}</p>` + (items.length ? `<ul>${items.map(li).join("")}</ul>` : "");
  }).join("");
}
