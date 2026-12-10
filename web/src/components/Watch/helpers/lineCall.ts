import type { Rally } from '@/lib/match';

/** A ball landing near a line at a rally's end, in or out as the point went, and the referee's call when the review says
 * it was wrong (`web.line_calls`, in data.js: the camera zooms on their bounce, which the hosted video holds). `mark` when the measured landing agrees: where it was then, in metres, `line` the one it is told against. */
export interface LineCall {
  rally: number;
  /** The bounce, in seconds of the video. */
  t: number;
  in: boolean;
  wrongCall: boolean;
  mark: { x: number; y: number; line: 'end' | 'side' } | null;
}

/** The one of `calls` (line calls, or a rally's other moments to tell: its playing faults) shown at `time`: from `after`
 * seconds past its moment for `hold` seconds, until the next rally starts. */
export function callAt<T extends { rally: number; t: number }>(calls: T[], rallies: Rally[], time: number, after: number, hold: number): T | null {
  const call = calls.findLast((c) => c.t + after <= time);
  if (!call || time > call.t + after + hold) {
    return null;
  }
  const next = rallies[call.rally + 1];
  return next && time >= next.start ? null : call;
}
