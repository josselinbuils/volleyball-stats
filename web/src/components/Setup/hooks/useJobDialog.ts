import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useRunning } from '@/hooks/useRunning';
import { call } from '@/lib/app';
import { explain, type Explained } from '@/lib/errors';
import type { Job } from '@/components/Setup/helpers/setup';

/** A dialog around one job of the app, its state read at `path` (`failed` when it never came) and each second while the job
 * runs: `send` starts it, `stop` stops it, why either was refused in `error`. */
export function useJobDialog<S extends { job: Job | null }>(path: string) {
  const { t } = useTranslation();
  const [state, setState] = useState<S | 'failed' | null>(null);
  const [error, setError] = useState<Explained | null>(null);
  // A result read: the next one's video is picked again.
  const [again, setAgain] = useState(false);
  const [doing, run] = useRunning();
  const job: S['job'] | null = state && state !== 'failed' ? state.job : null;
  const refresh = useCallback(async () => {
    const r = await call<S>(path);
    setState((was) => (r.ok ? r : was && was !== 'failed' ? was : 'failed'));
  }, [path]);
  useEffect(() => void refresh(), [refresh]);
  useEffect(() => {
    if (!job?.running) {
      return;
    }
    const timer = window.setInterval(() => void refresh(), 1000);
    return () => window.clearInterval(timer);
  }, [job?.running, refresh]);

  /** The job asked for, its new state shown; why not when refused. */
  const send = async (to: string, body: object): Promise<Explained | null> => {
    const r = await call<S>(to, body);
    if (!r.ok) {
      return explain(t, r.error);
    }
    setState(r);
    setAgain(false);
    return null;
  };
  const start = (to: string, body: object) =>
    run('start', async () => {
      setError(null);
      setError(await send(to, body));
    });
  const stop = () =>
    run('stop', async () => {
      const r = await call('stop', { id: job?.id });
      if (!r.ok) {
        setError(explain(t, r.error));
      }
      await refresh();
    });
  return { state, job, error, setError, again, setAgain, doing, send, start, stop };
}
