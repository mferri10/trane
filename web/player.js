// Audio output shared across views. For now: the click track.

let audioCtx = null;
export function blip(accent) {
  audioCtx ??= new (window.AudioContext || window.webkitAudioContext)();
  const o = audioCtx.createOscillator(), g = audioCtx.createGain(), t = audioCtx.currentTime;
  o.frequency.value = accent ? 1760 : 1175;
  g.gain.setValueAtTime(accent ? 0.35 : 0.12, t);
  g.gain.exponentialRampToValueAtTime(0.0001, t + 0.06);
  o.connect(g).connect(audioCtx.destination); o.start(t); o.stop(t + 0.07);
}
