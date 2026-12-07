import type { At, Diagram } from '@/components/Drills/helpers/drills';

/** One beat of a drill's animation: the balls flying and the players running at the same time, by their index. */
export interface Beat {
  balls: number[];
  runs: number[];
  seconds: number;
}

// How near a run's end must be to a ball's end or start to go with it, in metres.
const NEAR = 1.6;
// A beat's time: a base, plus the longest path at a ball's pace.
const BASE = 0.6;
const PACE = 14;

const far = (a: At, b: At) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const same = (a: At, b: At) => far(a, b) < 0.05;

/** The beats a drill plays, in order: each ball after the last; a run with the ball it meets (ending where the ball
 * lands), or just before the first ball it starts (ending where that ball leaves); the others after the balls, one at a
 * time when they leave from the same spot (a player's two directions), else together (players swapping). Empty when
 * nothing moves. */
export function beats(d: Diagram): Beat[] {
  const balls = d.balls ?? [];
  const runs = d.runs ?? [];
  const during = balls.map((): number[] => []);
  const before = balls.map((): number[] => []);
  const after: number[] = [];
  runs.forEach(([, end], r) => {
    const meets = balls.findIndex(([, to]) => far(to, end) < NEAR);
    const leaves = balls.findIndex(([from]) => far(from, end) < NEAR);
    if (meets >= 0 && (leaves < 0 || meets <= leaves)) {
      during[meets].push(r);
    } else if (leaves >= 0) {
      before[leaves].push(r);
    } else {
      after.push(r);
    }
  });
  const time = (paths: [At, At][]) => BASE + Math.max(0, ...paths.map(([a, b]) => far(a, b))) / PACE;
  const out: Beat[] = [];
  balls.forEach((ball, b) => {
    if (before[b].length) {
      out.push({ balls: [], runs: before[b], seconds: time(before[b].map((r) => runs[r])) });
    }
    out.push({ balls: [b], runs: during[b], seconds: time([ball, ...during[b].map((r) => runs[r])]) });
  });
  const shared = after.some((r) => after.some((o) => o !== r && same(runs[o][0], runs[r][0])));
  for (const group of shared ? after.map((r) => [r]) : after.length ? [after] : []) {
    out.push({ balls: [], runs: group, seconds: time(group.map((r) => runs[r])) });
  }
  return out;
}
