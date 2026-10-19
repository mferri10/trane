import { describe, expect, it } from 'vitest';
import { UNIT } from './layout';
import { FIT_MAX, SCALE_EXTENT, atOf, centreOf, centreOn, fitScale, fitTransform, fmtK, formatOpen, parseOpen, parseView, splitAt, toggleOpen, viewQuery } from './view';

describe('the URL codec', () => {
  it('reads at, k, the open branches, the threads on and the pane stack', () => {
    expect(parseView({})).toEqual({ at: null, k: null, open: [], on: [], p: [] });
    expect(parseView({ at: 'kind-of-blue', k: '2.1', open: 'kind-of-blue:tracks,giant-steps:sources', on: 'the-vamp,the-break', p: 'stop:kind-of-blue,theory:kind-of-blue' }))
      .toEqual({ at: 'kind-of-blue', k: 2.1, open: [{ node: 'kind-of-blue', action: 'tracks' }, { node: 'giant-steps', action: 'sources' }], on: ['the-vamp', 'the-break'], p: ['stop:kind-of-blue', 'theory:kind-of-blue'] });
    expect(parseView({ k: 'big', at: '' })).toMatchObject({ at: null, k: null });
    expect(parseView({ k: '-1' }).k).toBeNull();
  });
  it('drops an open entry with no node or an unknown action, and keeps a colon in the node', () => {
    expect(parseOpen('kind-of-blue:so-what:tracks,:tracks,x:bogus')).toEqual([{ node: 'kind-of-blue:so-what', action: 'tracks' }]);
    expect(formatOpen([])).toBeNull();
    expect(formatOpen([{ node: 'a', action: 'sources' }])).toBe('a:sources');
  });
  it('writes the query back, with only what is set', () => {
    expect(viewQuery({ at: 'kind-of-blue', k: null, open: [], on: [], p: [] })).toEqual({ at: 'kind-of-blue', k: null, open: null, on: null, p: null });
    expect(viewQuery({ at: 'kind-of-blue:so-what', k: 2.123, open: [{ node: 'kind-of-blue', action: 'tracks' }], on: ['the-vamp'], p: ['text:intro'] }))
      .toEqual({ at: 'kind-of-blue:so-what', k: '2.12', open: 'kind-of-blue:tracks', on: 'the-vamp', p: 'text:intro' });
    expect(fmtK(0.6789)).toBe('0.68');
    expect(fmtK(1)).toBe('1');
  });
  it('names a track as record:track', () => {
    expect(atOf('kind-of-blue')).toBe('kind-of-blue');
    expect(atOf('kind-of-blue', 'so-what')).toBe('kind-of-blue:so-what');
    expect(splitAt('kind-of-blue:so-what')).toEqual({ record: 'kind-of-blue', track: 'so-what' });
    expect(splitAt('1959')).toEqual({ record: '1959', track: null });
    expect(splitAt(null)).toEqual({ record: null, track: null });
  });
  it('toggles a branch', () => {
    const open = toggleOpen([], 'a', 'tracks');
    expect(open).toEqual([{ node: 'a', action: 'tracks' }]);
    expect(toggleOpen(open, 'a', 'sources')).toHaveLength(2);
    expect(toggleOpen(open, 'a', 'tracks')).toEqual([]);
  });
});

describe('transforms', () => {
  it('centres a board point and reads it back', () => {
    const t = centreOn(3, 1.5, 3, 1000, 800);
    expect(t).toEqual({ x: 500 - 3 * UNIT * 3, y: 400 - 1.5 * UNIT * 3, k: 3 });
    expect(centreOf(t, 1000, 800)).toEqual({ x: 3, y: 1.5 });
  });
  it('fits the board in the viewport, never above the ceiling and never under the floor', () => {
    expect(fitScale(16, 4.5, 1920, 1000)).toBe(1);
    expect(fitScale(16, 4.5, 960, 1000)).toBeCloseTo(0.5);
    expect(fitScale(16, 4.5, 100, 600)).toBe(SCALE_EXTENT[0]);
    expect(fitScale(2, 1, 1000, 1000, SCALE_EXTENT[0], 3)).toBe(3);
  });
  it('fits a box, padded, centred, no closer than the ceiling', () => {
    const t = fitTransform({ x: 2, y: 2, w: 2.5, h: 3 }, 1400, 900);
    expect(t.k).toBeCloseTo(900 / (3.5 * UNIT));
    expect(centreOf(t, 1400, 900).x).toBeCloseTo(3.25);
    expect(centreOf(t, 1400, 900).y).toBeCloseTo(3.5);
    expect(fitTransform({ x: 0, y: 0, w: 0.5, h: 0.5 }, 1400, 900).k).toBe(FIT_MAX);
    expect(fitTransform({ x: 0, y: 0, w: 20, h: 13 }, 1400, 900, 0, 1).k).toBeCloseTo(Math.min(1400 / (20 * UNIT), 900 / (13 * UNIT)));
  });
});
