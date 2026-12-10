import type { Claim, CopySide } from '@/lib/review';

/** What the question says of a copy: null for what the two copies do not differ on. */
export type CopyFacts = { checked: number | null; changes: number | null; names: string[] };

/** What the two-copies question says of this machine's copy and of the server's: the rallies checked when their counts
 * differ, the changes the other lacks when either has some, the names it alone has. `best`: the one to keep when it alone
 * holds something the other lacks ('keep' this machine's, 'take' the server's). */
export function copyFacts(differs: Claim['differs']): { mine: CopyFacts; theirs: CopyFacts; best: 'keep' | 'take' | null } {
  if (!differs) {
    const unknown = { checked: null, changes: null, names: [] };
    return { mine: unknown, theirs: unknown, best: null };
  }
  const { mine, theirs } = differs;
  const facts = (side: CopySide): CopyFacts => ({
    checked: mine.checked === theirs.checked ? null : side.checked,
    changes: mine.changes + theirs.changes > 0 ? side.changes : null,
    names: side.names,
  });
  const more = (side: CopySide) => side.changes > 0 || side.names.length > 0;
  return { mine: facts(mine), theirs: facts(theirs), best: more(mine) === more(theirs) ? null : more(mine) ? 'keep' : 'take' };
}
