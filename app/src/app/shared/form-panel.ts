// The form panel of one track: the span that holds the playhead, its grid lit at the current bar and beat,
// and Edit mode's anchor and beats-per-bar controls.

import { NgTemplateOutlet } from '@angular/common';
import { Component, computed, inject, input, output } from '@angular/core';
import { DataService } from '../core/data.service';
import { SheetService } from '../core/sheet.service';
import { GRID_KINDS, NO_GRID, choruses, gridPos, phrase, spanAt, spanLabel, type GridSpan } from '../core/viz';
import { fmt, trustLine } from '../core/util';
import { NudgeBarComponent } from './nudge';
import type { Span } from '../core/types';

export interface SpanEdit { span: Span; fields: Record<string, number> }

@Component({
  selector: 'app-form-panel',
  imports: [NudgeBarComponent, NgTemplateOutlet],
  template: `@if (cur(); as s) {
    <div class="panel-head"><span class="lbl">{{ label() }}</span><span class="chorus-n" [innerHTML]="chorusText()"></span></div>
    <div class="gridbox">
      @if (isGrid()) {
        @if (s.rows?.length) {
          <div class="grid rows" [class.idle]="!pos()">
            @for (r of rowCells(); track $index) {
              <div class="grid-row" [style.grid-template-columns]="'repeat(' + rowWidth() + ',1fr)'">
                @for (i of r; track i) { <ng-container *ngTemplateOutlet="cell; context: { i: i }"/> }
              </div>
            }
          </div>
        } @else {
          <div class="grid" [class.idle]="!pos()" [style.grid-template-columns]="'repeat(' + (s.perRow || 4) + ',1fr)'">
            @for (i of cells(); track i) { <ng-container *ngTemplateOutlet="cell; context: { i: i }"/> }
          </div>
        }
      } @else {
        <div class="grid nogrid"><b>{{ noGrid()[0] }}</b><span>{{ noGrid()[1] }}</span></div>
      }
    </div>
    <ng-template #cell let-i="i">
      <div class="bar" [class.cur]="pos()?.inChorus === i" [class.past]="pos() && i < pos()!.inChorus" [class.landmark]="n() === 12 && (i === 4 || i === 8)">
        <span class="bn">{{ i + 1 }}</span>@if (s.chords) {<span class="ch">{{ s.chords[i] }}</span>}
        <span class="beats">@for (j of beats; track j) {<i [class.on]="pos()?.inChorus === i && j <= pos()!.beat"></i>}</span>
      </div>
    </ng-template>
    <div class="grid-note">{{ gridNote() }}</div>
    <div class="grid-note" id="chordsnote">
      @if (s.chordsNote) {{{ s.chordsNote }}} @else if (isGrid()) {Each square is one bar. <button type="button" class="chip" (click)="sheet.openConcept('chorus')">{{ chorusName() }}</button>}
      @if (s.chordsNote || isGrid()) {<br>}<span class="trust">{{ trust(s) }}</span>
    </div>
    @if (edit() && isGrid()) {
      <div id="formedit">
        <app-nudge class="flush" [value]="s.anchor" [now]="now()" [steps]="[0.5, 0.05]" [saved]="saved()" (change)="anchor(s, $event)">
          <span class="lbl caps" style="font-size:11px;width:100%;order:-1">Bar 1 of this span (anchor)@if (s.anchorBy) { · from {{ s.anchorBy }}}</span>
          <label class="caps" style="font-size:11px;display:flex;gap:6px;align-items:center">Tracked beats per bar
            <select #bpb (change)="beats_(s, +bpb.value)">@for (n of bpbs; track n) {<option [selected]="n === round(s.beatsPerBar)">{{ n }}</option>}</select></label>
          <span class="grid-note" style="width:100%">Turn on the click: it should land on every beat, with the high click on bar 1. If it ticks twice per beat, raise beats per bar. If half as often, lower it.</span>
        </app-nudge>
      </div>
    }
  }`,
  styles: `
    :host { display: block; background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; padding: 14px; margin-top: 14px; box-shadow: var(--shadow); }
    .panel-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
    .panel-head .lbl { font: 600 12px "Oswald", sans-serif; letter-spacing: .14em; text-transform: uppercase; }
    .chorus-n { font: 500 15px "Oswald", sans-serif; font-variant-numeric: tabular-nums; }
    .chorus-n ::ng-deep b { font-size: 26px; font-weight: 600; color: var(--accent); }
    .grid { display: grid; gap: 6px; margin-top: 10px; }
    .bar { position: relative; border: 1px solid var(--rule); border-radius: 4px; padding: 6px 6px 14px; min-height: 52px; background: var(--bg); transition: background .12s, border-color .12s; overflow: hidden; }
    .bar .bn { font: 500 11px "Oswald", sans-serif; color: var(--muted); }
    .bar .ch { font: 600 15px "Newsreader", serif; display: block; line-height: 1.1; }
    .bar .beats { position: absolute; left: 6px; right: 6px; bottom: 5px; display: flex; gap: 3px; }
    .bar .beats i { flex: 1; height: 3px; border-radius: 2px; background: var(--rule); }
    .bar.past { background: color-mix(in srgb, var(--accent) 10%, var(--bg)); }
    .bar.cur { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 22%, var(--bg)); }
    .bar.cur .beats i.on { background: var(--accent); }
    .bar.landmark .bn::after { content: " ·"; color: var(--k-sax); }
    .grid.idle { opacity: .45; }
    .grid.rows { display: flex; flex-direction: column; }
    .grid-row { display: grid; gap: 6px; }
    .grid.nogrid { display: flex; flex-direction: column; gap: 4px; border: 1.5px dashed var(--faint); border-radius: 4px; padding: 12px; color: var(--muted); }
    .grid.nogrid b { font: 600 15px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--ink); }
    .grid-note { font-size: 14px; color: var(--muted); margin-top: 8px; }
    .trust { font: 400 11px "Oswald", sans-serif; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
    select { min-height: 40px; border: 1px solid var(--rule); background: var(--surface); color: var(--ink); border-radius: 6px; padding: 0 8px; font: 500 13px "Oswald", sans-serif; }
  `,
  host: { class: 'panel' },
})
export class FormPanelComponent {
  private readonly data = inject(DataService);
  readonly sheet = inject(SheetService);
  readonly spans = input.required<Span[]>();
  readonly grids = input.required<GridSpan[]>();
  readonly now = input.required<number>();
  readonly edit = input(false);
  readonly saved = input(0);
  readonly spanEdit = output<SpanEdit>();
  readonly spanChange = output<Span>();

