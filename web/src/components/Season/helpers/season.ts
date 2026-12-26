import type { ListedMatch } from '@/components/Matches';
import { measures } from '@/components/Stats/helpers/measures';
import { lines, type Stats } from '@/components/Stats/helpers/stats';
import { strengths } from '@/components/Stats/helpers/strengths';
import { timeOnCourt } from '@/helpers/players';
import type { Contact, Data, Group } from '@/lib/match';
import { setScores, setsWon } from '@/components/Header/helpers/score';
import { targets } from '@/helpers/plays';
import type { Cause } from '@/components/Coach/helpers/coach';

/** What a season follows, in its order: points per set, then what the matches measure (`measures`). */
export const MEASURES = ['points', 'winRate', 'serveSpeed', 'attackSpeed', 'reach', 'jump', 'timing'] as const;
export type Measure = (typeof MEASURES)[number];
export type Values = Record<Measure, (number | null)[]>;
/** A season's best single reading and the match it came in (an index of `played`). */
export type Best = { value: number; match: number } | null;

export interface Played {
  path: string;
  date: string | null;
  opponent: string | null;
  /** The team's colour and the opponent's. */
  colours: [string | null, string | null];
  /** Each set's points, the team's first. */
  scores: [number, number][];
  /** Sets won and lost. */
  won: number;
  lost: number;
}

/** A strength of the match pages over the season: its counts summed over the `matches` it showed in. */
export interface SeasonStrength {
  key: string;
  n: number;
  of: number;
  matches: number;
}

export interface SeasonPlayer {
  key: string;
  name: string | null;
  jersey: number | null;
  values: Values;
  /** The matches they played. */
  matches: number;
  /** Those shown most often first, SHOWN at most. */
  strengths: SeasonStrength[];
  /** Their best single readings, of the speeds and the jump: a single hitting height or timing is too rough. */
  records: Partial<Record<Measure, Best>>;
}

export interface SeasonData {
  team: string;
  colour: string | null;
  /** Oldest first: `values` hold one entry per match, in this order. */
  played: Played[];
  /** Most touches first. */
  players: SeasonPlayer[];
}

// Fewer touches in a match say too little of a player's points.
const MIN_SAMPLE = 5;

/** A season follows a team over at least this many matches. */
const MIN_MATCHES = 2;

// At most this many strengths a player shows.
const SHOWN = 2;

/** The named teams with a season among the listed matches, most matches first: the `club`'s only, when it has picked them. */
export function seasonTeams(matches: ListedMatch[], club?: string[] | null): string[] {
  const counts = new Map<string, number>();
  for (const m of matches) {
    if (m.rallies > 0) {
      for (const name of new Set(m.teams?.map((team) => team.name))) {
        if (name) {
          counts.set(name, (counts.get(name) ?? 0) + 1);
        }
      }
    }
  }
  return [...counts]
    .filter(([name, count]) => count >= MIN_MATCHES && (!club?.length || club.includes(name)))
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([name]) => name);
}

/** The matches of `team`, oldest first. */
export function matchesOf(matches: ListedMatch[], team: string): ListedMatch[] {
  return matches.filter((m) => m.rallies > 0 && m.teams?.some((t) => t.name === team)).sort((a, b) => (a.date ?? '').localeCompare(b.date ?? ''));
}

const pointsPerSet = ({ touches, points }: Stats) => (touches.length >= MIN_SAMPLE ? points.length / new Set(touches.map((c) => c.set)).size : null);

const emptyValues = (n: number) => Object.fromEntries(MEASURES.map((m) => [m, Array<number | null>(n).fill(null)])) as Values;

