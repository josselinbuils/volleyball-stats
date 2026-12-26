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
 * waiting with them; `analysis`: the one they name their rallies and touches by. */
export interface Kept {
  changes: ReportChanges;
  from: string;
  held?: Held;
  analysis?: string;
}

const keyOf = (name: string) => `review.unsaved.${name}`;

/** Keeps `changes`, made over the corrections `saved` on `analysis`, for the match `name`. No storage (a private window
 * full): kept in the page only, as before. */
export function keep(name: string, changes: ReportChanges, saved: Partial<ReportChanges>, held: Held = NONE_HELD, analysis?: string): void {
  try {
    localStorage.setItem(keyOf(name), JSON.stringify({ changes, from: JSON.stringify(saved), ...(held.checked.length || held.unchecked.length ? { held } : {}), analysis }));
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
    return {
      changes: found.changes,
      from: found.from,
      held: { checked: keys(found.held?.checked), unchecked: keys(found.held?.unchecked) },
      ...(typeof found.analysis === 'string' ? { analysis: found.analysis } : {}),
    };
  } catch {
    return null;
  }
}

/** What becomes of corrections kept, the server's saved ones now `saved`: taken back when those are still what they were
 * made over, or when an apply put just those in the page (`built`, the last ones it holds) (`restore`), dropped once saved
 * (`saved`), asked about when the saved ones changed otherwise since (`ask`: taken back, they would replace that change),
 * lost once the match was analysed again (`gone`: other rallies, other touches). */
export function fate(kept: Kept, saved: Partial<ReportChanges>, built: Partial<ReportChanges> = {}, analysis?: string): 'restore' | 'saved' | 'ask' | 'gone' {
  const now = JSON.stringify(saved);
  if (kept.analysis !== undefined && analysis !== undefined && kept.analysis !== analysis) {
    return 'gone';
  }
  if (now === JSON.stringify(kept.changes)) {
    return 'saved';
  }
  return now === kept.from || (!Object.keys(saved).length && JSON.stringify(built) === kept.from) ? 'restore' : 'ask';
}

/** What `changes` say beyond those the page was `built` with, for the page to take back after an apply: a join made twice
 * would take the next rally too. A touch the review had added, gone since, is a touch removed. One of the page's own
 * corrections undone meanwhile stays: the page no longer says what was there before it. */
export function beyond(changes: ReportChanges, built: Partial<ReportChanges>): ReportChanges {
  const without = <T>(now: T[] | undefined, then: T[] | undefined) => {
    const had = new Set((then ?? []).map((x) => JSON.stringify(x)));
    return (now ?? []).filter((x) => !had.has(JSON.stringify(x)));
  };
  const added = new Set((changes.added ?? []).map((a) => a.frame));
  const joined = new Set((built.rallies ?? []).filter((r) => r.join).map((r) => r.start));
  return {
    touches: [...without(changes.touches, built.touches), ...(built.added ?? []).filter((a) => !added.has(a.frame)).map((a) => ({ frame: a.frame, player: 'none' }))],
    added: without(changes.added, built.added),
    rallies: without(changes.rallies, built.rallies)
      .map(({ join, ...r }) => (join && !joined.has(r.start) ? { ...r, join } : r))
      .filter((r) => Object.keys(r).length > 1),
    splits: without(changes.splits, built.splits),
  };
}

const notesOf = (name: string) => `review.comments.${name}`;

/** The rallies' notes not saved yet for the match `name`, by the rally's key: kept in the browser as the corrections are. */
export function keptNotes(name: string): Record<string, string> {
  try {
    const found = JSON.parse(localStorage.getItem(notesOf(name)) ?? 'null') as unknown;
    return found && typeof found === 'object' ? Object.fromEntries(Object.entries(found).filter(([, text]) => typeof text === 'string')) : {};
  } catch {
    return {};
  }
}

/** Keeps the note `text` of `rally`, or drops it once saved (null). */
export function keepNote(name: string, rally: number, text: string | null): void {
  const { [rally]: _, ...others } = keptNotes(name);
  const notes = text === null ? others : { ...others, [rally]: text };
  try {
    if (Object.keys(notes).length) {
      localStorage.setItem(notesOf(name), JSON.stringify(notes));
    } else {
      localStorage.removeItem(notesOf(name));
    }
  } catch {
    // Kept in the page only.
  }
}
