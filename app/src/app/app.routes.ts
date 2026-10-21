import { inject } from '@angular/core';
import { Router, Routes } from '@angular/router';
import { BoardComponent } from './board/board';
import { LandingComponent } from './landing/landing';
import { AlbumRedirectComponent } from './page/album-redirect';
import { PageComponent } from './page/page';
import { TrackComponent } from './views/track';

/** An old route into the board with its pane stack open, so links in content and in old Ask answers still work. */
const toBoard = (panes: (id: string) => string, focus = false) => ({ params }: { params: Record<string, string> }) => {
  const id = params['id'];
  return inject(Router).createUrlTree(['/board'], { queryParams: { ...(focus ? { at: id } : {}), p: panes(id) } });
};

// The routes of docs/ux-map.md. `#/` is the landing, on every visit; the board is one tap away. The page (trane-p5)
// is `#/stops`; trane-a58 moves it to `#/` and re-points the redirects below.
export const routes: Routes = [
  { path: '', component: LandingComponent, pathMatch: 'full' },
  { path: 'board', component: BoardComponent },
  { path: 'stops', component: PageComponent },
  { path: 'stops/:id', component: PageComponent },
  { path: 'album/:album/:track', component: TrackComponent },
  { path: 'album/:album', component: AlbumRedirectComponent },
  { path: 'pair/:id', redirectTo: toBoard((id) => `pair:${id}`) },
  { path: 'thread/:id', redirectTo: toBoard((id) => `thread:${id}`) },
  { path: 'concept/:id', redirectTo: toBoard((id) => `concept:${id}`) },
  { path: 'stop/:id/theory', redirectTo: toBoard((id) => `stop:${id},theory:${id}`, true) },
  { path: 'stop/:id', redirectTo: toBoard((id) => `stop:${id}`, true) },
  { path: '**', redirectTo: '' },
];
