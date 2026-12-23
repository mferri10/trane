// Pure, tested (`about-pure.spec.ts`): what the About page of the new version computes (trane-a114). The board in
// small, the stages of an ingest, the kept list of one record, the words of a stance.

import type { Layer, Places, V2Connection, V2RecordLine, V2Text } from './types';

/** A kept connection as the bundle carries it since trane-a108 (`connections/<id>.json`, Architecture, The v2
 * bundle): the list of this record that holds it, and the text of the pair. */
export interface AboutSentence { text: string; memory: boolean }
export interface AboutStory { head: string; body: string; sentences: AboutSentence[]; sources: V2Text['sources'] }
export type AboutRow = V2Connection & { curated?: { list: 'alike' | 'apart'; position: number } | null; story?: AboutStory | null };

/** A stage of the ingest (`trane/v2/ingest/stages.py`, `STAGES`) in the words of the page. `model`: the stage calls a
 * model. A stage that the page does not know yet shows its own name. */
const STAGE: Record<string, [string, boolean]> = {
  resolve: ['Record', false], stems: ['Stems', false], evidence: ['Evidence', true], harvest: ['Literature', true], pack: ['Claims', true],
  tags: ['Tags', true], connect: ['Connections', true], curate: ['Curator', true], write: ['Texts', true], panels: ['Panels', true],
  paths: ['Paths', true], build: ['Bundle', false], push: ['Cloud', false],
};
export function stageView(names: string[]): { name: string; label: string; model: boolean }[] {
  return names.map((name) => ({ name, label: STAGE[name]?.[0] ?? name, model: STAGE[name]?.[1] ?? false }));
}

/** The school of criticism of a source, in plain words (Architecture, Stance). */
const STANCE: Record<string, string> = {
  formal: 'the form of the music', social: 'the society around the music', interaction: 'the band as a conversation',
  historiography: 'the writing about jazz', idiom: 'the blues idiom', musician: 'the musician’s own words', press: 'the press of the day',
  reference: 'a reference work',
};
export function stanceWords(stance: string): string | null { return STANCE[stance] ?? null; }

/** The board in small: each record a square at its place of the wide arrangement, each kept pair a curve that sags
 * like a line of the board. Everything is in percent of the box, so the picture has no size of its own. `ratio`:
 * width over height. `side`: the side of a square in percent of the width. */
export interface MiniBoard { ratio: number; side: number; cards: { id: string; x: number; y: number }[]; curves: string[] }
export function miniBoard(places: Places, pairs: { a: string; b: string }[], card = 160): MiniBoard | null {
  const ids = Object.keys(places);
  if (!ids.length) return null;
  const xs = ids.map((i) => places[i][0]), ys = ids.map((i) => places[i][1]), pad = card * 0.7;
  const x0 = Math.min(...xs) - pad, y0 = Math.min(...ys) - pad, w = Math.max(...xs) + pad - x0, h = Math.max(...ys) + pad - y0;
  const px = (x: number) => ((x - x0) / w) * 100, py = (y: number) => ((y - y0) / h) * 100, f = (n: number) => n.toFixed(2);
  const curves: string[] = [];
  for (const { a, b } of pairs) {
    const p = places[a], q = places[b];
    if (!p || !q) continue;
    const dx = q[0] - p[0], dy = q[1] - p[1], len = Math.hypot(dx, dy) || 1, sag = Math.min(150, len * 0.15);
    const cx = (p[0] + q[0]) / 2 + (-dy / len) * sag, cy = (p[1] + q[1]) / 2 + (dx / len) * sag;
    curves.push(`M${f(px(p[0]))} ${f(py(p[1]))}Q${f(px(cx))} ${f(py(cy))} ${f(px(q[0]))} ${f(py(q[1]))}`);
  }
  return { ratio: w / h, side: (card / w) * 100, cards: ids.map((id) => ({ id, x: px(places[id][0]), y: py(places[id][1]) })), curves };
}

const LAYERS: [Layer, string][] = [['social', 'Players'], ['historical', 'Time'], ['critical', 'Critics'], ['sound', 'Sound'], ['tune', 'Tunes']];

/** The kept list of one record: the records alike first, then the records apart, each in the curator's order, with
 * the head of its text and the layers of the scaffold that carry it. No layer: the books or the curator brought it. */
export interface KeptRow { other: string; title: string; year: number | null; list: 'alike' | 'apart'; head: string; layers: string[] }
export function keptRows(rows: AboutRow[], records: Map<string, V2RecordLine>): KeptRow[] {
  return rows.filter((r) => r.curated && records.has(r.other))
    .sort((a, b) => (a.curated!.list === b.curated!.list ? a.curated!.position - b.curated!.position : a.curated!.list === 'alike' ? -1 : 1))
    .map((r) => ({
      other: r.other, title: records.get(r.other)!.title, year: records.get(r.other)!.year, list: r.curated!.list, head: r.story?.head ?? '',
      layers: LAYERS.filter(([k]) => r.layers?.[k]).map(([, name]) => name),
    }));
}

/** "2 of 39 records came in by a job. The other 37 came from the first version." */
export function cameWords(job: number, all: number): string {
  const one = (n: number) => `${n} ${n === 1 ? 'record' : 'records'}`;
  if (!job) return `No record came in by a job yet. All ${all} came from the first version.`;
  return job >= all ? `All ${one(all)} came in by a job.` : `${job} of ${one(all)} came in by a job. The other ${all - job} came from the first version.`;
}

/** "three horns, one lane": how many people share the horn lane, in words up to twelve. */
const COUNT = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve'];
export function shareWords(n: number): string | null { return n > 1 ? `${COUNT[n] ?? n} players, one lane` : null; }
