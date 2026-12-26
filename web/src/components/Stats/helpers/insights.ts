import type { Contact } from '@/lib/match';
import type { Stat, Stats } from '@/components/Stats/helpers/stats';

// A rate stands out with at least MIN_TRIES attempts on both sides and a gap of GAP or more.
const MIN_TRIES = 5;
const GAP = 0.2;

/** A rate measured on an action's attempts (`of`) and the touches it counts (`picked`). */
const RATES: { key: string; of: Stat; picked: (s: Stats) => Contact[] }[] = [
  { key: 'aces', of: 'serves', picked: (s) => s.aces },
  { key: 'goodReceptions', of: 'receptions', picked: (s) => s.receptions.filter((c) => !s.missed.includes(c) && !s.unattacked.includes(c)) },
  { key: 'perfectPasses', of: 'rated', picked: (s) => s.perfect },
  { key: 'kills', of: 'attacks', picked: (s) => s.kills },
  { key: 'cleanDigs', of: 'digs', picked: (s) => s.digs.filter((c) => !s.digFaults.includes(c)) },
];

/** A rate of a player's set apart from the rest of their team's: `n` of their `of` attempts against
 * `restN` of the rest's `restOf`, the player's touches it counts in `picked`. */
export interface Insight {
  key: string;
  n: number;
  of: number;
  restN: number;
  restOf: number;
  picked: Contact[];
  /** Told in words, without a comparison: `perMinute` its rate and the rest of the team's. */
  told?: boolean;
  perMinute?: [number, number];
  /** `n` of `of` counts what the player does little of. */
  lowerIsBetter?: boolean;
}

/** A player's strengths by their rates, largest gap first: each rate of theirs MIN_TRIES
 * attempts or more and GAP or more above the rest of their team's (`team`'s minus theirs). */
export function insights(player: Stats, team: Stats): Insight[] {
  const out: (Insight & { gap: number })[] = [];
  for (const { key, of, picked } of RATES) {
    const mine = picked(player);
    const tries = player[of].length;
    const restN = picked(team).length - mine.length;
    const restOf = team[of].length - tries;
    if (tries < MIN_TRIES || restOf < MIN_TRIES) {
      continue;
    }
    const gap = mine.length / tries - restN / restOf;
    if (gap >= GAP) {
      out.push({ key, n: mine.length, of: tries, restN, restOf, picked: mine, gap });
    }
  }
  return out.sort((a, b) => b.gap - a.gap).map(({ gap: _, ...insight }) => insight);
}

/** A strength's look. */
export const CHIP = 'rounded-full bg-success-fill/20 px-2.5 py-1 text-xs font-medium whitespace-nowrap';
