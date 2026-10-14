// Listener preferences that outlive a route: Listen blind and Edit mode. Same localStorage keys as before.

import { Injectable, signal } from '@angular/core';
import { store } from './util';

@Injectable({ providedIn: 'root' })
export class PrefsService {
  /** Listen blind hides the scaffold: grid, section strip, lanes, note markers and note texts. It stays on
   * until the listener turns it off. */
  readonly blind = signal(store.get('trane-blind') === '1');
  readonly edit = signal(store.get('trane-edit') === '1');

  setBlind(on: boolean): void { this.blind.set(on); store.set('trane-blind', on ? '1' : '0'); }
  setEdit(on: boolean): void { this.edit.set(on); store.set('trane-edit', on ? '1' : '0'); }
}
