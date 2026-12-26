// The lines of the board, drawn by the graphics card (trane-a124). As SVG, each move of the camera made the browser
// draw some 460 curves again, and the dotted ones are dear: a zoom ran at 9 frames a second on Marco's laptop. Here
// the curves are one mesh that stays on the card. A move of the camera sends six numbers, and a line keeps its width
// and its dots on the screen at every zoom, also in motion.
// The painter needs a graphics card. Without one (`LinePainter.on` gives null) the board draws the same lines as SVG.
import type { Cam } from './pure';
import type { Place } from './types';

/** One line: its curve (start, control point, end), its colour and its width in px of the screen. */
export interface Line { key: string; kind: 'alike' | 'apart'; q: [Place, Place, Place]; w: number; off: boolean; mem: boolean }
export type Rgb = [number, number, number];
export interface Inks { alike: Rgb; apart: Rgb; off: Rgb; paper: Rgb }

/** The pieces of one curve, and the numbers of one corner of the mesh. */
const PIECES = 24, FLOATS = 14;
/** What a corner belongs to: a full line, a dotted line, a dot at an end. */
const FULL = 0, DOTTED = 1, DOT = 2;
const FADE_MS = 250;
const SOFTWARE = /swiftshader|llvmpipe|softpipe|software|basic render/i;

export const rgb = (hex: string): Rgb => {
  const h = hex.trim().replace('#', ''), f = h.length === 3 ? [...h].map((c) => c + c).join('') : h;
  return [0, 2, 4].map((i) => parseInt(f.slice(i, i + 2), 16) / 255) as Rgb;
};

const inkOf = (l: Line, inks: Inks): Rgb => (l.off ? inks.off : inks[l.kind]);

/** The mesh of the lines, in their order: a later line lies over an earlier one. A line from memory alone is the curve
 * twice, the second one thinner and in the colour of the ground. `was`: the colour a line comes from, for the fade. */
