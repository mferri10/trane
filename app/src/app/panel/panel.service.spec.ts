import { describe, expect, it } from 'vitest';
import { formatPane, formatPanes, parsePane, parsePanes } from './panel.service';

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
