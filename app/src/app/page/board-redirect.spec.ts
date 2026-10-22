import { describe, expect, it } from 'vitest';
import { boardTarget } from './board-redirect';
import type { Timeline, TimelineRecord } from '../core/types';

const rec = (id: string, role: TimelineRecord['role'], extra: Partial<TimelineRecord> = {}): TimelineRecord =>
  ({ id, title: id, artist: '', year: 1959, role, album: id, cousin: null, others: [], state: 'owned', why: '', question: '', pairing: null, featured: null, ...extra }) as TimelineRecord;

const T = {
  records: [rec('kind-of-blue', 'classic', { cousin: 'journey-in-satchidananda', others: ['shape-of-jazz-to-come'] }), rec('journey-in-satchidananda', 'avant'), rec('shape-of-jazz-to-come', 'also'), rec('giant-steps', 'classic')],
  eras: [{ id: 'bebop', from: 1945, to: 1955, title: 'Bebop', short: '' }, { id: '1959', from: 1959, to: 1959, title: '1959', short: '' }],
} as unknown as Timeline;

describe('the board redirect', () => {
  it('lands a record, its track, a cousin and a further answer on the block of the stop', () => {
    expect(boardTarget({ at: 'kind-of-blue' }, T)).toEqual({ commands: ['/stops', 'kind-of-blue'], queryParams: { open: null, p: null } });
    expect(boardTarget({ at: 'kind-of-blue:so-what' }, T).commands).toEqual(['/stops', 'kind-of-blue']);
    expect(boardTarget({ at: 'journey-in-satchidananda' }, T).commands).toEqual(['/stops', 'kind-of-blue']);
    expect(boardTarget({ at: 'shape-of-jazz-to-come' }, T).commands).toEqual(['/stops', 'kind-of-blue']);
  });
  it('lands a thread on its tab, an era and the intro in the pane, and nothing on the page', () => {
    expect(boardTarget({ at: 'thread:the-vamp', p: 'concept:vamp' }, T)).toEqual({ commands: ['/threads', 'the-vamp'], queryParams: { p: 'concept:vamp' } });
    expect(boardTarget({ at: 'bebop', p: 'ask' }, T)).toEqual({ commands: ['/stops'], queryParams: { open: null, p: 'text:bebop,ask' } });
    expect(boardTarget({ at: 'intro' }, T).queryParams['p']).toBe('text:intro');
    expect(boardTarget({}, T)).toEqual({ commands: ['/stops'], queryParams: { open: null, p: null } });
    expect(boardTarget({ at: 'nope' }, T).commands).toEqual(['/stops']);
  });
  it('turns the open branches into unfolded records, carries the panes and drops the stop panes', () => {
    const t = boardTarget({ at: 'giant-steps', open: 'kind-of-blue:tracks,kind-of-blue:sources,giant-steps:tracks', p: 'stop:giant-steps,theory:giant-steps,excerpt:kind-of-blue:x' }, T);
    expect(t.commands).toEqual(['/stops', 'giant-steps']);
    expect(t.queryParams).toEqual({ open: 'kind-of-blue,giant-steps', p: 'theory:giant-steps,excerpt:kind-of-blue:x' });
  });
});
