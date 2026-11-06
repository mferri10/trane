// Ask more: one question about what is on screen, one short answer from the literature on this machine.
// The server runs a small tool loop (POST /api/ask) and streams its steps and the answer (GET /api/ask/<run>).
// Every quote and every time in the answer passed a code check. Nothing here is counted or scored.

import { Component, ElementRef, OnDestroy, afterNextRender, computed, inject, input, signal, viewChild } from '@angular/core';
import { DomSanitizer } from '@angular/platform-browser';
import { AskService } from '../core/ask.service';
import { GlossaryService } from '../core/glossary.service';
import { PrefsService } from '../core/prefs.service';
import { SheetService } from '../core/sheet.service';
import { esc } from '../core/util';
import { InlinePipe } from './md';
import type { AskContext } from '../core/types';

interface Step { tool: string; arg: string; ok: boolean }
interface Answer { paragraphs: string[]; citations: { n: number; cite: string; pages?: string; href?: string }[]; grounded: boolean }

const VERB: Record<string, string> = { search: 'Searched', read: 'Read', excerpts: 'Checked quotes on', notes: 'Read the notes of', listen: 'Listened to' };

@Component({
  selector: 'app-ask',
  imports: [InlinePipe],
  template: `
    <h2 id="sheet-title">Ask more</h2>
    <p class="short">From the literature on this machine. Every quote and every time is checked against its source; the sentences between them are the model's.</p>
    <form class="ask-form" (submit)="submit($event)">
      <textarea #q id="askq" rows="3" maxlength="500" placeholder="Ask about what you see or hear" aria-label="Your question" [value]="question()" (input)="question.set(q.value)" (keydown.enter)="enter($event)"></textarea>
      @if (suggestions().length) {
        <div class="ask-sugg">@for (s of suggestions(); track s) {<button type="button" class="chip" data-sugg (click)="question.set(s); q.value = s; q.focus()">{{ s }}</button>}</div>
      }
      <button type="submit" class="ask-go" [disabled]="busy()">{{ busy() ? 'Asking…' : asked() ? 'Ask again' : 'Ask' }}</button>
    </form>
    <ol class="ask-steps" id="asksteps">@for (s of steps(); track $index) {<li [class.bad]="!s.ok">{{ verb(s.tool) }} <span>{{ s.arg }}</span></li>}</ol>
    <div class="ask-answer" id="askanswer" aria-live="polite">
      @if (error(); as err) {<p class="ask-error">{{ err }}</p>}
      @if (answer(); as a) {
        <div class="md" [class.ask-none]="!a.grounded" [innerHTML]="answerHtml()"></div>
        @if (a.citations.length) {
          <ol class="ask-cites">@for (c of a.citations; track c.n) {<li><span class="ask-n">{{ c.n }}</span>{{ ' ' }}<span [innerHTML]="c.cite | inline"></span>@if (c.pages) {, {{ c.pages }}}@if (c.href) {{{ ' ' }}<a [href]="c.href" target="_blank" rel="noopener">↗</a>}</li>}</ol>
        }
        <div class="ask-foot"><button type="button" class="pill" data-copy (click)="copy()">{{ copied() }}</button></div>
      }
    </div>`,
  styles: `
    h2 { font: 600 30px/1.05 "Oswald", sans-serif; text-transform: uppercase; margin: 0 40px 6px 0; }
    .short { font-style: italic; color: var(--muted); font-size: 18px; margin: 0 0 16px; }
    textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--rule); border-radius: 8px; background: var(--surface); color: var(--ink);
      padding: 10px 12px; font: 400 17px/1.4 "Newsreader", Georgia, serif; resize: vertical; }
    .ask-sugg { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0; }
    .ask-sugg .chip { text-align: left; }
    .ask-go { margin-top: 6px; border: 0; border-radius: 999px; padding: 10px 20px; min-height: 44px; background: var(--accent); color: var(--accent-ink);
      cursor: pointer; font: 500 13px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; }
    .ask-go:disabled { opacity: .6; cursor: default; }
    .ask-steps { list-style: none; padding: 0; margin: 16px 0 0; font-size: 14px; color: var(--muted); }
    .ask-steps li { padding: 2px 0; overflow-wrap: anywhere; }
    .ask-steps li span { font-style: italic; }
    .ask-steps li.bad { text-decoration: line-through; }
    .ask-answer { margin-top: 14px; }
    .ask-answer ::ng-deep .md p { font-size: 18px; line-height: 1.5; margin: 0 0 12px; }
    .ask-answer ::ng-deep .ask-none p { color: var(--muted); }
    .ask-n, .ask-answer ::ng-deep .ask-n { color: var(--accent); font: 500 12px "Oswald", sans-serif; }
    .ask-cites { list-style: none; padding: 10px 0 0; margin: 6px 0 0; border-top: 1px solid var(--rule); font-size: 14px; color: var(--muted); }
    .ask-cites li { padding: 3px 0; overflow-wrap: anywhere; }
    .ask-cites a { color: var(--accent); text-decoration: none; }
    .ask-foot { margin-top: 12px; }
    .ask-error { color: var(--muted); font-style: italic; }
  `,
})
export class AskComponent implements OnDestroy {
  private readonly ask = inject(AskService);
  private readonly glossary = inject(GlossaryService);
  private readonly sanitizer = inject(DomSanitizer);
  readonly ctx = input.required<AskContext>();
  readonly q = viewChild<ElementRef<HTMLTextAreaElement>>('q');

