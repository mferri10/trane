import { describe, expect, it } from 'vitest';
import { Places, formatPane, formatPanes, parsePane, parsePanes } from './panel.service';

describe('the pane codec', () => {
  it('splits on the first colon only, so an excerpt keeps its album', () => {
    expect(parsePane('ask')).toEqual({ kind: 'ask' });
    expect(parsePane('theory:kind-of-blue')).toEqual({ kind: 'theory', id: 'kind-of-blue' });
    expect(parsePane('excerpt:kind-of-blue:evans-sowhat-form')).toEqual({ kind: 'excerpt', id: 'kind-of-blue:evans-sowhat-form' });
    expect(parsePane('bogus:x')).toBeNull();
  });
  it('drops the stop pane of the old board, so an old link still parses', () => {
    expect(parsePane('stop:kind-of-blue')).toBeNull();
    expect(parsePanes(['stop:kind-of-blue', 'theory:kind-of-blue'])).toEqual([{ kind: 'theory', id: 'kind-of-blue' }]);
  });
  it('round-trips a stack', () => {
    const p = 'theory:kind-of-blue,excerpt:kind-of-blue:evans-sowhat-form,ask';
    const stack = parsePanes(p.split(','));
    expect(stack).toHaveLength(3);
    expect(formatPanes(stack)).toBe(p);
    expect(formatPane({ kind: 'ask' })).toBe('ask');
  });
});

describe('the places of the panes', () => {
  it('keeps one place per pane, by kind and id, and starts an unseen pane at the top', () => {
    const p = new Places();
    expect(p.of({ kind: 'theory', id: 'kind-of-blue' })).toBe(0);
    p.keep({ kind: 'theory', id: 'kind-of-blue' }, 600.4);
    p.keep({ kind: 'concept', id: 'modal' }, 120);
    expect(p.of({ kind: 'theory', id: 'kind-of-blue' })).toBe(600);
    expect(p.of({ kind: 'theory', id: 'giant-steps' })).toBe(0);
    expect(p.of({ kind: 'concept', id: 'modal' })).toBe(120);
  });
  it('overwrites a place, and never keeps a negative one (an overscroll)', () => {
    const p = new Places();
    p.keep({ kind: 'ask' }, 300);
    p.keep({ kind: 'ask' }, -8);
    expect(p.of({ kind: 'ask' })).toBe(0);
  });
});
