// The current route as a signal, for the parts of the shell that live outside the router outlet. It also scrolls the
// window to the top on every route change, except on the page (`/stops`), the Threads tab (`/threads`), the Albums
// tab (`/albums`), the About tab (`/about`, trane-a84), the album page (`/album`) and the record page of the new version
// (`/v2/record`, trane-a97), its paths (`/v2/paths`, trane-a111), its eras (`/v2/eras`, trane-a122) and its About page (`/v2/about`, trane-a114), which keep their own scroll: a pane, a block, a track or an unfolded
// thread written to the URL there must not move the page.
// It also sets the class `v2` on the root while a route of the new version shows: the look of the new version is
// scoped to it (trane-a109; `styles.css`).

import { Injectable, computed, inject, signal } from '@angular/core';
import { NavigationEnd, Router } from '@angular/router';

@Injectable({ providedIn: 'root' })
export class RouteService {
  private readonly router = inject(Router);
  /** The URL without the hash, e.g. "/album/kind-of-blue/so-what?t=12". */
  readonly url = signal(this.router.url);
  /** Path segments and the query of the current URL. */
  readonly parts = computed(() => {
    const [path, query] = this.url().split('?');
    return { parts: path.split('/').filter(Boolean), query: new URLSearchParams(query || '') };
  });

  constructor() {
    this.router.events.subscribe((e) => {
      if (!(e instanceof NavigationEnd)) return;
      this.url.set(e.urlAfterRedirects);
      document.documentElement.classList.toggle('v2', /^\/v2(\/|\?|$)/.test(e.urlAfterRedirects));
      if (!/^\/(stops\b|threads\b|albums?\b|about\b|v2\/(record|paths|eras|about)\b)/.test(e.urlAfterRedirects)) window.scrollTo(0, 0);
    });
  }
}
