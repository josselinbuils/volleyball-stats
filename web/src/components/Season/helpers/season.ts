import type { ListedMatch } from '@/components/Matches';
import type { Insight } from '@/components/Stats/helpers/insights';
import { lines, meanAttackRating, meanDigRating, meanRating, meanServeRating, type Stats } from '@/components/Stats/helpers/stats';
import { strengths, toWorkOn } from '@/components/Stats/helpers/strengths';
import { timeOnCourt } from '@/helpers/players';
import type { Contact, Data, Group } from '@/lib/match';
import { targets } from '@/helpers/plays';
import { measures } from '@/components/MyMatch/helpers/myMatch';
import { skillOf } from '@/components/Drills/helpers/drills';
import type { Cause } from '@/components/Coach/helpers/coach';

export const MEASURES = ['points', 'serve', 'reception', 'attack', 'dig'] as const;
export type Measure = (typeof MEASURES)[number];
export type Values = Record<Measure, (number | null)[]>;
/** What the video measures: the usual serve and attack speeds in km/h, the usual jump in cm (`measures`). */
export const SPEEDS = ['serveSpeed', 'attackSpeed', 'jump'] as const;
export type Speed = (typeof SPEEDS)[number];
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

/** A measure that went up from a player's first match measured to their last. */
export interface Rise {
  measure: Measure;
  from: number;
  to: number;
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
  /** Largest first, SHOWN at most: never a fall. */
  rising: Rise[];
  /** What their last match's page gave them to work on. */
  work: Insight | null;
  /** Their usual speeds and jump, one entry per match as `values`, and their best single ones. */
  speeds: Record<Speed, (number | null)[]>;
  records: Record<Speed, Best>;
}

export interface SeasonData {
  team: string;
  colour: string | null;
  /** Oldest first: `values` hold one entry per match, in this order. */
  played: Played[];
  /** Most touches first. */
  players: SeasonPlayer[];
}

// Fewer in a match say too little of a player.
const MIN_SAMPLE = 5;

/** A season follows a team over at least this many matches. */
const MIN_MATCHES = 2;

// At most this many strengths and rises a player shows.
const SHOWN = 2;
// A rise counts from this much: half a grade out of 5, a point per set.
const RISE: Record<Measure, number> = { points: 1, serve: 0.5, reception: 0.5, attack: 0.5, dig: 0.5 };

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

function values(s: Stats): Record<Measure, number | null> {
  const enough = (rated: Contact[], value: number | null) => (rated.length >= MIN_SAMPLE ? value : null);
  const sets = new Set(s.touches.map((c) => c.set)).size;
  return {
    points: enough(s.touches, s.points.length / sets),
    serve: enough(s.serveRated, meanServeRating(s)),
    reception: enough(s.rated, meanRating(s)),
    attack: enough(s.attackRated, meanAttackRating(s)),
    dig: enough(s.digRated, meanDigRating(s)),
  };
}

/** Each set's final points, team 1's first, in set order: as given (by set number, as the header), else from its last rally. */
function setScores(data: Data): [number, number][] {
  const given = data.scores ?? [];
  const last = new Map(data.rallies.flatMap((r) => (r.score ? [[r.set, r.score] as const] : [])));
  const numbers = [...new Set([...data.rallies.map((r) => r.set), ...given.flatMap((s, k) => (s ? [k + 1] : []))])].sort((a, b) => a - b);
  return numbers.flatMap((n) => {
    const final = given[n - 1]?.match(/^(\d+)-(\d+)$/);
    const score = final ? ([Number(final[1]), Number(final[2])] as [number, number]) : last.get(n);
    return score ? [score] : [];
  });
}

const emptyValues = (n: number) => Object.fromEntries(MEASURES.map((m) => [m, Array<number | null>(n).fill(null)])) as Values;

function risesOf(values: Values): Rise[] {
  return MEASURES.flatMap((measure) => {
    const known = values[measure].filter((v) => v !== null);
    const [from, to] = [known[0], known[known.length - 1]];
    return known.length >= 2 && to - from >= RISE[measure] ? [{ measure, from, to }] : [];
  })
    .sort((a, b) => (b.to - b.from) / RISE[b.measure] - (a.to - a.from) / RISE[a.measure])
    .slice(0, SHOWN);
}

