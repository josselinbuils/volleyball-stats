import { GOOD_M, QUESTIONS, type Level } from '@/components/Game/helpers/scenes';

/** Seconds to answer: a spot to find, a choice. */
export const LIMITS = { spot: 10, choice: 8 };
/** Once placed, the play quickens: its whole wait would last this long. */
export const PLACED_S = 2.5;

/** A spot's points by its distance to the textbook's: full within a metre, some until GOOD_M, a few just past it. */
export function spotPoints(metres: number): number {
  return metres <= 1 ? 100 : metres <= GOOD_M ? 70 : metres <= 2.5 ? 30 : 0;
}

/** A quick answer's extra points, up to 50, from the seconds left of `limit`. */
export const speedBonus = (left: number, limit: number) => Math.round((50 * Math.max(0, Math.min(limit, left))) / limit);

/** The points' multiplier after `streak` right answers in a row, this one counted. */
export const multiplier = (streak: number) => (streak >= 5 ? 3 : streak >= 3 ? 2 : 1);

/** A round's points: its base and speed bonus, times the streak's multiplier; none without base. */
export const roundPoints = (base: number, left: number, limit: number, streak: number) => (base > 0 ? (base + speedBonus(left, limit)) * multiplier(streak) : 0);

/** The stars of a game by its right answers: one for the match won, two from three quarters, three for all. */
export const stars = (right: number) => (right >= QUESTIONS ? 3 : right >= (QUESTIONS * 3) / 4 ? 2 : right > QUESTIONS / 2 ? 1 : 0);

export type Best = Partial<Record<Level, { score: number; stars: number }>>;
const KEY = 'game-best';

/** Each theme's best score and stars in this browser. */
export function loadBest(): Best {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '{}') as Best;
  } catch {
    return {};
  }
}

/** Keeps a game's score and stars where they beat the best, the bests after. */
export function saveBest(level: Level, score: number, earned: number): Best {
  const best = loadBest();
  const was = best[level];
  best[level] = { score: Math.max(was?.score ?? 0, score), stars: Math.max(was?.stars ?? 0, earned) };
  try {
    localStorage.setItem(KEY, JSON.stringify(best));
  } catch {
    // Not kept: the next visit starts over.
  }
  return best;
}
