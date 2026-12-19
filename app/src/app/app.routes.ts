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
import { V2HomeComponent } from './v2/home';
import { V2PathComponent } from './v2/path';
import { V2PathsComponent } from './v2/paths';

// The routes of docs/ux-map.md. `#/` is the landing with the two doors (trane-a97): legacy and new. `#/stops` is the
// legacy page (it was `#/` too until trane-a97; no legacy route moved); `#/v2` is the home of the new version (the
// search and the map, trane-a98)
// and `#/v2/record/<id>[/<track>]` its record page, one route.
// `#/v2/paths` is the list of the paths and `#/v2/paths/<id>` one path (trane-a99).
// Legacy: `#/threads` the Threads tab; `#/albums`
// the Albums tab (trane-a71); `#/about` the About tab (trane-a84);
// `#/album/<id>` and `#/album/<id>/<track>` the album page, one route (trane-a64: the track page is gone, a track is a
// section of its album). Every old route (the board, the stop, pairing and concept pages) redirects into one of them:
// `redirectTo` where the target needs no data, a small component where it needs the timeline.
export const routes: Routes = [
  { path: '', component: LandingComponent, pathMatch: 'full' },
  { path: 'v2', component: V2HomeComponent, pathMatch: 'full' },
  { matcher: recordMatcher, component: V2RecordComponent },
  { path: 'v2/paths', component: V2PathsComponent },
  { path: 'v2/paths/:id', component: V2PathComponent },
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
