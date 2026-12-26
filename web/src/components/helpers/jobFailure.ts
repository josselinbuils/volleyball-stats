import type { TFunction } from 'i18next';
import { netlifyFailure } from '@/components/helpers/netlify';
import type { Job } from '@/components/Setup/helpers/setup';
import type { Explained } from '@/lib/errors';

/** Why a job failed, in words: the cause the app found (`jobs.why`: a full disk, the computer stopped…), else its error. */
export function jobFailure(t: TFunction, job: Pick<Job, 'error' | 'why' | 'drive'>): Explained {
  const cut = job.error === 'interrupted';
  const why = job.why ?? (cut ? 'closed' : null);
  return why ? { text: t(`app.why.${why}`, { drive: job.drive, context: job.drive ? 'drive' : undefined }), detail: cut ? null : (job.error ?? null), log: true } : netlifyFailure(t, job.error);
}
