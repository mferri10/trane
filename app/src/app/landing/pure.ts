// The landing's pure part: the window one lit note spans on the strip.

import type { Note } from '../core/types';

/** From `lead` seconds before the note (so its marker sits inside the window) to the next authored note, or to the
 * end of the track. Null when the note is not there. */
export function noteWindow(notes: Note[], id: string, duration: number, lead = 8): [number, number] | null {
  const authored = notes.filter((n) => n.kind !== 'literature').sort((p, q) => p.t - q.t);
  const i = authored.findIndex((n) => n.id === id);
  if (i < 0) return null;
  const next = authored[i + 1];
  return [Math.max(0, authored[i].t - lead), next ? next.t : duration];
}
