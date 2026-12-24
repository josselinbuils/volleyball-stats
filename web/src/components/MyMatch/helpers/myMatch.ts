import type { Contact, Person, Rally } from '@/lib/match';
import { isTouch } from '@/helpers/contacts';
import { median } from '@/helpers/median';
import { playerKey } from '@/helpers/players';
import { endsSet, LATE_BY, scoresBefore, scoringTouch, targets, teamFirst } from '@/helpers/plays';

// A point in a rally this long is a moment.
const LONG_RALLY = 7;
// A team's best count of a stat is told from this many.
const TOP_FROM = 3;
// A player's usual serve speed is told from this many serves, their attack speed, height and jump from this many attacks
// (an attack's speed swings more than a serve's: spikes and tips).
const USUAL_SPEED_FROM = 3;
const ATTACK_SPEED_FROM = 5;
const REACH_FROM = 5;
const JUMP_FROM = 5;

/** What a player's serves and attacks measure: their fastest serve and attack, their usual speeds, their usual attack
 * height to the decimetre, their usual jump in centimetres, and the attacks each rests on. Each only from enough tries. */
export function measures(serves: Contact[], attacks: Contact[]) {
  const timed = serves.filter((c) => c.speed !== undefined);
  const hit = attacks.filter((c) => c.attackSpeed !== undefined);
  const hits = hit.map((c) => c.attackSpeed as number);
  const reached = attacks.filter((c) => c.reach !== undefined);
  const jumped = attacks.filter((c) => c.jump !== undefined);
  const speeds = timed.map((c) => c.speed as number);
  return {
    fastest: timed.length ? timed[speeds.indexOf(Math.max(...speeds))] : null,
    timed: timed.length,
    speed: timed.length >= USUAL_SPEED_FROM ? Math.round(median(speeds)) : null,
    fastestAttack: hit.length ? hit[hits.indexOf(Math.max(...hits))] : null,
    hit: hit.length,
    attackSpeed: hit.length >= ATTACK_SPEED_FROM ? Math.round(median(hits)) : null,
    reach: reached.length >= REACH_FROM ? Math.round(median(reached.map((c) => c.reach as number)) * 10) / 10 : null,
    reached,
    jump: jumped.length >= JUMP_FROM ? Math.round(median(jumped.map((c) => c.jump as number)) * 100) : null,
    jumped,
  };
}

/** A point of `key`'s worth retelling, `score` after it theirs first. */
export interface Highlight {
  kind: 'setWon' | 'longRally' | 'lateTie' | 'ace' | 'block';
  contact: Contact;
  score: [number, number];
  touches: number;
}

const KINDS: Highlight['kind'][] = ['setWon', 'longRally', 'lateTie', 'ace', 'block'];

/** `key`'s best points in `rallies`, the whole match's, or in its set `set` alone, at most `most`: winning a set, ending a
 * long rally, breaking or making a late tie, then aces and blocks, in that order, each of the same kind by time; `given`
 * the final scores by set. */
export function highlights(rallies: Rally[], key: string, people: Record<string, Person>, most = 4, given: (string | null)[] = [], set: number | null = null): Highlight[] {
  const target = targets(given);
  const before = scoresBefore(rallies);
  const out: Highlight[] = [];
  for (const [k, r] of rallies.entries()) {
    const c = scoringTouch(r);
    if (!c || (set !== null && r.set !== set) || r.winner !== c.g || !r.score || playerKey(c.person, people) !== key) {
      continue;
    }
    const was = before.get(r.i) as [number, number];
    const touches = r.contacts.filter(isTouch).length;
    const score = teamFirst(r.score, c.g);
    const late = Math.max(...r.score) >= target(r.set) - LATE_BY && Math.abs(r.score[0] - r.score[1]) <= 1 && Math.abs(was[0] - was[1]) <= 1;
    const kind: Highlight['kind'] | null =
      endsSet(rallies, k, given) && score[0] > score[1] ? 'setWon' : touches >= LONG_RALLY ? 'longRally' : late ? 'lateTie' : c.type === 'serve' ? 'ace' : c.type === 'block' ? 'block' : null;
    if (kind) {
      out.push({ kind, contact: c, score, touches });
    }
  }
  return out.sort((a, b) => KINDS.indexOf(a.kind) - KINDS.indexOf(b.kind) || a.contact.t - b.contact.t).slice(0, most);
}

/** The stats where `mine` holds the team's most, from TOP_FROM, largest first, `others` the counts
 * of the rest of the team by stat. */
export function tops<S extends string>(mine: Record<S, Contact[]>, others: Record<S, Contact[]>[], names: readonly S[]): S[] {
  return names.filter((stat) => mine[stat].length >= TOP_FROM && others.every((o) => o[stat].length <= mine[stat].length)).sort((a, b) => mine[b].length - mine[a].length);
}
