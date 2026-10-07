// The sticky now-playing bar. It follows the player on every route. It hides until something
// is loaded, and on the track view of the loaded track, which has its own transport.

import { esc, fmt, ICON } from "./util.js";
import * as player from "./player.js";

const bar = document.getElementById("bar");
bar.innerHTML = `
  <a class="pbar-link" id="pbar-link">
    <img class="pbar-cover" id="pbar-cover" alt="">
    <span class="pbar-text"><span class="pbar-title" id="pbar-title"></span><span class="pbar-sub" id="pbar-sub"></span></span>
    <span class="pbar-back" aria-hidden="true">${ICON.back}</span>
  </a>
  <span class="pbar-time num" id="pbar-time"></span>
  <button class="pbar-play" id="pbar-play" aria-label="Play">${ICON.play}</button>
  <div class="pbar-scrub" id="pbar-scrub"><i id="pbar-fill"></i></div>`;

const $ = (id) => document.getElementById(id);
const link = $("pbar-link"), cover = $("pbar-cover"), title = $("pbar-title"), sub = $("pbar-sub");
const time = $("pbar-time"), playBtn = $("pbar-play"), scrub = $("pbar-scrub"), fill = $("pbar-fill");

const onOwnView = (s) => location.hash.split("?")[0].replace(/^#\/?/, "") === `album/${s.album}/${s.track}`;

// Clip range when a clip plays, else the whole track.
function range(s) {
  return s.clip ? [s.clip.start, s.clip.end] : [0, s.duration || 0];
}

let shownKey = "";
function render() {
  const s = player.now();
  const visible = !!s.track && !onOwnView(s);
  if (bar.hidden === visible) {
    bar.hidden = !visible;
    document.documentElement.style.setProperty("--bar-h", visible ? `${bar.offsetHeight}px` : "0px");
  }
  if (!s.track) return;
  const k = `${s.album}/${s.track}/${s.clip?.key || ""}`;
  if (k !== shownKey) {
    shownKey = k;
    link.href = `#/album/${s.album}/${s.track}`;
    link.setAttribute("aria-label", `Back to the music: ${s.t.title}`);
    cover.src = s.a.record ? `/api/cover/${s.a.record}` : "";
    cover.hidden = !s.a.record;
    title.textContent = s.t.title;
    sub.innerHTML = s.clip ? `<b>Clip</b> · ${esc(s.clip.label)}` : esc(`${s.a.artist} · ${s.a.title}`);
  }
  playBtn.innerHTML = s.paused ? ICON.play : ICON.pause;
  playBtn.setAttribute("aria-label", s.paused ? "Play" : "Pause");
  tick();
}

function tick() {
  const s = player.now();
  if (!s.track || bar.hidden) return;
  const [from, to] = range(s);
  const p = to > from ? Math.min(1, Math.max(0, (s.time - from) / (to - from))) : 0;
  fill.style.width = `${p * 100}%`;
  time.textContent = fmt(s.time);
}

playBtn.onclick = () => player.toggle();

let down = false;
function scrubTo(e) {
  const s = player.now();
  const [from, to] = range(s);
  const r = scrub.getBoundingClientRect();
  player.seek(from + Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * (to - from));
  tick();
}
scrub.addEventListener("pointerdown", (e) => { down = true; scrub.setPointerCapture(e.pointerId); scrubTo(e); });
scrub.addEventListener("pointermove", (e) => { if (down) scrubTo(e); });
scrub.addEventListener("pointerup", () => { down = false; });
scrub.addEventListener("pointercancel", () => { down = false; });

player.subscribe(render);
window.addEventListener("hashchange", render);
window.addEventListener("resize", () => { if (!bar.hidden) document.documentElement.style.setProperty("--bar-h", `${bar.offsetHeight}px`); });
setInterval(tick, 250);
render();
