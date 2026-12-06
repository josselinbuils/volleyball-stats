import { useEffect, useRef, useState } from 'react';

// While the app answers, it is asked this often whether it still does; gone, this often whether it is back.
const UP_EVERY_MS = 2000;
const DOWN_EVERY_MS = 1000;
// A request unanswered this long gets none (a closed port can let it wait, under WSL): longer while the app answered, as
// a busy one may be slow.
const UP_WAIT_MS = 5000;
const DOWN_WAIT_MS = 2000;
/** Gone this long, the app is not restarting: it stopped. */
export const GONE_MS = 60_000;

/** Whether the review's server answers: `restarting` once it no longer does, `gone` after `GONE_MS`, null while it does;
 * `onBack` once it answers again. */
export function useAppDown(onBack: () => void): 'restarting' | 'gone' | null {
  const [down, setDown] = useState<'restarting' | 'gone' | null>(null);
  const back = useRef(onBack);
  back.current = onBack;
  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;
    let since: number | null = null;
    const check = async () => {
      // Any answer is the server's: only a request that gets none says it is gone.
      const up = await fetch('current', { cache: 'no-store', signal: AbortSignal.timeout(since === null ? UP_WAIT_MS : DOWN_WAIT_MS) }).then(
        () => true,
        () => false,
      );
      if (stopped) {
        return;
      }
      if (up && since !== null) {
        since = null;
        setDown(null);
        back.current();
      } else if (!up) {
        since ??= Date.now();
        setDown(Date.now() - since < GONE_MS ? 'restarting' : 'gone');
      }
      timer = window.setTimeout(() => void check(), since === null ? UP_EVERY_MS : DOWN_EVERY_MS);
    };
    timer = window.setTimeout(() => void check(), UP_EVERY_MS);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, []);
  return down;
}
