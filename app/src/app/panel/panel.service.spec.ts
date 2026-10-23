import { describe, expect, it } from 'vitest';
import { Places, formatPane, formatPanes, parsePane, parsePanes } from './panel.service';

describe('the pane codec', () => {
  it('splits on the first colon only, so an excerpt keeps its album', () => {
    expect(parsePane('ask')).toEqual({ kind: 'ask' });
    expect(parsePane('concept:vamp')).toEqual({ kind: 'concept', id: 'vamp' });
    expect(parsePane('excerpt:kind-of-blue:evans-sowhat-form')).toEqual({ kind: 'excerpt', id: 'kind-of-blue:evans-sowhat-form' });
    expect(parsePane('bogus:x')).toBeNull();
  });
  it('drops the stop pane of the old board, so an old link still parses', () => {
    expect(parsePane('stop:kind-of-blue')).toBeNull();
    expect(parsePanes(['stop:kind-of-blue', 'concept:vamp'])).toEqual([{ kind: 'concept', id: 'vamp' }]);
  });
  it('drops the "What was written" pane: since trane-a68 it is a fold in the block', () => {
    expect(parsePane('theory:kind-of-blue')).toBeNull();
    expect(parsePanes(['theory:kind-of-blue', 'excerpt:kind-of-blue:x'])).toEqual([{ kind: 'excerpt', id: 'kind-of-blue:x' }]);
  });
  it('round-trips a stack', () => {
    const p = 'concept:vamp,excerpt:kind-of-blue:evans-sowhat-form,ask';
    const stack = parsePanes(p.split(','));
    expect(stack).toHaveLength(3);
    expect(formatPanes(stack)).toBe(p);
    expect(formatPane({ kind: 'ask' })).toBe('ask');
  });
});

describe('the places of the panes', () => {
  it('keeps one place per pane, by kind and id, and starts an unseen pane at the top', () => {
    const p = new Places();
    expect(p.of({ kind: 'excerpt', id: 'kind-of-blue:x' })).toBe(0);
    p.keep({ kind: 'excerpt', id: 'kind-of-blue:x' }, 600.4);
    p.keep({ kind: 'concept', id: 'modal' }, 120);
    expect(p.of({ kind: 'excerpt', id: 'kind-of-blue:x' })).toBe(600);
    expect(p.of({ kind: 'excerpt', id: 'giant-steps:x' })).toBe(0);
    expect(p.of({ kind: 'concept', id: 'modal' })).toBe(120);
  });
  it('overwrites a place, and never keeps a negative one (an overscroll)', () => {
    const p = new Places();
    p.keep({ kind: 'ask' }, 300);
    p.keep({ kind: 'ask' }, -8);
    expect(p.of({ kind: 'ask' })).toBe(0);
  });
});
