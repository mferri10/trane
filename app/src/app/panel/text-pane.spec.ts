// Angular drops whitespace-only text between elements: a space before a tag must be an interpolation (trane-a69).

import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { describe, expect, it } from 'vitest';
import { DataService } from '../core/data.service';
import { GlossaryService } from '../core/glossary.service';
import { HeardComponent } from '../shared/chips';
import { PanelService } from './panel.service';
import { TextPaneComponent } from './text-pane';

const era = {
  kind: 'era', id: 'new-orleans', from: 1917, to: 1929, title: 'New Orleans', body: '',
  people: [
    { name: 'King Oliver', note: 'Cornet. Led the band.' },
    { name: 'Lil Hardin', url: 'https://example.org/lil', note: 'Piano.' },
  ],
  places: [{ name: 'Lincoln Gardens', note: 'Chicago, *the* room.' }],
};

async function render(): Promise<HTMLElement> {
  TestBed.configureTestingModule({
    providers: [
      { provide: DataService, useValue: { text: () => Promise.resolve(era) } },
      { provide: GlossaryService, useValue: { inline: (s: string) => s ?? '', md: (s: string) => s ?? '', gloss: (s: string) => s } },
      { provide: PanelService, useValue: { setLabel: () => {} } },
    ],
  });
  const f = TestBed.createComponent(TextPaneComponent);
  f.componentRef.setInput('id', 'new-orleans');
  await f.whenStable();
  return f.nativeElement as HTMLElement;
}

const lines = (el: HTMLElement) => [...el.querySelectorAll('.tl-links li')].map((li) => li.textContent);

describe('the text pane', () => {
  it('keeps a space between a name and its note', async () => {
    const el = await render();
    expect(lines(el)).toEqual(['Lincoln Gardens Chicago, *the* room.', 'King Oliver Cornet. Led the band.', 'Lil Hardin ↗ Piano.']);
  });
});

@Component({ imports: [HeardComponent], template: '<h3>Kind of Blue<app-heard [on]="true"/></h3>' })
class HeardHost {}

describe('the heard mark', () => {
  it('sits one space after the title', async () => {
    const f = TestBed.createComponent(HeardHost);
    await f.whenStable();
    expect((f.nativeElement as HTMLElement).querySelector('h3')!.textContent).toBe('Kind of Blue ●');
  });
});
