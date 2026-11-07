import { describe, expect, it } from 'vitest';
import { UrlSegment } from '@angular/router';
import { albumMatcher, albumUrl, beltOrder, openTab, stepTab, swipeDir } from './album-pure';
import type { Excerpt } from '../core/types';

const segs = (...p: string[]) => p.map((x) => new UrlSegment(x, {}));
const ex = (id: string, track?: string, t?: number): Excerpt => ({ id, why: '', quote: '', cite: '', concepts: [], track, t });

describe('albumMatcher', () => {
  it('takes the album alone and the album with a track', () => {
    expect(albumMatcher(segs('album', 'kind-of-blue'))?.posParams?.['album'].path).toBe('kind-of-blue');
    expect(albumMatcher(segs('album', 'kind-of-blue'))?.posParams?.['track']).toBeUndefined();
    expect(albumMatcher(segs('album', 'kind-of-blue', 'so-what'))?.posParams?.['track'].path).toBe('so-what');
  });
  it('leaves every other path alone', () => {
    expect(albumMatcher(segs('album'))).toBeNull();
    expect(albumMatcher(segs('stops', 'kind-of-blue'))).toBeNull();
    expect(albumMatcher(segs('album', 'a', 'b', 'c'))).toBeNull();
  });
});

describe('albumUrl', () => {
  it('names the track in view, keeps the panes and drops the landing time', () => {
    expect(albumUrl('kob', 'so-what', 'concept:modal')).toEqual({ commands: ['/album', 'kob', 'so-what'], queryParams: { p: 'concept:modal', t: null } });
    expect(albumUrl('kob', null)).toEqual({ commands: ['/album', 'kob'], queryParams: { p: null, t: null } });
  });
});

describe('beltOrder', () => {
  const items = [ex('g1'), ex('a1', 'a'), ex('b-late', 'b', 300), ex('b-early', 'b', 10), ex('b-free', 'b'), ex('g2'), ex('c1', 'c')];
  it('is the album order when nothing of the album plays', () => {
    expect(beltOrder(items, null).map((e) => e.id)).toEqual(items.map((e) => e.id));
  });
  it('puts the playing track first, from the playhead on, then the general ones, then the rest', () => {
    expect(beltOrder(items, { track: 'b', t: 100 }).map((e) => e.id)).toEqual(['b-late', 'b-free', 'b-early', 'g1', 'g2', 'a1', 'c1']);
    expect(beltOrder(items, { track: 'b', t: 0 }).map((e) => e.id)).toEqual(['b-early', 'b-late', 'b-free', 'g1', 'g2', 'a1', 'c1']);
  });
  it('loses no excerpt and adds none', () => {
    expect(beltOrder(items, { track: 'a', t: 0 })).toHaveLength(items.length);
  });
});

describe('openTab', () => {
  const tracks = [{ id: 'so-what' }, { id: 'blue-in-green' }];
  it('opens the track the URL names, else the intro', () => {
    expect(openTab(tracks, 'blue-in-green')).toBe('blue-in-green');
    expect(openTab(tracks, undefined)).toBeNull();
    expect(openTab(tracks, 'gone')).toBeNull();
  });
});

describe('stepTab', () => {
  const tracks = [{ id: 'a' }, { id: 'b' }];
  it('steps from the intro through the tracks, and stops at either end', () => {
    expect(stepTab(tracks, null, 1)).toBe('a');
    expect(stepTab(tracks, 'a', 1)).toBe('b');
    expect(stepTab(tracks, 'a', -1)).toBeNull();
    expect(stepTab(tracks, 'b', 1)).toBeUndefined();
    expect(stepTab(tracks, null, -1)).toBeUndefined();
  });
});

describe('swipeDir', () => {
  it('needs 60 px across, twice as far across as down', () => {
    expect(swipeDir(-80, 10)).toBe(-1);
    expect(swipeDir(80, -20)).toBe(1);
    expect(swipeDir(50, 0)).toBe(0);
    expect(swipeDir(-80, 50)).toBe(0);
  });
});
