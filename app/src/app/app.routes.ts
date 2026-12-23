import { Routes } from '@angular/router';
import { AboutComponent } from './page/about';
import { AlbumsComponent } from './page/albums';
import { BoardRedirectComponent } from './page/board-redirect';
import { PageComponent } from './page/page';
import { ThreadsComponent } from './page/threads';
import { AlbumComponent } from './views/album';
import { albumMatcher } from './views/album-pure';
import { LandingComponent } from './v2/landing';
import { recordMatcher } from './v2/pure';
import { V2RecordComponent } from './v2/record';
import { V2GlossaryComponent } from './v2/glossary';
import { V2HomeComponent } from './v2/home';
import { pathMatcher } from './v2/path-pure';
import { V2PathsComponent } from './v2/paths';
import { V2PlayersComponent } from './v2/players';

// The routes of docs/ux-map.md. `#/` is the landing with the two doors (trane-a97): legacy and new. `#/stops` is the
// legacy page (it was `#/` too until trane-a97; no legacy route moved); `#/v2` is the home of the new version (the
// search and the map, trane-a98)
// and `#/v2/record/<id>[/<track>]` its record page, one route.
// `#/v2/paths` is the line of the paths; `#/v2/paths/<id>` is the same page with one path open under it (trane-a111).
// `#/v2/players` is the wall of the players and `#/v2/glossary` every style, era and term (trane-a112).
// `#/v2/about` states the method of the new version (trane-a114). It is the one page that loads on demand: few visits
// need it, and the first load of the app stays small.
// Legacy: `#/threads` the Threads tab; `#/albums`
// the Albums tab (trane-a71); `#/about` the About tab (trane-a84);
// `#/album/<id>` and `#/album/<id>/<track>` the album page, one route (trane-a64: the track page is gone, a track is a
// section of its album). Every old route (the board, the stop, pairing and concept pages) redirects into one of them:
// `redirectTo` where the target needs no data, a small component where it needs the timeline.
export const routes: Routes = [
  { path: '', component: LandingComponent, pathMatch: 'full' },
  { path: 'v2', component: V2HomeComponent, pathMatch: 'full' },
  { matcher: recordMatcher, component: V2RecordComponent },
  { matcher: pathMatcher, component: V2PathsComponent },
  { path: 'v2/players', component: V2PlayersComponent },
  { path: 'v2/glossary', component: V2GlossaryComponent },
  { path: 'v2/about', loadComponent: () => import('./v2/about').then((m) => m.V2AboutComponent) },
  { path: 'stops', component: PageComponent },
  { path: 'stops/:id', component: PageComponent },
  { path: 'threads', component: ThreadsComponent },
  { path: 'threads/:id', component: ThreadsComponent },
  { path: 'albums', component: AlbumsComponent },
  { path: 'about', component: AboutComponent },
  { matcher: albumMatcher, component: AlbumComponent },
  { path: 'board', component: BoardRedirectComponent },
  { path: 'stop/:id/theory', redirectTo: 'stops/:id' },
  { path: 'stop/:id', redirectTo: 'stops/:id' },
  { path: 'pair/:id', redirectTo: ({ params }) => `/stops?p=pair:${params['id']}` },
  { path: 'thread/:id', redirectTo: 'threads/:id' },
  { path: 'concept/:id', redirectTo: ({ params }) => `/stops?p=concept:${params['id']}` },
  { path: '**', redirectTo: '' },
];
