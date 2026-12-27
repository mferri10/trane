// The mark of a listened record and its toggle (trane-a119), rendered with a stubbed `MarksService`.

import { Component, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { describe, expect, it } from 'vitest';
import { MarksService } from '../core/marks.service';
import { ListenedComponent } from '../shared/chips';
import { HeardDirective } from './heard';

@Component({
  imports: [HeardDirective, ListenedComponent],
  template: `<span class="cov" [appHeard]="'karma'" #h="appHeard">{{ h.on() ? 'yes' : 'no' }}</span><app-listened kind="record" id="karma" look="ring" name="Karma"/>`,
})
class Host {}

function setup(user: string | null) {
  const marks = signal<Record<string, Record<string, string>>>({ record: {} });
  const stub = {
    marks, user: signal(user),
    has: (k: string, id: string) => !!marks()[k][id],
    toggle: (k: string, id: string) => marks.update((m) => ({ [k]: m[k][id] ? {} : { [id]: '2026-12-27' } })),
  };
  TestBed.configureTestingModule({ providers: [{ provide: MarksService, useValue: stub }] });
  const f = TestBed.createComponent(Host);
  return { f, el: f.nativeElement as HTMLElement };
}

describe('the cut corner', () => {
  it('comes and goes with the toggle, and has words', async () => {
    const { f, el } = setup('marco');
    await f.whenStable();
    const cov = el.querySelector('.cov')!, b = el.querySelector('button')!;
    expect([cov.classList.contains('heard'), cov.textContent, b.getAttribute('aria-pressed'), b.getAttribute('aria-label')]).toEqual([false, 'no', 'false', 'Listened: Karma']);
    b.click(); await f.whenStable();
    expect([cov.classList.contains('heard'), cov.textContent, b.getAttribute('aria-pressed'), b.className]).toEqual([true, 'yes', 'true', 'listened ring on']);
    b.click(); await f.whenStable();
    expect(cov.classList.contains('heard')).toBe(false);
  });
  it('shows no toggle when nobody can mark', async () => {
    const { f, el } = setup(null);
    await f.whenStable();
    expect(el.querySelector('button')).toBeNull();
  });
});
