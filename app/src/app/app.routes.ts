import { Routes } from '@angular/router';
import { BoardComponent } from './board/board';
import { AlbumComponent } from './views/album';
import { ConceptComponent } from './views/concept';
import { PairComponent } from './views/pair';
import { StopComponent } from './views/stop';
import { ThreadComponent } from './views/thread';
import { TrackComponent } from './views/track';

// The routes of docs/ux-map.md. `#/` goes to the board until the landing (trane-a47); `#/stop/<id>` is interim until the panel (trane-a46).
export const routes: Routes = [
  { path: '', redirectTo: 'board', pathMatch: 'full' },
  { path: 'board', component: BoardComponent },
  { path: 'album/:album/:track', component: TrackComponent },
  { path: 'album/:album', component: AlbumComponent },
  { path: 'pair/:id', component: PairComponent },
  { path: 'thread/:id', component: ThreadComponent },
  { path: 'concept/:id', component: ConceptComponent },
  { path: 'stop/:id/theory', component: StopComponent, data: { theory: true } },
  { path: 'stop/:id', component: StopComponent },
  { path: '**', redirectTo: '' },
];
