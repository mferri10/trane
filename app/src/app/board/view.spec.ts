import { describe, expect, it } from 'vitest';
import { UNIT } from './layout';
import { K, atOf, centreOf, centreOn, fitScale, focusPoint, levelOf, parseView, splitAt, viewQuery } from './view';

describe('levels', () => {
  it('splits the scale half way between the authored scales', () => {
    expect(levelOf(0.4)).toBe('decade');
    expect(levelOf(1.99)).toBe('decade');
    expect(levelOf(2)).toBe('stop');
    expect(levelOf(K.stop)).toBe('stop');
    expect(levelOf(4)).toBe('record');
    expect(levelOf(K.record)).toBe('record');
    expect(levelOf(6)).toBe('track');
    expect(levelOf(9)).toBe('track');
  });
});

describe('the URL codec', () => {
  it('reads z, at and the pane stack, with the decade as the default', () => {
    expect(parseView({})).toEqual({ z: 'decade', at: null, p: [] });
    expect(parseView({ z: 'stop', at: 'kind-of-blue', p: 'stop,theory' })).toEqual({ z: 'stop', at: 'kind-of-blue', p: ['stop', 'theory'] });
    expect(parseView({ z: 'bogus', at: '' }).z).toBe('decade');
  });
  it('writes the query back, without an empty p', () => {
    expect(viewQuery({ z: 'record', at: 'kind-of-blue', p: [] })).toEqual({ z: 'record', at: 'kind-of-blue', p: null });
    expect(viewQuery({ z: 'track', at: 'kind-of-blue:so-what', p: ['text:intro'] })).toEqual({ z: 'track', at: 'kind-of-blue:so-what', p: 'text:intro' });
  });
  it('names a track as album/track', () => {
    expect(atOf('kind-of-blue')).toBe('kind-of-blue');
    expect(atOf('kind-of-blue', 'so-what')).toBe('kind-of-blue:so-what');
    expect(splitAt('kind-of-blue:so-what')).toEqual({ record: 'kind-of-blue', track: 'so-what' });
    expect(splitAt('1959')).toEqual({ record: '1959', track: null });
    expect(splitAt(null)).toEqual({ record: null, track: null });
  });
});

describe('transforms', () => {
  it('centres a board point and reads it back', () => {
    const t = centreOn(3, 1.5, 3, 1000, 800);
    expect(t).toEqual({ x: 500 - 3 * UNIT * 3, y: 400 - 1.5 * UNIT * 3, k: 3 });
    expect(centreOf(t, 1000, 800)).toEqual({ x: 3, y: 1.5 });
  });
  it('centres a stop on the classic and its cousin, any other cell on itself', () => {
    const n = { x: 2, y: 0, w: 1, h: 1, row: 0 };
    expect(focusPoint(n, 'decade')).toEqual({ x: 2.5, y: 0.5 });
    expect(focusPoint(n, 'stop')).toEqual({ x: 2.5, y: 1.05 });
    expect(focusPoint({ ...n, row: 1 }, 'stop')).toEqual({ x: 2.5, y: 0.5 });
  });
  it('shows the top of a cell taller than the viewport', () => {
    const n = { x: 2, y: 3, w: 1, h: 1.2, row: 0 };
    expect(focusPoint(n, 'track', 0.8).y).toBeCloseTo(3.37);
    expect(focusPoint(n, 'stop', 2).y).toBeCloseTo(3.97);
    expect(focusPoint(n, 'record', 4).y).toBeCloseTo(3.6);
  });
  it('fits the board in the viewport, never above 1 and never under the floor', () => {
    expect(fitScale(16, 4.5, 1920, 1000)).toBe(1);
    expect(fitScale(16, 4.5, 960, 1000)).toBeCloseTo(0.5);
    expect(fitScale(16, 4.5, 300, 600)).toBe(0.3);
  });
});
