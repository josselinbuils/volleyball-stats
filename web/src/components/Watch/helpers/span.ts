import type { Rally } from '@/lib/match';
import { AFTER, BEFORE } from '@/lib/playlist';
import { REPLAY_S, SET_TOLD_S } from '@/components/Watch/helpers/director';

/** The stretch of video the filter allows: the whole video with every rally shown (`all`), else
 * from a touch clip's start before the first shown rally (its serve) to the end of the last's score
 * being told and its replay (the broadcast's, longer than a touch clip's end). */
export function span(rallies: Rally[], all: boolean, duration: number): { start: number; end: number } {
  if (all || !rallies.length) {
    return { start: 0, end: duration };
  }
  return { start: Math.max(0, rallies[0].start - BEFORE), end: Math.min(duration, rallies[rallies.length - 1].end + Math.max(AFTER, SET_TOLD_S + REPLAY_S)) };
}
