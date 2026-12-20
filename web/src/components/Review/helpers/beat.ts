/** How often the review tells the server the owner is at work, and how long after their last key, click or scroll they
 * still count as working with no video playing: a rally watched again paused, a list read. */
export const BEAT_S = 10;
export const IDLE_S = 60;
// A video playing (a question's loops) or an apply waited on counts this long after the last input: longer, the owner has gone.
export const WAIT_IDLE_S = 300;

/** The seconds since the last beat to count as work (0: none), the page `visible`, `sinceInput` seconds after the last
 * input, a video `playing`, a run waited on (`busy`); a page asleep counts its beat only. */
export function worked(elapsed: number, visible: boolean, sinceInput: number, playing: boolean, busy: boolean): number {
  if (!visible || elapsed <= 0) {
    return 0;
  }
  const active = sinceInput < IDLE_S || ((playing || busy) && sinceInput < WAIT_IDLE_S);
  return active ? Math.min(elapsed, 3 * BEAT_S) : 0;
}

/** The rally the match tab's video at `at` (s) works on: the one playing, or the next one coming (the time between two goes
 * to the rally sought or about to be watched); null after the last. */
export function workedRally(spans: { key: number; end: number }[], at: number): number | null {
  return spans.find((r) => at <= r.end + 1)?.key ?? null;
}
