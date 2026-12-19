import { firstSentence, pathChange, pathClipKey, pathKind, pathMark, pathSpan } from './path-pure';

describe('the paths', () => {
  it('names the kind of a path', () => {
    expect(pathKind('player')).toBe('One player');
    expect(pathKind('measure')).toBe('One measure');
    expect(pathKind('other')).toBe('A path');
  });

  it('counts the clips and spans the years', () => {
    expect(pathSpan({ steps: 5, from: 1953, to: 1960 })).toBe('5 clips · 1953–1960');
    expect(pathSpan({ steps: 4, from: 1956, to: 1956 })).toBe('4 clips · 1956');
    expect(pathSpan({ steps: 1, from: null, to: null })).toBe('1 clip');
  });

  it('keys a mark by the path and the track, not by the place', () => {
    expect(pathMark('term-vamp', 'kind-of-blue/so-what')).toBe('term-vamp/kind-of-blue/so-what');
    expect(pathClipKey('term-vamp', 'kind-of-blue/so-what')).toBe('path:term-vamp:kind-of-blue/so-what');
  });

  it('says when a path changed and how many clips are new', () => {
    expect(pathChange({ created: '2026-12-19', changed: '2026-12-19', grew: false })).toEqual({ day: '2026-12-19', grew: false, fresh: 0 });
    expect(pathChange({ created: '2026-12-19', changed: '2026-12-25', grew: true }, [{ new: false }, { new: true }, { new: true }]))
      .toEqual({ day: '2026-12-25', grew: true, fresh: 2 });
    expect(pathChange({ created: null, changed: null, grew: false })).toBeNull();
  });

  it('takes the first sentence of an intro', () => {
    expect(firstSentence('Listen for the bass. It moves more.')).toBe('Listen for the bass.');
    expect(firstSentence('No full stop')).toBe('No full stop');
    expect(firstSentence('')).toBe('');
  });
});
