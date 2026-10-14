// Edit mode's nudge bar: move a time by small steps, or set it to the playhead. "Saved" flashes after a save.

import { Component, computed, effect, input, output, signal } from '@angular/core';

@Component({
  selector: 'app-nudge',
  template: `
    @for (s of negatives(); track s) {<button type="button" (click)="emit(value() + s)">{{ label(s) }}</button>}
    <button type="button" class="set" (click)="emit(now())">Set to now</button>
    @for (s of positives(); track s) {<button type="button" (click)="emit(value() + s)">{{ label(s) }}</button>}
    <span class="val">{{ value().toFixed(2) }}</span>
    <ng-content/>
    <span class="saved" [class.on]="flash()">Saved</span>`,
  host: { class: 'edit-bar' },
})
export class NudgeBarComponent {
  readonly value = input.required<number>();
  readonly now = input.required<number>();
  /** Step sizes, large to small. */
  readonly steps = input<number[]>([1, 0.2]);
  /** A counter the parent bumps after each save. */
  readonly saved = input(0);
  readonly change = output<number>();

  readonly negatives = computed(() => this.steps().map((s) => -s));
  readonly positives = computed(() => [...this.steps()].reverse());
  readonly flash = signal(false);
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    effect(() => {
      if (!this.saved()) return;
      this.flash.set(true);
      if (this.timer) clearTimeout(this.timer);
      this.timer = setTimeout(() => this.flash.set(false), 1200);
    });
  }

  label(s: number): string {
    const sign = s < 0 ? '−' : '+', a = Math.abs(s);
    return `${sign}${a >= 1 ? `${a}s` : String(a).replace(/^0/, '')}`;
  }

  emit(v: number): void { this.change.emit(Math.max(0, Math.round(v * 100) / 100)); }
}
