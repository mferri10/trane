import { app, esc, fmt, ICON } from "../util.js";
import { LIB } from "../data.js";
import { md } from "../md.js";
import { chipsHTML } from "../concepts.js";
import * as player from "../player.js";

/** A thread: one concept across the albums, clip after clip, in recording order. */
export async function threadView(id) {
  const th = (LIB.threads || []).find((x) => x.id === id);
  if (!th) return void location.replace("#/");
  document.title = `${th.title} · Trane`;
  const albumOf = (aid) => LIB.albums.find((a) => a.id === aid) || { id: aid, title: aid, artist: "", tracks: [] };
  const clips = th.clips.map((c) => {
    const a = albumOf(c.album);
    return { c, a, title: a.tracks.find((t) => t.id === c.track)?.title || c.track };
  });

  app.innerHTML = `<div class="wrap">
    <div class="topbar"><a class="back" href="#/">← Trane</a></div>
    <div class="pair-head"><div class="years">Thread · ${clips.length} clips</div><h1>${esc(th.title)}</h1>
      ${th.intro ? `<div class="md">${md(th.intro)}</div>` : ""}</div>
    <button class="both" id="all">Play the thread</button>
    <ol class="thread">${clips.map((m, i) => `
      <li class="side tclip" data-i="${i}">
        <div class="lab"><span class="letter">${m.a.year || ""}</span><span class="num muted">${fmt(m.c.start)}–${fmt(m.c.end)}</span></div>
        <div class="tclip-row">
          <button class="tbtn play" aria-label="Play from clip ${i + 1}">${ICON.play}</button>
          <div><div class="who">${esc(m.c.label || m.title)}</div>
            <a class="src" href="#/album/${m.a.id}/${m.c.track}?t=${m.c.start}">${esc(m.a.artist)} · ${esc(m.a.title)} · ${esc(m.title)} →</a></div>
        </div>
        <div class="tclip-bar"><i></i></div>
        <div class="md tclip-line">${md(m.c.line)}</div>
      </li>`).join("")}</ol>
    <div class="chips" style="margin:16px 0 64px">${chipsHTML([th.concept])}</div>
  </div>`;

  // Each clip is a clip on the one player. Play on a card plays the thread from that clip on.
  const cards = [...app.querySelectorAll(".tclip")];
  const clipOf = ({ c }, i) => ({ album: c.album, track: c.track, clip: { key: `thread:${id}:${i}`, start: c.start, end: c.end, label: `${th.title} · ${c.label}` } });
  const from = (i) => player.chain(clips.slice(i).map((m, j) => clipOf(m, i + j)));
  const loaded = () => cards.findIndex((_, i) => player.now().clip?.key === `thread:${id}:${i}`);
  cards.forEach((card, i) => {
    card.querySelector(".play").onclick = () => (loaded() === i ? player.toggle() : from(i));
  });
  app.querySelector("#all").onclick = () => from(0);

  let raf;
  const loop = () => {
    const s = player.now(), active = loaded();
    cards.forEach((card, i) => {
      const { c } = clips[i], on = i === active;
      card.classList.toggle("playing", on && !s.paused);
      card.querySelector(".play").innerHTML = on && !s.paused ? ICON.pause : ICON.play;
      const share = on ? Math.min(1, Math.max(0, (s.time - c.start) / (c.end - c.start))) : 0;
      card.querySelector(".tclip-bar i").style.width = `${share * 100}%`;
    });
    raf = requestAnimationFrame(loop);
  };
  raf = requestAnimationFrame(loop);
  return () => cancelAnimationFrame(raf);
}
