import { describe, expect, it } from 'vitest';
import { buildMatcher, gloss, inline, md } from './md';

const m = buildMatcher([
  { id: 'walking-bass', name: 'Walking bass', aliases: ['walking bass', 'walking'] },
  { id: 'chorus', name: 'Chorus', aliases: ['chorus'] },
]);

describe('inline', () => {
  it('escapes, bolds and links', () => {
    expect(inline('a **b** *c* <x>')).toBe('a <b>b</b> <i>c</i> &lt;x&gt;');
    expect(inline('[Wiki](https://en.wikipedia.org/wiki/Jazz_(genre))')).toBe('<a href="https://en.wikipedia.org/wiki/Jazz_(genre)" target="_blank" rel="noopener">Wiki</a>');
  });
  it('turns a time link into a play button and an open arrow', () => {
    const out = inline('at [the bridge](#/album/kob/so-what?t=75.5)');
    expect(out).toContain('<button class="at-play" data-play="kob/so-what/75.5">the bridge<span class="at-t num">1:15</span></button>');
    expect(out).toContain('href="#/album/kob/so-what?t=75.5"');
  });
  it('keeps a page link in the app', () => {
    expect(inline('see the [Kind of Blue stop](#/stops/kind-of-blue) and [The vamp](#/threads/the-vamp)')).toBe(
      'see the <a class="link" href="#/stops/kind-of-blue">Kind of Blue stop</a> and <a class="link" href="#/threads/the-vamp">The vamp</a>');
    expect(inline('[x](#/stops/a b)')).toBe('[x](#/stops/a b)');
  });
  it('leaves an unknown note marker as text', () => {
    expect(inline('see [^9]')).toBe('see [^9]');
  });
});

describe('gloss', () => {
  it('underlines the first match of each term, longest alias first', () => {
    expect(gloss('walking bass and walking', m)).toBe('<dfn class="term" data-term="walking-bass" tabindex="0">walking bass</dfn> and walking');
  });
  it('skips links, buttons and the skipped concept', () => {
    expect(gloss('<a href="x">chorus</a> chorus', m)).toBe('<a href="x">chorus</a> <dfn class="term" data-term="chorus" tabindex="0">chorus</dfn>');
    expect(gloss('chorus', m, 'chorus')).toBe('chorus');
  });
  it('matches whole words only', () => {
    expect(gloss('choruses', m)).toBe('choruses');
  });
});

describe('md', () => {
  it('renders paragraphs and lists', () => {
    expect(md('one\n\n- a\n- b', m)).toBe('<p>one</p><ul><li>a</li><li>b</li></ul>');
  });
  it('numbers notes in the order of first reference and links back', () => {
    const out = md('x [^b] y [^a] z [^b]\n\n[^a]: A note\n[^b]: B note', m);
    expect(out).toMatch(/<sup class="fn"><a href="#n\d+-1" data-fn="n\d+-1" id="n\d+-r1">1<\/a><\/sup> y/);
    expect(out).toMatch(/<li id="n\d+-1">B note <a class="fn-back"/);
    expect(out).toMatch(/<li id="n\d+-2">A note <a class="fn-back"/);
    expect(out).toContain('<section class="notes">');
  });
  it('is empty for nothing', () => {
    expect(md('', m)).toBe('');
    expect(md(null, m)).toBe('');
  });
});
