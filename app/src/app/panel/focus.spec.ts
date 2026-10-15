import { describe, expect, it } from 'vitest';
import { gapLabel, paneCrumbs, shortCite } from './focus';
import { formatPane, formatPanes, parsePane, parsePanes } from './panel.service';

describe('the pane codec', () => {
  it('splits on the first colon only, so an excerpt keeps its album', () => {
    expect(parsePane('stop')).toEqual({ kind: 'stop' });
    expect(parsePane('stop:kind-of-blue')).toEqual({ kind: 'stop', id: 'kind-of-blue' });
    expect(parsePane('excerpt:kind-of-blue:evans-sowhat-form')).toEqual({ kind: 'excerpt', id: 'kind-of-blue:evans-sowhat-form' });
    expect(parsePane('bogus:x')).toBeNull();
  });
  it('round-trips a stack', () => {
    const p = 'stop:kind-of-blue,theory:kind-of-blue,excerpt:kind-of-blue:evans-sowhat-form,ask';
    const stack = parsePanes(p.split(','));
    expect(stack).toHaveLength(4);
    expect(formatPanes(stack)).toBe(p);
    expect(formatPane({ kind: 'ask' })).toBe('ask');
  });
});

describe('the focus line', () => {
  it('names the stop pane "The stop" on the focused record, and by its record elsewhere', () => {
    const stack = parsePanes(['stop:kind-of-blue', 'stop:never-no-lament', 'theory:never-no-lament']);
    const labels = { 'stop:kind-of-blue': 'Kind of Blue', 'stop:never-no-lament': 'Never No Lament', 'theory:never-no-lament': 'Theory' };
    expect(paneCrumbs(stack, labels, 'kind-of-blue').map((c) => c.label)).toEqual(['The stop', 'Never No Lament', 'Theory']);
    expect(paneCrumbs(stack, labels, 'never-no-lament').map((c) => c.label)).toEqual(['Kind of Blue', 'The stop', 'Theory']);
  });
  it('falls back to the kind until a pane names itself, and marks the top', () => {
    const c = paneCrumbs(parsePanes(['concept:vamp', 'excerpt:kind-of-blue:x']), { 'concept:vamp': 'Vamp' }, null);
    expect(c.map((x) => x.label)).toEqual(['Vamp', 'Excerpt']);
    expect(c.map((x) => x.on)).toEqual([false, true]);
  });
});

describe('text helpers', () => {
  it('shortens a citation to surname and year', () => {
    expect(shortCite('Ted Gioia, *The History of Jazz* (Oxford, 2011), p. 300')).toBe('Gioia 2011');
    expect(shortCite('Bill Evans, *Improvisation in Jazz (liner notes), as reprinted in the 1997 Columbia/Legacy CK 64935 booklet*, *Kind of Blue, Columbia CL 1355*, 1959, para. 7')).toBe('Evans 1959');
    expect(shortCite('AliceColtrane.com, “Journey in Satchidananda”, 2026')).toBe('AliceColtrane.com 2026');
    expect(shortCite('Scott DeVeaux and Gary Giddins, *Jazz* (Norton, 2009)')).toBe('Giddins 2009');
  });
  it('says the gap in years', () => {
    expect(gapLabel(11)).toBe('11 years later');
    expect(gapLabel(1)).toBe('A year later');
    expect(gapLabel(0)).toBe('The same year');
    expect(gapLabel(-3)).toBe('3 years earlier');
  });
});
