import { Routes } from '@angular/router';
import { AlbumComponent } from './views/album';
import { ConceptComponent } from './views/concept';
import { IndexComponent } from './views/index';
import { PairComponent } from './views/pair';
import { StopComponent } from './views/stop';
import { ThreadComponent } from './views/thread';
import { TrackComponent } from './views/track';

// The routes of docs/ux-map.md. `#/` and `#/stop/<id>` are interim until the board and the panel land.
export const routes: Routes = [
  { path: '', component: IndexComponent },
  { path: 'album/:album/:track', component: TrackComponent },
  { path: 'album/:album', component: AlbumComponent },
  { path: 'pair/:id', component: PairComponent },
  { path: 'thread/:id', component: ThreadComponent },
  { path: 'concept/:id', component: ConceptComponent },
  { path: 'stop/:id/theory', component: StopComponent, data: { theory: true } },
  { path: 'stop/:id', component: StopComponent },
  { path: '**', redirectTo: '' },
];