/** What `team` did over its `played` matches, oldest first, with the stats and the strengths of the match pages. */
export function buildSeason(team: string, played: { match: ListedMatch; data: Data }[]): SeasonData {
  const players = new Map<string, SeasonPlayer & { touches: number; found: Map<string, SeasonStrength> }>();
  let colour: string | null = null;
  const results = played.map(({ match, data }, k): Played => {
    const at = data.teams?.findIndex((t) => t.name === team) ?? -1;
    const g = (at + 1) as Group;
    colour = data.teams?.[at]?.colour ?? colour;
    const contacts: Contact[] = data.contacts.map((c, i) => ({ ...c, i, g: c.team ?? (c.side === 'left' ? 1 : 2), player: null, name: null }));
    const found = lines(contacts, data.people, g);
    const teamStats = found[found.length - 1].stats;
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
        const player = players.get(key) ?? {
          key,
          name: person.name ?? null,
          jersey: person.jersey,
          values: emptyValues(played.length),
          matches: 0,
          strengths: [],
          rising: [],
          work: null,
          speeds: Object.fromEntries(SPEEDS.map((m) => [m, Array<number | null>(played.length).fill(null)])) as Record<Speed, (number | null)[]>,
          records: { serveSpeed: null, attackSpeed: null, jump: null },
          touches: 0,
          found: new Map(),
        };
        player.touches += line.stats.touches.length;
        player.matches += 1;
        for (const [measure, value] of Object.entries(values(line.stats))) {
          player.values[measure as Measure][k] = value;
        }
        for (const i of earned.get(line.id) ?? []) {
          const had = player.found.get(i.key) ?? { key: i.key, n: 0, of: 0, matches: 0 };
          // Kinds of touch are not added up from one match to the next.
          player.found.set(i.key, { key: i.key, n: i.key === 'versatile' ? Math.max(had.n, i.n) : had.n + i.n, of: had.of + i.of, matches: had.matches + 1 });
        }
        player.work = toWorkOn(line.stats, teamStats)[0] ?? null;
        const measured = measures(line.stats.serves, line.stats.attacks);
        player.speeds.serveSpeed[k] = measured.speed;
        player.speeds.attackSpeed[k] = measured.attackSpeed;
        player.speeds.jump[k] = measured.jump;
        const best: Record<Speed, number | null> = {
          serveSpeed: measured.fastest?.speed ?? null,
          attackSpeed: measured.fastestAttack?.attackSpeed ?? null,
          jump: measured.jumped.length ? Math.round(Math.max(...measured.jumped.map((c) => c.jump as number)) * 100) : null,
        };
        for (const m of SPEEDS) {
          const value = best[m];
          if (value !== null && value > (player.records[m]?.value ?? -Infinity)) {
            player.records[m] = { value, match: k };
          }
        }
        players.set(key, player);
      }
    }
    const scores = setScores(data).map(([one, two]): [number, number] => (g === 1 ? [one, two] : [two, one]));
    return {
      path: match.path,
      date: match.date,
      opponent: data.teams?.[2 - g]?.name ?? null,
      colours: [data.teams?.[at]?.colour ?? null, data.teams?.[2 - g]?.colour ?? null],
      scores,
      won: scores.filter(([us, them]) => us > them).length,
      lost: scores.filter(([us, them]) => us < them).length,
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
        rising: risesOf(player.values),
      })),
  };
}

/** The rated measures a goal is set on, and the skill training each. */
const GOALS: Partial<Record<Measure, Cause>> = { serve: 'serve', reception: 'reception', attack: 'attack', dig: 'defense' };
// At most this many goals, and a rating this far under its season's best is one to get back.
const GOALS_SHOWN = 2;
const FELL = 0.5;

/** A goal for a player's next match: a rating out of 5 to reach, from `last` (their last match's), why (their last
 * page's thing to work on, a rating back to its `best`, or their lowest) and the skill training it. */
export interface Goal {
  measure: Measure;
  skill: Cause;
  target: number;
  last: number;
  best: number;
  why: 'work' | 'back' | 'lowest';
}

/** The next half point above `last`, at least a quarter above it; null past what a rating gives. */
const nextStep = (last: number): number | null => {
  const step = Math.ceil((last + 0.25) * 2) / 2;
  return step <= 5 ? step : null;
};

/** Goals for `player`'s next match, GOALS_SHOWN at most: first the rating of what their last match gave them to work on,
 * then one fallen FELL or more under their season's best, back to it; without either their lowest; each from their last value. */
export function goals(player: Pick<SeasonPlayer, 'values' | 'work'>): Goal[] {
  const found: Goal[] = [];
  const known = (Object.keys(GOALS) as Measure[]).flatMap((measure) => {
    const values = player.values[measure].filter((v): v is number => v !== null);
    return values.length ? [{ measure, skill: GOALS[measure] as Cause, last: values[values.length - 1], best: Math.max(...values) }] : [];
  });
  const add = (m: (typeof known)[number], why: Goal['why'], target: number | null) => {
    if (target !== null && found.length < GOALS_SHOWN && !found.some((g) => g.measure === m.measure)) {
      found.push({ ...m, target, why });
    }
  };
  const worked = player.work && skillOf(player.work);
  for (const m of known.filter((m) => m.skill === worked)) {
    add(m, 'work', nextStep(m.last));
  }
  for (const m of known.filter((m) => m.best - m.last >= FELL).sort((a, b) => b.best - b.last - (a.best - a.last))) {
    add(m, 'back', Math.round(m.best * 10) / 10);
  }
  const lowest = [...known].sort((a, b) => a.last - b.last).find((m) => nextStep(m.last) !== null);
  if (!found.length && lowest) {
    add(lowest, 'lowest', nextStep(lowest.last));
  }
  return found;
}
