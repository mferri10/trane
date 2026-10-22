// The vocabulary of a pane link into the page: `<record>`, or a track as `<record>:<track>` (a colon, because Angular
// encodes `/` in a query). The board wrote it as `at=`; the page reads it off `data-go` and the board redirect off the
// old URL. Pure.

export const atOf = (record: string, track?: string | null): string => (track ? `${record}:${track}` : record);
export const splitAt = (at: string | null): { record: string | null; track: string | null } => {
  if (!at) return { record: null, track: null };
  const i = at.indexOf(':');
  return i < 0 ? { record: at, track: null } : { record: at.slice(0, i), track: at.slice(i + 1) };
};
