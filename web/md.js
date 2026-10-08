// Light markdown: paragraphs, bullet lists, **bold**, *italic*, [links](https://…), time links and [^n] notes.
// The glossary pass underlines the first match of each glossary alias per block.

import { esc, fmt } from "./util.js";
import { LIB } from "./data.js";

const bi = (s) => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*(.+?)\*/g, "<i>$1</i>");
// [label](url): http and https only. One level of parentheses inside the URL, as in Wikipedia titles.
const LINK = /\[([^\]^][^\]]*)\]\((https?:\/\/(?:[^\s()]|\([^\s()]*\))+)\)/g;
const MARK = /\[\^([^\]\s]+)\]/g;
// [label](#/album/<album>/<track>?t=<s>): a moment. The label plays it in place; the arrow opens the track there.
const TIME = /\[([^\]^][^\]]*)\]\(#\/album\/([\w-]+)\/([\w-]+)\?t=([\d.]+)\)/g;
const timeLink = (label, album, track, t) =>
  `<button class="at-play" data-play="${album}/${track}/${t}">${bi(label)}<span class="at-t num">${fmt(+t)}</span></button>` +
  `<a class="at-open" href="#/album/${album}/${track}?t=${t}" aria-label="Open the track at ${fmt(+t)}">↗</a>`;

/**
 * One line of light markdown to HTML. Links open in a new tab.
 * `notes` (from md()) turns a [^n] marker into a superscript link; an unknown marker stays text.
 */
export function inline(s, notes) {
  const held = [];
  const hold = (html) => `\u0000${held.push(html) - 1}\u0000`;
  let out = esc(s)
    .replace(TIME, (_, label, album, track, t) => hold(timeLink(label, album, track, t)))
    .replace(LINK, (_, label, url) => hold(`<a href="${url}" target="_blank" rel="noopener">${bi(label)}</a>`));
  if (notes) out = out.replace(MARK, (raw, key) => {
    const n = notes.ref(key);
    return n ? hold(n) : raw;
  });
  return bi(out).replace(/\u0000(\d+)\u0000/g, (_, i) => held[i]);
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
const SKIP = /^(a|button|code|dfn|sup|h[1-6])$/;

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

/* ---------------- notes ---------------- */

let seq = 0; // one id prefix per md() call, so two texts on one page never share a note id

const DEF = /^\[\^([^\]\s]+)\]:\s*(.*)$/;

/** Note definitions ([^n]: text) collected from the trailing blocks. Numbers follow the order of first reference. */
function noteSet(defs) {
  const pre = `n${++seq}`;
  const order = [];
  return {
    ref(key) {
      if (!defs.has(key)) return null;
      defs.get(key).used = true;
      let i = order.indexOf(key);
      const first = i < 0;
      if (first) i = order.push(key) - 1;
      const n = i + 1;
      return `<sup class="fn"><a href="#${pre}-${n}" data-fn="${pre}-${n}"${first ? ` id="${pre}-r${n}"` : ""}>${n}</a></sup>`;
    },
    html(skip) {
      for (const k of defs.keys()) if (!order.includes(k)) order.push(k);
      if (!order.length) return "";
      const li = order.map((k, i) => {
        const n = i + 1;
        const back = defs.get(k).used ? ` <a class="fn-back" href="#${pre}-r${n}" data-fn="${pre}-r${n}" aria-label="Back to the text">↩</a>` : "";
        return `<li id="${pre}-${n}">${gloss(inline(defs.get(k).text), skip)}${back}</li>`;
      });
      return `<section class="notes"><div class="caps">Notes</div><ol>${li.join("")}</ol></section>`;
    },
  };
}

/** Markdown to HTML. Each paragraph and each list item is one block for the glossary pass. */
export function md(s, { skip } = {}) {
  if (!s) return "";
  const blocks = s.trim().split(/\n\s*\n/);
  // Note definitions: every block that starts with "[^n]:". A line that is not a definition continues the one above.
  const defs = new Map();
  const body = blocks.filter((block) => {
    const lines = block.split("\n").map((l) => l.trim());
    if (!DEF.test(lines[0])) return true;
    let cur = null;
    for (const l of lines) {
      const m = DEF.exec(l);
      if (m) defs.set(m[1], (cur = { text: m[2], used: false }));
      else cur.text += " " + l;
    }
    return false;
  });
  const notes = defs.size ? noteSet(defs) : null;
  const line = (l) => gloss(inline(l, notes), skip);
  const li = (l) => `<li>${line(l.slice(2))}</li>`;
  return body.map((block) => {
    const lines = block.split("\n").map((l) => l.trim());
    if (lines.every((l) => l.startsWith("- "))) return `<ul>${lines.map(li).join("")}</ul>`;
    const lead = lines.filter((l) => !l.startsWith("- "));
    const items = lines.filter((l) => l.startsWith("- "));
    return `<p>${line(lead.join(" "))}</p>` + (items.length ? `<ul>${items.map(li).join("")}</ul>` : "");
  }).join("") + (notes ? notes.html(skip) : "");
}
