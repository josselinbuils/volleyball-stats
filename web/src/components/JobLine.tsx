import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { JobProgress } from '@/components/JobProgress';
import { jobFailure } from '@/components/helpers/jobFailure';
import { useFormat } from '@/lib/format';
import type { Job } from '@/components/Setup/helpers/setup';

/** A job of the Site tab, with its stage ("match": the `n`th of `of`) and the seconds spent and left while it runs,
 * `late` once those left are unknown. */
export type Told = Job & { n?: number | null; of?: number | null; elapsed?: number; left?: number | null; late?: boolean };

/** A job's last run: running (its bar, what it does after `lead` and the time left), failed with its reason, or done and
 * when (unless `quiet`: the card already says it). */
export function JobLine({ job, running, quiet, lead }: { job: Told | null; running: string; quiet?: boolean; lead?: string }) {
  const { t } = useTranslation();
  const f = useFormat();
  if (!job || (quiet && !job.running && !job.failed)) {
    return null;
  }
  if (job.running) {
    return (
      <JobProgress label={running} fraction={job.progress ?? null} part={job.part} left={job.left} elapsed={job.elapsed} late={job.late} battery={job.battery} task={job.id}>
        {job.stage ? [lead, t(`server.stage.${job.stage}`, { n: job.n, of: job.of, defaultValue: running })].filter(Boolean).join(' · ') : (lead ?? running)}
      </JobProgress>
    );
  }
  if (job.failed) {
    return <ErrorNote {...jobFailure(t, job)} />;
  }
  return <p className="text-muted-foreground">{t('server.done', { at: f.when(new Date((job.ended ?? job.started) * 1000).toISOString()) })}</p>;
}
