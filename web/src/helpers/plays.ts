import type { Contact, Group, Person, Rally } from '@/lib/match';
import { isTouch, played } from '@/helpers/contacts';
import { playerKey } from '@/helpers/players';
import { lasted } from '@/helpers/lasted';

/** Each attack right after a set of its team in the rally, with that set. */
export function setAttacks(contacts: Contact[]): { set: Contact; attack: Contact }[] {
  return contacts.flatMap((attack, k) => {
    const set = attack.type === 'attack' ? contacts[played(contacts, k, -1)] : undefined;
    return attack.type === 'attack' && set?.type === 'set' && set.g === attack.g && attack.person !== null && set.person !== null ? [{ set, attack }] : [];
  });
}

/** A partner of a player: the player's attacks on their sets, their attacks on the player's. */
export interface Duo {
  person: number;
  fromThem: Contact[];
  fromMe: Contact[];
}

/** The players `key` attacked after or set for, most attacks first. */
export function duos(contacts: Contact[], key: string, people: Record<string, Person>): Duo[] {
  const found = new Map<string, Duo>();
  for (const { set, attack } of setAttacks(contacts)) {
    const [attacker, setter] = [playerKey(attack.person, people), playerKey(set.person, people)];
    if (attacker === setter || (attacker !== key && setter !== key)) {
      continue;
    }
    const partner = (attacker === key ? set.person : attack.person) as number;
    const name = playerKey(partner, people);
    if (name !== null) {
      const duo = found.get(name) ?? { person: partner, fromThem: [], fromMe: [] };
      (attacker === key ? duo.fromThem : duo.fromMe).push(attack);
      found.set(name, duo);
    }
  }
  return [...found.values()].sort((a, b) => b.fromThem.length + b.fromMe.length - (a.fromThem.length + a.fromMe.length));
}

/** Points in a row at `key`'s serve: `rallies` their indexes, the scores theirs first. */
export interface ServeRun {
  rallies: number[];
  from: [number, number];
  to: [number, number];
}

export const teamFirst = (score: [number, number], team: Group): [number, number] => (team === 1 ? score : [score[1], score[0]]);

// A set is played to 25, the fifth to 15, as one the given score ends at 15.
const SET_POINTS = 25;
const SHORT_SET = 15;
const TIE_BREAK_SET = 5;
// A score is late from this many points short of its set's target: 20 in a set to 25.
export const LATE_BY = 5;

/** The points `set` was played to: 15 in the fifth, or when its `given` final score ("15-9", the user's) ends at 15 two up or
 * past it two apart; else 25, a recording cut short of the set's end included. */
export function targetOf(set: number, given?: string | null): number {
  const final = given?.match(/^(\d+)-(\d+)$/);
  if (set === TIE_BREAK_SET || !final) {
    return set === TIE_BREAK_SET ? SHORT_SET : SET_POINTS;
  }
  const [won, lost] = [Math.max(Number(final[1]), Number(final[2])), Math.min(Number(final[1]), Number(final[2]))];
  const to15 = won === SHORT_SET ? won - lost >= 2 : won > SHORT_SET && won < SET_POINTS && won - lost === 2;
  return to15 ? SHORT_SET : SET_POINTS;
}

/** Whether rally `k` of `rallies` ended its set: the next one is of another set or, the recording's last, its score is the set's
 * `given` final one or a won set's; not a recording cut short (`points.ends_set`). */
export function endsSet(rallies: Pick<Rally, 'set' | 'score'>[], k: number, given: (string | null)[] = []): boolean {
  const { set, score } = rallies[k];
  if (rallies[k + 1]) {
    return rallies[k + 1].set !== set;
  }
  return score !== null && (score.join('-') === given[set - 1] || (Math.max(...score) >= targetOf(set, given[set - 1]) && Math.abs(score[0] - score[1]) >= 2));
}

/** Who won the set rally `k` of `rallies` ended, and its final score: the `given` one, else the rally's when it puts the
 * rally's winner ahead (counted from winners not all checked, it may not: nobody is told to win then; `points.set_won`). */
export function setWon(rallies: Pick<Rally, 'set' | 'score' | 'winner'>[], k: number, given: (string | null)[] = []): { winner: Group; score: [number, number] } | null {
  const { set, winner, score: counted } = rallies[k];
  const final = given[set - 1]?.split('-').map(Number) as [number, number] | undefined;
  const score = final ?? counted;
  if (!endsSet(rallies, k, given) || !score || score[0] === score[1]) {
    return null;
  }
  const won: Group = score[0] > score[1] ? 1 : 2;
  return final || won === winner ? { winner: won, score } : null;
}

/** The points each set was played to, from the match's `given` final scores by set. */
export const targets =
  (given: (string | null)[] = []) =>
  (set: number): number =>
    targetOf(set, given[set - 1]);

/** The score before each rally of `rallies`, set by set. */
export function scoresBefore(rallies: Pick<Rally, 'i' | 'set' | 'score'>[]): Map<number, [number, number]> {
  const out = new Map<number, [number, number]>();
  let set: number | null = null;
  let before: [number, number] = [0, 0];
  for (const r of rallies) {
    if (r.set !== set) {
      set = r.set;
      before = [0, 0];
    }
    out.set(r.i, before);
    before = r.score ?? before;
  }
  return out;
}

/** `key`'s longest run of points on their serve within a set, 2 or more, null without one. A rally to replay
 * neither counts nor ends it. */
export function serveRun(rallies: Rally[], key: string, people: Record<string, Person>): ServeRun | null {
  const before = scoresBefore(rallies);
  let best: ServeRun | null = null;
  let going: number[] = [];
  let from: [number, number] = [0, 0];
  let set: number | null = null;
  for (const r of rallies) {
    if (r.redo) {
      continue;
    }
    // A run ends with its set.
    if (r.set !== set) {
      set = r.set;
      going = [];
    }
    const serve = r.contacts.find((c) => c.type === 'serve');
    if (!serve || playerKey(serve.person, people) !== key || r.winner !== serve.g || !r.score) {
      going = [];
      continue;
    }
    if (!going.length) {
      from = teamFirst(before.get(r.i) as [number, number], serve.g);
    }
    going = [...going, r.i];
    if (going.length >= 2 && going.length > (best?.rallies.length ?? 0)) {
      best = { rallies: going, from, to: teamFirst(r.score, serve.g) };
    }
  }
  return best;
}

/** The longest of `rallies` in touches, then seconds, with a score; undefined without one. */
export function longestRally(rallies: Rally[]): Rally | undefined {
  const touches = (r: Rally) => r.contacts.filter(isTouch).length;
  return rallies.filter((r) => r.score && touches(r) > 0).sort((a, b) => touches(b) - touches(a) || lasted(b) - lasted(a))[0];
}

/** The touch that scored a rally: its last, or the serve, attack or block before a last touch the other team lost. */
export function scoringTouch(rally: Rally): Contact | undefined {
  const touches = rally.contacts.filter(isTouch);
  const [before, last] = [touches.at(-2), touches.at(-1)];
  return last?.result === 'point' ? last : last?.result === 'error' && before?.result === 'point' && before.g !== last.g ? before : undefined;
}
