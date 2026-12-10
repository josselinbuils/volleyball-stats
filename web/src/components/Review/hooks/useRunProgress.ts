import { useEffect, useState } from 'react';
import { readFailure, type Failure } from '@/lib/review';

/** Where the server's run stands: its step (and the pipeline's stage), which of how many, the time spent and left,
 * whether it takes longer than last time, and whether its step can be stopped (`stops`). */
export type RunProgress = { fraction: number; part: number | null; step: string; stage: string | null; n: number; of: number; elapsed: number; left: number; late: boolean; stops: boolean };

/** Whether the server runs a step now (false when it does not answer). */
export async function runGoing(): Promise<boolean> {
  try {
    return !!((await (await fetch('progress')).json()) as { steps?: string[] }).steps;
  } catch {
    return false;
  }
}

// How often the bar asks where the run stands: each ask once the last one answered.
const POLL_MS = 400;

/** The server's run as `progress`, followed by `watch` (it returns what stops it, `ended` once none goes). `follow` waits
 * for the run to end: the page reloaded then, else `onFailed` given why; a run going as the page opened (`running`) is
 * followed at once. */
export function useRunProgress(running: string | undefined, onFailed: (failure: Failure) => void) {
  const [progress, setProgress] = useState<RunProgress | null>(null);
  const watch = (ended?: () => void) => {
    let stopped = false;
    let timer: number | undefined;
    const poll = async () => {
      try {
        const p = (await (await fetch('progress')).json()) as {
          steps?: string[];
          done: number;
          stage: string | null;
          elapsed: number;
          left: number;
          late: boolean;
          part?: number | null;
          fraction: number;
          stops?: boolean;
        };
        if (stopped) {
          return;
        }
        if (p.steps) {
          setProgress({
            fraction: p.fraction,
            part: p.part ?? null,
            step: p.steps[p.done],
            stage: p.stage,
            n: p.done + 1,
            of: p.steps.length,
            elapsed: p.elapsed,
            left: p.left,
            late: p.late,
            stops: !!p.stops,
          });
        } else {
          ended?.();
        }
      } catch {
        // The bar waits for the next poll.
      }
      if (!stopped) {
        timer = window.setTimeout(() => void poll(), POLL_MS);
      }
    };
    timer = window.setTimeout(() => void poll(), POLL_MS);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  };
  const follow = () => {
    const stop = watch(async () => {
      stop();
      const failed = await readFailure();
      if (!failed) {
        location.reload();
        return;
      }
      setProgress(null);
      onFailed(failed);
    });
    return stop;
  };
  useEffect(() => {
    if (running) {
      return follow();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, as the page opens
  }, [running]);
  return { progress, setProgress, watch, follow };
}
