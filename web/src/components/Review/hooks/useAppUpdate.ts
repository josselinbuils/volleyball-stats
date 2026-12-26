import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { jobFailure } from '@/components/helpers/jobFailure';
import type { Told } from '@/components/JobLine';
import type { AppState } from '@/components/Setup/helpers/setup';
import { call } from '@/lib/app';
import { explain, type Explained } from '@/lib/errors';
import { analysedAgain } from '@/lib/review';

// How often the review asks how the app's update goes.
const UPDATE_POLL_MS = 3000;

/** The app's update (learn.update): it may make this match again, so the page waits for it (`follow`, at once when
 * `updating`), then goes on what it made (`onDone`, a reload); `busy` says it runs. */
export function useAppUpdate(updating: boolean, busy: (on: 'update' | null) => void, onDone: () => void) {
  const { t } = useTranslation();
  const [update, setUpdate] = useState<Told | null>(null);
  const [updateError, setUpdateError] = useState<Explained | null>(null);
  const follow = useCallback(() => {
    busy('update');
    setUpdateError(null);
    const check = async () => {
      const found = await call<AppState>('state');
      // The app not answering (restarting, stopped): said, and asked again; the update may still be running.
      if (!found.ok) {
        setUpdateError(explain(t, found.error));
        return;
      }
      setUpdateError(null);
      const job = found.learn.job;
      if (job?.running) {
        setUpdate(job);
        return;
      }
      window.clearInterval(timer);
      // Failed once this match was analysed again: its rallies are no longer this page's.
      if (job?.failed && !(await analysedAgain())) {
        setUpdate(null);
        busy(null);
        setUpdateError(jobFailure(t, job));
        return;
      }
      onDone();
    };
    const timer = window.setInterval(() => void check(), UPDATE_POLL_MS);
    void check();
  }, [t, busy, onDone]);
  useEffect(() => {
    if (updating) {
      follow();
    }
  }, [updating, follow]);
  return { update, updateError, setUpdateError, follow };
}
