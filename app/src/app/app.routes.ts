import { Routes } from '@angular/router';
import { AboutComponent } from './page/about';
import { AlbumsComponent } from './page/albums';
import { BoardRedirectComponent } from './page/board-redirect';
import { PageComponent } from './page/page';
import { ThreadsComponent } from './page/threads';
import { AlbumComponent } from './views/album';
import { albumMatcher } from './views/album-pure';
import { recordMatcher } from './v2/pure';
import { V2RecordComponent } from './v2/record';
import { V2GlossaryComponent } from './v2/glossary';
import { V2HomeComponent } from './v2/home';
import { eraMatcher } from './v2/era-pure';
import { pathMatcher } from './v2/path-pure';
import { V2PathsComponent } from './v2/paths';
import { V2PlayersComponent } from './v2/players';

// The routes of docs/ux-map.md. `#/` opens the new version (trane-a123): it redirects to `#/v2`, its home (the search
// and the map, trane-a98), and the query stays. An old link `#/?p=<panes>` is from the time when `#/` was the legacy
// page: it lands on `#/stops`, the legacy page. `#/v2/record/<id>[/<track>]` is the record page, one route.
// `#/v2/paths` is the line of the paths; `#/v2/paths/<id>` is the same page with one path open under it (trane-a111).
// `#/v2/eras` is the second mode of the same screen, the line of the eras; `#/v2/eras/<id>` is the same page with one era
// open in it (trane-a122). It loads on demand.
// `#/v2/players` is the wall of the players and `#/v2/glossary` every style, era and term (trane-a112).
// `#/v2/about` states the method of the new version (trane-a114). It loads on demand too: few visits
// need it, and the first load of the app stays small.
// Legacy: `#/threads` the Threads tab; `#/albums`
// the Albums tab (trane-a71); `#/about` the About tab (trane-a84);
// `#/album/<id>` and `#/album/<id>/<track>` the album page, one route (trane-a64: the track page is gone, a track is a
// section of its album). Every old route (the board, the stop, pairing and concept pages) redirects into one of them:
// `redirectTo` where the target needs no data, a small component where it needs the timeline. An unknown address opens
// the board. The shell of the server and `index.html` read the hash by the same rule, before the app runs.
export const routes: Routes = [
  { path: '', redirectTo: ({ queryParams }) => (queryParams['p'] ? 'stops' : 'v2'), pathMatch: 'full' },
  { path: 'v2', component: V2HomeComponent, pathMatch: 'full' },
  { matcher: recordMatcher, component: V2RecordComponent },
  { matcher: pathMatcher, component: V2PathsComponent },
  { matcher: eraMatcher, loadComponent: () => import('./v2/eras').then((m) => m.V2ErasComponent) },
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
  { path: '**', redirectTo: 'v2' },
];
