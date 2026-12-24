import type { TFunction } from 'i18next';
import { explain, type Explained } from '@/lib/errors';

// `netlify.request`'s: the app's token refused, no answer. Here, not in `lib/errors.ts`: the public page shares that one.
const KNOWN: Record<string, string> = { netlify: 'netlify.signedOut', 'netlify unreachable': 'netlify.unreachable' };

/** A failure of Netlify's site in words, else as `explain`. */
export function netlifyFailure(t: TFunction, error: string | null | undefined, fallback?: string): Explained {
  const known = error && KNOWN[error.replace(/^\w+Error: /, '')];
  return known ? { text: t(known), detail: null, log: false } : explain(t, error, fallback);
}
