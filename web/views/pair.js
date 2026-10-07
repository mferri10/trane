import { app, esc, fmt, ICON } from "../util.js";
import { LIB, album, analysis } from "../data.js";
import { inline, md } from "../md.js";
import { chipsHTML } from "../concepts.js";
import { VIZ_H, drawViz, bindScrub } from "../viz.js";
import { homeView } from "./home.js";

export async function pairView(id) {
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
  return () => { cancelAnimationFrame(raf); audio.pause(); audio.src = ""; };
}
