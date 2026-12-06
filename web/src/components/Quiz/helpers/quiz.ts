import type { Contact, Group, Person, Rally } from '@/lib/match';
import { sideOf, type Side, type Spot } from '@/components/Coach/helpers/defense';

/** The back row's positions, the ones a question asks: the front row blocks. */
export const BACK = [5, 6, 1] as const;
/** Questions in a round. */
export const ROUND = 10;
/** Seconds of play shown before the set, then after it before the question (the set's way read), and after the attack. */
export const LEAD_S = 2.5;
export const READ_S = 0.35;
export const AFTER_S = 1.2;
// A set this long before its attack, in seconds, is the attack's.
const SET_MIN_S = 0.4;
const SET_MAX_S = 3;

export interface Point {
  x: number;
  y: number;
}

/** A back-row defender at an attack: their position, key and place then, in court metres. */
export interface Choice {
  position: number;
  person: number;
  played: Point;
}

/** An attack after a set, as a question: the defending team `g`, defending the right half (`s` 1) or the left, and those
 * of its back row the question can put the viewer in. */
export interface Attack {
  rally: Rally;
  set: Contact;
  attack: Contact;
  g: Group;
  s: 1 | -1;
  side: Side;
  block: number;
  choices: Choice[];
}

/** A question: an attack and the defender the viewer plays, with where the system puts them. */
export interface Question extends Attack, Choice {
  advised: Point;
}

/** A place of the defenders' frame, [metres from the net, metres to their right], on the court, they defending half `s`. */
export const onCourt = ([depth, across]: Spot | number[], s: 1 | -1): Point => ({ x: s * depth, y: -s * across });

/** The attacks of `rallies` that follow their team's set, with their defenders' back row. */
export function attacksOf(rallies: Rally[], people: Record<string, Person>): Attack[] {
  return rallies.flatMap((rally) =>
    rally.contacts.flatMap((attack, k): Attack[] => {
      const set = rally.contacts[k - 1];
      if (attack.type !== 'attack' || !attack.hit || !attack.defense || set?.type !== 'set' || set.g !== attack.g) {
        return [];
      }
      if (attack.t - set.t < SET_MIN_S || attack.t - set.t > SET_MAX_S) {
        return [];
      }
      const g = (3 - attack.g) as Group;
      const s = attack.side === 'left' ? 1 : -1;
      const choices: Choice[] = [];
      for (let i = 0; i < attack.defense.length; i += 4) {
        const [person, depth, across, position] = attack.defense.slice(i, i + 4);
        if ((BACK as readonly number[]).includes(position) && people[person]?.team === g) {
          choices.push({ position, person, played: onCourt([depth, across], s) });
        }
      }
      return choices.length ? [{ rally, set, attack, g, s, side: sideOf(attack), block: attack.block === 2 ? 2 : 1, choices }] : [];
    }),
  );
}

/** A round of `count` questions at most, from different rallies, in match order: each puts the viewer in one of its back row
 * at random, where `spotOf` gives the system's spot. */
export function roundOf(attacks: Attack[], count: number, spotOf: (side: Side, block: number, position: number) => Spot | null, random = Math.random): Question[] {
  const shuffled = [...attacks];
  for (let k = shuffled.length - 1; k > 0; k--) {
    const j = Math.floor(random() * (k + 1));
    [shuffled[k], shuffled[j]] = [shuffled[j], shuffled[k]];
  }
  const rallies = new Set<number>();
  const picked: Question[] = [];
  for (const a of shuffled) {
    if (picked.length >= count || rallies.has(a.rally.i)) {
      continue;
    }
    const choice = a.choices[Math.floor(random() * a.choices.length)];
    const spot = spotOf(a.side, a.block, choice.position);
    if (spot) {
      rallies.add(a.rally.i);
      picked.push({ ...a, ...choice, advised: onCourt(spot, a.s) });
    }
  }
  return picked.sort((a, b) => a.attack.t - b.attack.t);
}

/** Points for a spot `metres` from the system's. */
export function points(metres: number): number {
  return metres <= 1 ? 100 : metres <= 2 ? 60 : metres <= 3 ? 30 : 0;
}

export const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);