/** What `team` did over its `played` matches, oldest first, with the stats and the strengths of the match pages. */
export function buildSeason(team: string, played: { match: ListedMatch; data: Data }[]): SeasonData {
  type Tracked = SeasonPlayer & { touches: number; found: Map<string, SeasonStrength> };
  const players = new Map<string, Tracked>();
  let colour: string | null = null;
  const results = played.map(({ match, data }, k): Played => {
    const at = data.teams?.findIndex((t) => t.name === team) ?? -1;
    const g = (at + 1) as Group;
    colour = data.teams?.[at]?.colour ?? colour;
    const contacts: Contact[] = data.contacts.map((c, i) => ({ ...c, i, g: c.team ?? (c.side === 'left' ? 1 : 2), player: null, name: null }));
    const found = lines(contacts, data.people, g);
    const earned = strengths(
      found,
      (p) => timeOnCourt(p, null, data.people),
      data.rallies.map((r, i) => ({ i, set: r.set, score: r.score ?? null })),
      targets(data.scores ?? []),
    );
    for (const line of found) {
      if (typeof line.id !== 'number') {
        continue;
      }
      const person = data.people[line.id];
      // A match's own number for an unnamed player says nothing of the next match.
      const key = person.name ? `name ${person.name}` : person.jersey != null ? `jersey ${person.jersey}` : null;
      if (key) {
        const player: Tracked = players.get(key) ?? {
          key,
          name: person.name ?? null,
          jersey: person.jersey,
          values: emptyValues(played.length),
          matches: 0,
          strengths: [],
          records: { serveSpeed: null, attackSpeed: null, jump: null },
          touches: 0,
          found: new Map(),
        };
        player.touches += line.stats.touches.length;
        player.matches += 1;
        for (const i of earned.get(line.id) ?? []) {
          const had = player.found.get(i.key) ?? { key: i.key, n: 0, of: 0, matches: 0 };
          // Kinds of touch are not added up from one match to the next.
          player.found.set(i.key, { key: i.key, n: i.key === 'versatile' ? Math.max(had.n, i.n) : had.n + i.n, of: had.of + i.of, matches: had.matches + 1 });
        }
        const measured = measures(line.stats);
        for (const measure of MEASURES) {
          player.values[measure][k] = measure === 'points' ? pointsPerSet(line.stats) : measured[measure].value;
        }
        const jumps = measured.jump.on.map((c) => c.jump as number);
        const best: Partial<Record<Measure, number | null>> = {
          serveSpeed: measured.fastest?.speed,
          attackSpeed: measured.fastestAttack?.attackSpeed,
          jump: jumps.length ? Math.round(Math.max(...jumps) * 100) : null,
        };
        for (const [measure, value] of Object.entries(best) as [Measure, number | null | undefined][]) {
          if (value != null && value > (player.records[measure]?.value ?? -Infinity)) {
            player.records[measure] = { value, match: k };
          }
        }
        players.set(key, player);
      }
    }
    const ours = ([one, two]: [number, number]): [number, number] => (g === 1 ? [one, two] : [two, one]);
    const sets = setScores(
      data.rallies.map((r) => ({ set: r.set, score: r.score ?? null })),
      data.scores ?? [],
    );
    const [won, lost] = ours(setsWon(sets));
    return {
      path: match.path,
      date: match.date,
      opponent: data.teams?.[2 - g]?.name ?? null,
      colours: [data.teams?.[at]?.colour ?? null, data.teams?.[2 - g]?.colour ?? null],
      scores: sets.map((s) => ours(s.score)),
      won,
      lost,
    };
  });
  return {
    team,
    colour,
    played: results,
    players: [...players.values()]
      .sort((a, b) => b.touches - a.touches)
      .map(({ touches: _, found, ...player }) => ({
        ...player,
        strengths: [...found.values()].sort((a, b) => b.matches - a.matches || b.n - a.n).slice(0, SHOWN),
      })),
  };
}

// What a goal is set on, the likeliest first: the skill training it, a goal's round steps, and how far under the season's best
// is a fall, more than usual from a match to the next.
const GOALS: { measure: Measure; skill: Cause; step: number; fell: number; most?: number }[] = [
  { measure: 'winRate', skill: 'attack', step: 5, fell: 10, most: 100 },
  { measure: 'serveSpeed', skill: 'serve', step: 5, fell: 5 },
  { measure: 'jump', skill: 'attack', step: 5, fell: 5 },
];
// At most this many goals.
const GOALS_SHOWN = 2;

/** A goal for a player's next match: the value to reach (`target`) from `last` (their last match's), `back` when it is
 * their season's best, and the skill training it. */
export interface Goal {
  measure: Measure;
  skill: Cause;
  target: number;
  last: number;
  back: boolean;
}

/** Goals for `player`'s next match: what fell under their season's best, back to it, the largest fall first, GOALS_SHOWN at
 * most; without any, the next step, half a one above at least, of the first measure of GOALS they have. */
export function goals(player: Pick<SeasonPlayer, 'values'>): Goal[] {
  const known = GOALS.flatMap(({ measure, skill, step, fell, most = Infinity }) => {
    const values = player.values[measure].filter((v): v is number => v !== null);
    const last = values[values.length - 1];
    return values.length ? [{ measure, skill, step, most, last, best: Math.max(...values), fall: (Math.max(...values) - last) / fell }] : [];
  });
  const fallen = known.filter((m) => m.fall >= 1).sort((a, b) => b.fall - a.fall);
  if (fallen.length) {
    return fallen.slice(0, GOALS_SHOWN).map(({ measure, skill, last, best }) => ({ measure, skill, target: best, last, back: true }));
  }
  return known
    .filter((m) => m.last < m.most)
    .slice(0, 1)
    .map(({ measure, skill, step, most, last }) => ({ measure, skill, target: Math.min(most, Math.ceil((last + step / 2) / step) * step), last, back: false }));
}
