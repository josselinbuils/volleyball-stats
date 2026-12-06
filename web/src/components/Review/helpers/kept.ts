import type { ReportChanges } from '@/lib/review';

/** The Match tab's corrections not saved yet, kept in the browser until they are: a reload, a closed window or the review's
 * server stopping loses none. `from`: the corrections saved when they were kept, as the server gave them. */
export interface Kept {
  changes: ReportChanges;
  from: string;
}

const keyOf = (name: string) => `review.unsaved.${name}`;

/** Keeps `changes`, made over the corrections `saved`, for the match `name`. No storage (a private window full): kept in the
 * page only, as before. */
export function keep(name: string, changes: ReportChanges, saved: Partial<ReportChanges>): void {
  try {
    localStorage.setItem(keyOf(name), JSON.stringify({ changes, from: JSON.stringify(saved) }));
  } catch {
    // Kept in the page only.
  }
}

export function forget(name: string): void {
  try {
    localStorage.removeItem(keyOf(name));
  } catch {
    // Nothing kept.
  }
}

/** The corrections kept for the match `name`, null without any. */
export function readKept(name: string): Kept | null {
  try {
    const found = JSON.parse(localStorage.getItem(keyOf(name)) ?? 'null') as Partial<Kept> | null;
    return found && typeof found.from === 'string' && Array.isArray(found.changes?.touches) ? (found as Kept) : null;
  } catch {
    return null;
  }
}

/** What becomes of corrections kept, the server's saved ones now `saved`: taken back when those are still what they were
 * made over (`restore`), dropped once saved (`saved`), asked about when the saved ones changed otherwise since (`ask`: taken
 * back, they would replace that change). */
export function fate(kept: Kept, saved: Partial<ReportChanges>): 'restore' | 'saved' | 'ask' {
  const now = JSON.stringify(saved);
  if (now === JSON.stringify(kept.changes)) {
    return 'saved';
  }
  return now === kept.from ? 'restore' : 'ask';
}