  readonly beats = [0, 1, 2, 3];
  readonly bpbs = [1, 2, 3, 4, 6, 8];
  readonly round = Math.round;

  readonly cur = computed(() => spanAt(this.spans(), this.now()));
  readonly isGrid = computed(() => { const s = this.cur(); return !!s && GRID_KINDS.includes(s.kind); });
  readonly grid = computed(() => { const s = this.cur(); return this.grids().find((g) => g.span === s) || null; });
  readonly pos = computed(() => { const g = this.grid(), s = this.cur(); return g && s ? gridPos(g.starts, s, this.now()) : null; });
  readonly label = computed(() => { const s = this.cur(); return s ? spanLabel(s) : ''; });
  readonly n = computed(() => { const s = this.cur(); return s ? phrase(s) : 0; });
  readonly cells = computed(() => Array.from({ length: this.n() }, (_, i) => i));
  readonly rowWidth = computed(() => Math.max(...(this.cur()?.rows || [1])));
  readonly rowCells = computed(() => {
    let i = 0;
    return (this.cur()?.rows || []).map((r) => Array.from({ length: r }, () => i++));
  });
  readonly noGrid = computed(() => { const s = this.cur(); return (s && NO_GRID[s.kind]) || [s?.kind || '', '']; });
  readonly chorusName = computed(() => this.data.concept('chorus')?.name || 'Chorus');

  readonly chorusText = computed(() => {
    const s = this.cur(), g = this.grid(), pos = this.pos();
    if (!s || !g || !pos) return '';
    const unit = s.kind === 'vamp' ? 'Phrase' : 'Chorus';
    const total = s.kind === 'vamp' ? 0 : choruses(g);
    return `${unit} <b>${pos.chorus}</b>${total ? ` of ${Math.max(total, pos.chorus)}` : ''} · bar ${pos.inChorus + 1}`;
  });

  readonly gridNote = computed(() => {
    const s = this.cur(), g = this.grid(), now = this.now();
    if (!s || !g || this.pos() || now >= (s.end ?? Infinity)) return '';
    const at = g.starts[0] ?? s.anchor;
    return s === this.spans()[0] ? `${s.before || 'Before the form'}: the grid starts at ${fmt(at)}.` : `The grid starts at ${fmt(at)}.`;
  });

  trust(s: Span): string { return trustLine(s); }

  anchor(s: Span, v: number): void {
    s.anchor = Math.min(Math.max(v, s.start), (s.end ?? Infinity) - 0.01);
    this.spanEdit.emit({ span: s, fields: { anchor: s.anchor, beatsPerBar: s.beatsPerBar } });
  }

  beats_(s: Span, n: number): void {
    s.beatsPerBar = n;
    this.spanEdit.emit({ span: s, fields: { anchor: s.anchor, beatsPerBar: s.beatsPerBar } });
  }
}