export function lineMesh(lines: Line[], inks: Inks, was: (key: string) => Rgb | undefined = () => undefined): { corners: Float32Array; index: Uint32Array } {
  const strips = lines.reduce((n, l) => n + (l.mem ? 2 : 1), 0);
  const corners = new Float32Array((strips * (PIECES + 1) * 2 + lines.length * 8) * FLOATS), index = new Uint32Array((strips * PIECES + lines.length * 2) * 6);
  let at = 0, i = 0, n = 0;
  // Its place, the direction it moves out to, the side, the length along the curve, half the width, what it is, and the
  // colours of the fade.
  const corner = (x: number, y: number, ox: number, oy: number, u: number, v: number, half: number, what: number, a: Rgb, b: Rgb): void => {
    corners.set([x, y, ox, oy, u, v, half, what, ...a, ...b], at);
    at += FLOATS; n++;
  };
  const quad = (o: number): void => { index.set([o, o + 1, o + 2, o + 1, o + 3, o + 2], i); i += 6; };
  const X = new Float64Array(PIECES + 1), Y = new Float64Array(PIECES + 1), L = new Float64Array(PIECES + 1);
  for (const l of lines) {
    const [a, c, b] = l.q, to = inkOf(l, inks), from = was(l.key) ?? to;
    for (let s = 0; s <= PIECES; s++) {
      const t = s / PIECES, r = 1 - t;
      X[s] = r * r * a[0] + 2 * r * t * c[0] + t * t * b[0];
      Y[s] = r * r * a[1] + 2 * r * t * c[1] + t * t * b[1];
      L[s] = s ? L[s - 1] + Math.hypot(X[s] - X[s - 1], Y[s] - Y[s - 1]) : 0;
    }
    const strip = (half: number, what: number, ca: Rgb, cb: Rgb): void => {
      for (let s = 0; s <= PIECES; s++) {
        const t = s / PIECES, dx = (1 - t) * (c[0] - a[0]) + t * (b[0] - c[0]), dy = (1 - t) * (c[1] - a[1]) + t * (b[1] - c[1]), d = Math.hypot(dx, dy) || 1;
        // The length counts from the middle of the curve, so the dots stay centred on it while the zoom changes.
        for (const side of [-1, 1]) corner(X[s], Y[s], (-dy / d) * side, (dx / d) * side, side, L[s] - L[PIECES] / 2, half, what, ca, cb);
        if (s < PIECES) quad(n - 2);
      }
    };
    strip(l.w / 2, l.kind === 'apart' ? DOTTED : FULL, from, to);
    if (l.mem) strip((l.w - 2.6) / 2, l.kind === 'apart' ? DOTTED : FULL, inks.paper, inks.paper);
    for (const p of [a, b]) {
      const o = n;
      for (const [ox, oy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) corner(p[0], p[1], ox, oy, ox, oy, (l.w + 5) / 2, DOT, from, to);
      quad(o);
    }
  }
  return { corners, index };
}

const VERTEX = `#version 300 es
in vec2 place; in vec2 dir; in vec4 part; in vec3 was; in vec3 ink;
uniform vec3 cam; uniform vec2 win; uniform float fade;
out vec2 at; flat out vec2 kind; out vec3 colour;
void main() {
  float reach = part.z + 1.;                                  // one px more, for the soft edge
  vec2 s = place * cam.z + cam.xy + dir * reach;
  at = vec2(part.x * reach, part.w > 1.5 ? part.y * reach : part.y * cam.z);
  kind = part.zw; colour = mix(was, ink, fade);
  gl_Position = vec4(s.x / win.x * 2. - 1., 1. - s.y / win.y * 2., 0., 1.);
}`;
// A dot each 9 px of the screen.
const FRAGMENT = `#version 300 es
precision highp float;
in vec2 at; flat in vec2 kind; in vec3 colour;
uniform float dpr;
out vec4 px;
void main() {
  float d = kind.y > 1.5 ? length(at) : kind.y > .5 ? length(vec2(at.x, mod(at.y + 4.5, 9.) - 4.5)) : abs(at.x);
  float a = clamp((kind.x - d) * dpr + .5, 0., 1.);
  px = vec4(colour * a, a);
}`;

export class LinePainter {
  private readonly at: Record<'cam' | 'win' | 'fade' | 'dpr', WebGLUniformLocation | null>;
  private count = 0;
  private cam: Cam = { x: 0, y: 0, k: 1 };
  private inks = new Map<string, Rgb>();
  private fade = 1;
  private fading = 0;

  /** A painter on this canvas. Null: the machine has no graphics card for it. `lost`: the card went away later. */
  static on(canvas: HTMLCanvasElement, tokens: Inks, still: boolean, lost: () => void): LinePainter | null {
    const gl = canvas.getContext('webgl2', { antialias: false, failIfMajorPerformanceCaveat: true });
    if (!gl) return null;
    // Chrome gives a WebGL drawn by the processor in spite of the flag. That is slower than the SVG: only its name tells.
    const info = gl.getExtension('WEBGL_debug_renderer_info');
    if (info && SOFTWARE.test(String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)))) { gl.getExtension('WEBGL_lose_context')?.loseContext(); return null; }
    try { return new LinePainter(canvas, gl, tokens, still, lost); } catch (e) { console.warn(e); return null; }
  }

  private constructor(private readonly canvas: HTMLCanvasElement, private readonly gl: WebGL2RenderingContext, private readonly tokens: Inks, private readonly still: boolean, private readonly lost: () => void) {
    const program = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]] as const) {
      const shader = gl.createShader(type)!;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(`The lines of the board: ${gl.getProgramInfoLog(program)}`);
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    let from = 0;
    for (const [name, size] of [['place', 2], ['dir', 2], ['part', 4], ['was', 3], ['ink', 3]] as const) {
      const l = gl.getAttribLocation(program, name);
      gl.enableVertexAttribArray(l);
      gl.vertexAttribPointer(l, size, gl.FLOAT, false, FLOATS * 4, from * 4);
      from += size;
    }
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    const u = (name: string): WebGLUniformLocation | null => gl.getUniformLocation(program, name);
    this.at = { cam: u('cam'), win: u('win'), fade: u('fade'), dpr: u('dpr') };
    canvas.addEventListener('webglcontextlost', this.lost);
  }

  /** The lines changed: other places, or other colours. A line that changes its colour fades to the new one. */
  set(lines: Line[]): void {
    const gl = this.gl, before = this.inks;
    this.inks = new Map(lines.map((l) => [l.key, inkOf(l, this.tokens)]));
    const { corners, index } = lineMesh(lines, this.tokens, (key) => before.get(key));
    gl.bufferData(gl.ARRAY_BUFFER, corners, gl.DYNAMIC_DRAW);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, index, gl.DYNAMIC_DRAW);
    this.count = index.length;
    const turns = !this.still && lines.some((l) => { const c = before.get(l.key); return c && c !== this.inks.get(l.key); });
    cancelAnimationFrame(this.fading);
    this.fade = turns ? 0 : 1;
    if (turns) {
      const t0 = performance.now();
      const step = (t: number): void => {
        this.fade = Math.max(0, Math.min(1, (t - t0) / FADE_MS));
        this.draw();
        if (this.fade < 1) this.fading = requestAnimationFrame(step);
      };
      this.fading = requestAnimationFrame(step);
    }
    this.draw();
  }

  /** Draw the lines where the camera stands. The canvas is the window. */
  draw(cam: Cam = this.cam): void {
    this.cam = cam;
    const gl = this.gl, c = this.canvas, dpr = devicePixelRatio || 1, w = Math.round(innerWidth * dpr), h = Math.round(innerHeight * dpr);
    if (c.width !== w || c.height !== h) {
      c.width = w; c.height = h;
      c.style.width = `${innerWidth}px`; c.style.height = `${innerHeight}px`;
      gl.viewport(0, 0, w, h);
    }
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform3f(this.at.cam, cam.x, cam.y, cam.k);
    gl.uniform2f(this.at.win, innerWidth, innerHeight);
    gl.uniform1f(this.at.fade, this.fade);
    gl.uniform1f(this.at.dpr, dpr);
    gl.drawElements(gl.TRIANGLES, this.count, gl.UNSIGNED_INT, 0);
  }

  drop(): void {
    cancelAnimationFrame(this.fading);
    this.canvas.removeEventListener('webglcontextlost', this.lost);
    this.gl.getExtension('WEBGL_lose_context')?.loseContext();
  }
}
