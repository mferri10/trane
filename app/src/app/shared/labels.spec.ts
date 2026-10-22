import { describe, expect, it } from 'vitest';
import { gapLabel, shortCite } from './labels';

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
