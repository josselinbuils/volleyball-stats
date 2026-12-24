import type { ReportChanges } from '@/lib/review';

/** The rallies checked and unchecked while a run went (an apply), by their key: saved once it ends (`useAutosave`). */
export interface Held {
  checked: number[];
  unchecked: number[];
}

export const NONE_HELD: Held = { checked: [], unchecked: [] };

/** The checks `older` then `newer` as one: what the newer say of a rally wins. */
export function mergeHeld(older: Held, newer: Held): Held {
  return {
    checked: [...new Set([...older.checked.filter((k) => !newer.unchecked.includes(k)), ...newer.checked])],
    unchecked: [...new Set([...older.unchecked.filter((k) => !newer.checked.includes(k)), ...newer.unchecked])],
  };
}

/** The Match tab's corrections not saved yet, kept in the browser until they are: a reload, a closed window or the review's
 * server stopping loses none. `from`: the corrections saved when they were kept, as the server gave them; `held`: the checks
 * waiting with them. */
export interface Kept {
  changes: ReportChanges;
  from: string;
  held?: Held;
}

const keyOf = (name: string) => `review.unsaved.${name}`;

/** Keeps `changes`, made over the corrections `saved`, for the match `name`. No storage (a private window full): kept in the
 * page only, as before. */
export function keep(name: string, changes: ReportChanges, saved: Partial<ReportChanges>, held: Held = NONE_HELD): void {
  try {
    localStorage.setItem(keyOf(name), JSON.stringify({ changes, from: JSON.stringify(saved), ...(held.checked.length || held.unchecked.length ? { held } : {}) }));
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
    if (!found || typeof found.from !== 'string' || !Array.isArray(found.changes?.touches)) {
      return null;
    }
    const keys = (x: unknown) => (Array.isArray(x) ? x.filter((k): k is number => Number.isInteger(k)) : []);
    return { changes: found.changes, from: found.from, held: { checked: keys(found.held?.checked), unchecked: keys(found.held?.unchecked) } };
  } catch {
    return null;
  }
}

/** What becomes of corrections kept, the server's saved ones now `saved`: taken back when those are still what they were
 * made over, or when an apply put just those in the page (`built`, the last ones it holds) (`restore`), dropped once saved
 * (`saved`), asked about when the saved ones changed otherwise since (`ask`: taken back, they would replace that change). */
export function fate(kept: Kept, saved: Partial<ReportChanges>, built: Partial<ReportChanges> = {}): 'restore' | 'saved' | 'ask' {
  const now = JSON.stringify(saved);
  if (now === JSON.stringify(kept.changes)) {
    return 'saved';
  }
  return now === kept.from || (!Object.keys(saved).length && JSON.stringify(built) === kept.from) ? 'restore' : 'ask';
}
