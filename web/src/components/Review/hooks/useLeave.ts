import { useCallback, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { ask } from '@/components/ask';

/** Leaving (another tab, a reload, the window closed) saves what waits first (`flush`: whether all went): `mayLeave` asks
 * only when that failed, `leaving` holds that losing it was agreed to, until the page stays after all, and `onLose` drops
 * it. `waiting`: corrections not saved yet, a reload or a closed window asked about; not the page's own reload (`leave`): the
 * browser keeps them, saved after it (`kept`). */
export function useLeave(flush: () => Promise<boolean>, waiting: boolean, onLose: () => void = () => {}) {
  const { t } = useTranslation();
  const leaving = useRef(false);
  const flushNow = useRef(flush);
  flushNow.current = flush;
  const mayLeave = async () => {
    if (!(await flush())) {
      if (!(await ask({ title: t('review.unsaved'), confirm: t('review.unsavedLeave'), danger: true }))) {
        return false;
      }
      onLose();
    }
    leaving.current = true;
    return true;
  };
  useEffect(() => {
    if (!waiting) {
      return;
    }
    // New corrections: losing the earlier ones was agreed to (a leave then called off, an update cancelled), not these.
    leaving.current = false;
    const onLeave = (event: BeforeUnloadEvent) => {
      if (!leaving.current) {
        void flushNow.current();
        event.preventDefault();
      }
    };
    window.addEventListener('beforeunload', onLeave);
    return () => window.removeEventListener('beforeunload', onLeave);
  }, [waiting]);
  const leave = useCallback(() => {
    leaving.current = true;
    location.reload();
  }, []);
  return { mayLeave, leaving, leave };
}
