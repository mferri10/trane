import { Routes } from '@angular/router';
import { AboutComponent } from './page/about';
import { AlbumsComponent } from './page/albums';
import { BoardRedirectComponent } from './page/board-redirect';
import { PageComponent } from './page/page';
import { ThreadsComponent } from './page/threads';
import { AlbumComponent } from './views/album';
import { albumMatcher } from './views/album-pure';

// The routes of docs/ux-map.md. `#/` is the page (`#/stops` is the same page); `#/threads` the Threads tab; `#/albums`
// the Albums tab (trane-a71); `#/about` the About tab (trane-a84);
// `#/album/<id>` and `#/album/<id>/<track>` the album page, one route (trane-a64: the track page is gone, a track is a
// section of its album). Every old route (the board, the stop, pairing and concept pages) redirects into one of them:
// `redirectTo` where the target needs no data, a small component where it needs the timeline.
export const routes: Routes = [
  { path: '', component: PageComponent, pathMatch: 'full' },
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
