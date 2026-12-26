import { lineMesh, rgb } from './lines';
import type { Inks, Line } from './lines';

const inks: Inks = { alike: [0, 0, 1], apart: [0, 0, 0], off: [0.5, 0.5, 0.5], paper: [1, 1, 1] };
const line = (o: Partial<Line> = {}): Line => ({ key: 'a|b|alike', kind: 'alike', q: [[0, 0], [50, 40], [100, 0]], w: 2, off: false, mem: false, ...o });
/** The corners of the mesh, 14 numbers each. */
const corners = (m: { corners: Float32Array }): number[][] => Array.from({ length: m.corners.length / 14 }, (_, i) => [...m.corners.slice(i * 14, i * 14 + 14)]);

describe('the mesh of the lines', () => {
  it('fills its arrays, and every corner it names exists', () => {
    for (const lines of [[], [line()], [line(), line({ mem: true, kind: 'apart', w: 5 })]]) {
      const m = lineMesh(lines, inks), all = corners(m);
      expect(Math.max(-1, ...m.index)).toBe(all.length - 1);
      expect(all.every((c) => c[6] > 0)).toBe(true);              // a corner with no width was never written
    }
  });
  it('runs from one end of the curve to the other, and counts its length from the middle', () => {
    const all = corners(lineMesh([line()], inks)).filter((c) => c[7] === 0), a = all[0], b = all.at(-1)!;
    expect(a.slice(0, 2)).toEqual([0, 0]);
    expect(b.slice(0, 2)).toEqual([100, 0]);
    expect(a[5]).toBeCloseTo(-b[5], 3);
    expect(b[5] - a[5]).toBeGreaterThan(100);                     // longer than the straight way
  });
  it('draws a line from memory alone twice: the second one thinner, in the colour of the ground', () => {
    const all = corners(lineMesh([line({ mem: true, w: 5 })], inks)).filter((c) => c[7] === 0);
    expect(all[0][6]).toBeCloseTo(2.5);
    expect(all.at(-1)![6]).toBeCloseTo(1.2);
    expect(all.at(-1)!.slice(11)).toEqual([1, 1, 1]);
  });
  it('fades from the colour a line had', () => {
    const c = corners(lineMesh([line({ off: true })], inks, () => inks.alike))[0];
    expect(c.slice(8, 11)).toEqual([0, 0, 1]);
    expect(c.slice(11)).toEqual([0.5, 0.5, 0.5]);
  });
  it('reads the colour tokens', () => {
    expect(rgb(' #fff')).toEqual([1, 1, 1]);
    expect(rgb('#0a7c95').map((v) => Math.round(v * 255))).toEqual([10, 124, 149]);
  });
});
