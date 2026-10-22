import { Routes } from '@angular/router';
import { AlbumRedirectComponent } from './page/album-redirect';
import { BoardRedirectComponent } from './page/board-redirect';
import { PageComponent } from './page/page';
import { ThreadsComponent } from './page/threads';
import { TrackComponent } from './views/track';

// The routes of docs/ux-map.md. `#/` is the page (`#/stops` is the same page); `#/threads` the Threads tab; the track
// page is its own. Every old route (the board, the stop, pairing and concept pages, the album page) redirects into one
// of them: `redirectTo` where the target needs no data, a small component where it needs the timeline or a record.
export const routes: Routes = [
  { path: '', component: PageComponent, pathMatch: 'full' },
  { path: 'stops', component: PageComponent },
  { path: 'stops/:id', component: PageComponent },
  { path: 'threads', component: ThreadsComponent },
  { path: 'threads/:id', component: ThreadsComponent },
  { path: 'album/:album/:track', component: TrackComponent },
  { path: 'album/:album', component: AlbumRedirectComponent },
  { path: 'board', component: BoardRedirectComponent },
  { path: 'stop/:id/theory', redirectTo: ({ params }) => `/stops/${params['id']}?p=theory:${params['id']}` },
  { path: 'stop/:id', redirectTo: 'stops/:id' },
  { path: 'pair/:id', redirectTo: ({ params }) => `/stops?p=pair:${params['id']}` },
  { path: 'thread/:id', redirectTo: 'threads/:id' },
  { path: 'concept/:id', redirectTo: ({ params }) => `/stops?p=concept:${params['id']}` },
  { path: '**', redirectTo: '' },
];
