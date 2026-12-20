import type { TFunction } from 'i18next';

/** A failure in words: `text`, the server's own words as `detail` (often technical, shown small below it), `log` when the
 * app's log may tell more. */
export type Explained = { text: string; detail: string | null; log: boolean };

// The codes a server's refusal names, said the same way everywhere.
const KNOWN: Record<string, string> = {
  network: 'error.noAnswer',
  busy: 'error.busy',
  updating: 'error.updating',
  undoLost: 'error.undoLost',
  running: 'error.running',
  'newer code online: update the app': 'error.newerCode',
};

/** Whether a request was refused for a reason of its own (`refused`: the server busy, the page late, no answer at all), not
 * stopped by a step that failed. */
export const refusedFor = (refused: string | undefined) => !!refused && (refused === 'stale' || refused in KNOWN || diskError(refused) !== null);

/** Too little room on the disk ("disk:120", or "disk:120:C:" when WSL's disk grows on a fuller Windows drive, app.py's
 * `room_for`): its text key and values, null for another error. */
export function diskError(error: string | null | undefined): [string, Record<string, string>] | null {
  const code = error?.replace(/^\w+Error: /, '');
  if (!code?.startsWith('disk:')) {
    return null;
  }
  const [gb, drive] = code.slice('disk:'.length).split(/:(.*)/);
  return ['error.disk', drive ? { gb, drive, context: 'drive' } : { gb }];
}

/** A failure already named by `text` (its status line): the server's `error` below it, in words when its code is known,
 * with the log's link. */
export function failedAs(t: TFunction, text: string, error: string): Explained {
  const found = explain(t, error);
  return { text, detail: found.detail ?? found.text, log: true };
}

/** A request that threw in words: the server's refusal (lib/review's `post` names it `refused`) when it gave one. */
export function refusal(t: TFunction, thrown: unknown, fallback?: string): Explained {
  return explain(t, (thrown as { refused?: string } | null)?.refused, fallback);
}

/** A server's refusal `error` in words: its code's sentence when known, else `fallback`'s (with `values`) with the server's
 * words as the detail. */
export function explain(t: TFunction, error: string | null | undefined, fallback = 'error.failed', values?: Record<string, unknown>): Explained {
  // A job's error is its traceback's last line: the exception's name before its words.
  const known = error && KNOWN[error.replace(/^\w+Error: /, '')];
  if (known) {
    return { text: t(known), detail: null, log: false };
  }
  const disk = diskError(error);
  if (disk) {
    return { text: t(...disk), detail: null, log: false };
  }
  return { text: t(fallback, values), detail: error || null, log: true };
}
