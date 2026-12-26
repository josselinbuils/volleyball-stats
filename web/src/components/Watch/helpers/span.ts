import type { Rally } from '@/lib/match';
import { AFTER, BEFORE, PAD } from '@/lib/playlist';
import { REPLAY_S, SET_TOLD_S } from '@/components/Watch/helpers/director';

/** The stretch of video the filter allows: the whole video with every rally shown (`all`), else
 * from a touch clip's start before the first shown rally (its serve) to the end of the last's score
 * being told and its replay (the broadcast's, longer than a touch clip's end); never into a rally of `every` not shown,
 * left as the broadcast leaves it: a video with the breaks cut has the next set's serve seconds after. */
export function span(rallies: Rally[], all: boolean, duration: number, every: Rally[] = rallies): { start: number; end: number } {
  if (all || !rallies.length) {
    return { start: 0, end: duration };
  }
  const first = rallies[0];
  const last = rallies[rallies.length - 1];
  const before = every.filter((r) => r.end <= first.start).at(-1);
  const after = every.find((r) => r.start >= last.end);
  const start = Math.max(0, first.start - BEFORE, before?.end ?? 0);
  const end = Math.min(duration, last.end + Math.max(AFTER, SET_TOLD_S + REPLAY_S), after ? Math.max(last.end, after.start - PAD) : duration);
  return { start, end };
}