  readonly question = signal('');
  readonly steps = signal<Step[]>([]);
  readonly answer = signal<Answer | null>(null);
  readonly error = signal<string | null>(null);
  readonly busy = signal(false);
  readonly asked = signal(false);
  readonly copied = signal('Copy');
  readonly suggestions = computed(() => this.ask.suggestions(this.ctx()));
  readonly answerHtml = computed(() => {
    const a = this.answer();
    const paras = (a?.paragraphs || []).map((p) => `<p>${this.glossary.inline(p).replace(/\[(\d+)\](?!\()/g, '<sup class="ask-n">$1</sup>')}</p>`).join('');
    return this.sanitizer.bypassSecurityTrustHtml(paras);
  });
  private source: EventSource | null = null;

  constructor() {
    afterNextRender(() => { if (window.matchMedia('(hover: hover)').matches) this.q()?.nativeElement.focus(); });
  }

  verb(tool: string): string { return VERB[tool] || esc(tool); }

  enter(e: Event): void {
    const k = e as KeyboardEvent;
    if (k.shiftKey) return;
    e.preventDefault();
    this.submit(e);
  }

  submit(e: Event): void {
    e.preventDefault();
    const q = this.question().trim();
    if (q && !this.busy()) void this.run(q);
  }

  private async run(question: string): Promise<void> {
    this.stopStream();
    this.steps.set([]); this.answer.set(null); this.error.set(null);
    this.busy.set(true); this.asked.set(true);
    let run: string;
    try {
      const r = await fetch('/api/ask', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ question, context: this.ctx() }) });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.detail || `${r.status}`);
      run = body.run;
    } catch (err) {
      this.error.set(`Ask failed: ${(err as Error).message}`);
      this.busy.set(false);
      return;
    }
    const source = (this.source = new EventSource(`/api/ask/${run}`));
    source.onmessage = (m) => {
      const ev = JSON.parse(m.data);
      if (ev.type === 'step') this.steps.update((s) => [...s, { tool: ev.tool, arg: ev.arg, ok: !!ev.ok }]);
      else if (ev.type === 'answer') this.answer.set({ paragraphs: ev.paragraphs || [], citations: ev.citations || [], grounded: !!ev.grounded });
      else if (ev.type === 'error') this.error.set(ev.message);
    };
    source.addEventListener('end', () => this.done());
    source.onerror = () => { if (!this.answer() && !this.error()) this.error.set('The connection to the server dropped.'); this.done(); };
  }

  private done(): void { this.busy.set(false); this.stopStream(); }
  private stopStream(): void { this.source?.close(); this.source = null; }
  ngOnDestroy(): void { this.stopStream(); }

  async copy(): Promise<void> {
    const a = this.answer();
    if (!a) return;
    const text = a.paragraphs.map((p) => p.replace(/\[([^\]]+)\]\(#\/album\/[^)]+\)/g, '$1').replace(/\*\*?([^*]+)\*\*?/g, '$1')).join('\n\n');
    const cites = a.citations.map((c) => `[${c.n}] ${c.cite.replace(/\*/g, '')}${c.pages ? `, ${c.pages}` : ''}${c.href ? ` ${c.href}` : ''}`).join('\n');
    try { await navigator.clipboard.writeText(cites ? `${text}\n\n${cites}` : text); this.copied.set('Copied'); }
    catch { this.copied.set('Copy failed'); }
    setTimeout(() => this.copied.set('Copy'), 1500);
  }
}

/** The fixed "Ask more" button. It shows when the route has a subject, and never in Listen blind. */
@Component({
  selector: 'app-ask-button',
  template: `<button type="button" id="askbtn" class="askbtn" [hidden]="!show()" (click)="open()">Ask more</button>`,
  styles: `
    .askbtn { position: fixed; right: 16px; bottom: calc(16px + env(safe-area-inset-bottom) + var(--band-h, 0px)); z-index: 45; border: 0; border-radius: 999px;
      padding: 11px 18px; min-height: 44px; background: var(--ink); color: var(--bg); cursor: pointer;
      font: 500 13px "Oswald", sans-serif; letter-spacing: .12em; text-transform: uppercase; box-shadow: 0 4px 16px rgba(0,0,0,.25); }
    .askbtn[hidden] { display: none; }
  `,
})
export class AskButtonComponent {
  private readonly ask = inject(AskService);
  private readonly prefs = inject(PrefsService);
  private readonly sheet = inject(SheetService);
  readonly show = computed(() => !!this.ask.screen() && !this.prefs.blind());
  open(): void { const ctx = this.ask.screen(); if (ctx) this.sheet.openAsk({ ...ctx, player: this.ask.playing() }); }
}
