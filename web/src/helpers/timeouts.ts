import type { Rally, Timeout } from '@/lib/match';

// No timeout is this short (30 s by the rules): one that is was cut out of a hosted copy (`timeline.plan`).
const CUT_S = 5;

/** `timeouts` as the video shows them: one cut out of a copy lasts what was kept between the rallies around it. */
export function shownTimeouts(timeouts: Timeout[], rallies: Pick<Rally, 'start' | 'end'>[]): Timeout[] {
  return timeouts.map((o) => {
    const next = rallies.findIndex((r) => r.start >= o.start);
    if (o.end - o.start >= CUT_S || next < 1) {
      return o;
    }
    return { ...o, start: Math.min(o.start, rallies[next - 1].end), end: Math.max(o.end, rallies[next].start) };
  });
}
