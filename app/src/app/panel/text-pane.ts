// The text pane: an era or the intro in full, from `text/<id>.json`, with its places, people and sources.

import { Component, computed, effect, inject, input, resource } from '@angular/core';
import { DataService } from '../core/data.service';
import { InlinePipe, MdComponent } from '../shared/md';
import { PanelService } from './panel.service';

@Component({
  selector: 'app-text-pane',
  imports: [MdComponent, InlinePipe],
  template: `@if (text(); as t) {
    <div class="caps muted small">@if (t.kind === 'era') {{{ t.from }}@if (t.to) {–{{ t.to }}} @else {–}} @else {Before the first record}</div>
    <h2>{{ t.title }}</h2>
    @if (t.short) {<p class="short">{{ t.short }}</p>}
    <app-md [text]="t.body"/>
    @if (t.places?.length) {
      <div class="h2">Places</div>
      <ul class="tl-links">@for (p of t.places; track p.name) {<li>@if (p.url) {<a [href]="p.url" target="_blank" rel="noopener">{{ p.name }} ↗</a>} @else {<b>{{ p.name }}</b>}@if (p.note) {{{ ' ' }}<span class="muted" [innerHTML]="p.note | inline"></span>}</li>}</ul>
    }
    @if (t.people?.length) {
      <div class="h2">People</div>
      <ul class="tl-links">@for (p of t.people; track p.name) {<li>@if (p.url) {<a [href]="p.url" target="_blank" rel="noopener">{{ p.name }} ↗</a>} @else {<b>{{ p.name }}</b>}@if (p.note) {{{ ' ' }}<span class="muted" [innerHTML]="p.note | inline"></span>}</li>}</ul>
    }
    @if (t.sources?.length) {
      <details class="refs" open><summary class="caps">Sources</summary><ol>@for (s of t.sources; track $index) {<li [innerHTML]="s | inline"></li>}</ol></details>
    }
  } @else if (load.error()) {<div class="loading">Something went wrong</div>} @else {<div class="loading caps">Loading…</div>}`,
  styles: `
    h2 { font: 600 28px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 2px 0 6px; }
    .short { font-style: italic; color: var(--muted); margin: 0 0 14px; }
    .small { font-size: 12px; }
    .tl-links a { color: var(--accent); }
  `,
})
export class TextPaneComponent {
  private readonly data = inject(DataService);
  private readonly panel = inject(PanelService);
  readonly id = input.required<string>();
  readonly load = resource({ params: () => this.id(), loader: ({ params: id }) => this.data.text(id) });
  readonly text = computed(() => (this.load.hasValue() ? this.load.value() : null));

  constructor() {
    effect(() => { const t = this.text(); if (t) this.panel.setLabel({ kind: 'text', id: this.id() }, t.title); });
  }
}
