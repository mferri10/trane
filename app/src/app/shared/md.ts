// Markdown and inline text as HTML, glossed. The HTML comes from our own content, escaped by md.ts.

import { Component, Pipe, PipeTransform, computed, inject, input } from '@angular/core';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { GlossaryService } from '../core/glossary.service';
import { fmt } from '../core/util';

/** A block of light markdown: paragraphs, lists, notes, time links, glossary terms. */
@Component({
  selector: 'app-md',
  template: '',
  host: { class: 'md', '[innerHTML]': 'html()' },
})
export class MdComponent {
  private readonly glossary = inject(GlossaryService);
  private readonly sanitizer = inject(DomSanitizer);
  readonly text = input<string | null | undefined>();
  /** A concept id that is never underlined (the page of that concept). */
  readonly skip = input<string | null>(null);
  readonly html = computed<SafeHtml>(() => this.sanitizer.bypassSecurityTrustHtml(this.glossary.md(this.text(), this.skip())));
}

/** One line of light markdown, no glossary pass. */
@Pipe({ name: 'inline' })
export class InlinePipe implements PipeTransform {
  private readonly glossary = inject(GlossaryService);
  private readonly sanitizer = inject(DomSanitizer);
  transform(s: string | null | undefined): SafeHtml { return this.sanitizer.bypassSecurityTrustHtml(this.glossary.inline(s)); }
}

/** One line of light markdown with the glossary pass. */
@Pipe({ name: 'gloss' })
export class GlossPipe implements PipeTransform {
  private readonly glossary = inject(GlossaryService);
  private readonly sanitizer = inject(DomSanitizer);
  transform(s: string | null | undefined, skip?: string | null): SafeHtml {
    return this.sanitizer.bypassSecurityTrustHtml(this.glossary.gloss(this.glossary.inline(s), skip));
  }
}

/** Seconds as m:ss. */
@Pipe({ name: 'fmt' })
export class FmtPipe implements PipeTransform {
  transform(t: number | null | undefined): string { return fmt(t); }
}
