import type { Point3 } from '@/components/Watch/helpers/flight';
import { HUDDLE, placeAt, touches, type Clip, type Mover } from '@/components/Game/helpers/play';
import type { Call } from '@/components/Game/helpers/referee';
import { blocking, closeCover, cover, distance, overlap, ours as F, perimeter, RECEIVERS, RECEPTION, theirs as O, type Point, type Spot } from '@/components/Game/helpers/spots';

/** The game's themes: three where to stand, one of the rules. */
export const LEVELS = ['defence', 'reception', 'cover', 'rules'] as const;
export type Level = (typeof LEVELS)[number];

/** A text of the locales' `game` and its values. */
export type Text = [string, Record<string, string | number>?];
export type Camera = { eye: Point3; target: Point3; fov: number };

/** Where the player gets, where they stood when the ball was hit, whether they end near enough the textbook's spot. */
export interface Answer {
  pick: Point;
  from: Point;
  good: boolean;
}

interface Base {
  level: Level;
  /** When the question comes: the play slows down (a spot) or stops (a choice). */
  ask: number;
  /** The cameras, each from its time on. */
  cameras: [number, Camera][];
  question: Text;
  why: Text;
  /** The shirts' numbers over the figures. */
  badges?: boolean;
  /** The play's speed, slower to see a touch. */
  speed?: number;
}

/** Where to stand: the player `me` runs where they tap, `spot` being the textbook's; the ball is hit at `hit`, the last moment
 * to choose, and reaches the spot at `land`. */
export interface SpotRound extends Base {
  kind: 'spot';
  me: number;
  spot: Point;
  hit: number;
  land: number;
  clip: (answer: Answer | null) => Clip;
}

/** A moment shown again, from `from` to `to` at `speed`; `marks` the feet it is about, `counted` our touches numbered. */
export interface Replay {
  from: number;
  to: number;
  speed: number;
  marks?: Point[];
  counted?: boolean;
}

/** A question of the rules: `choices`, `right` the answer, then the referee's `call` and the play's `replay`. */
export interface ChoiceRound extends Base {
  kind: 'choice';
  choices: Text[];
  right: number;
  clip: Clip;
  call: Call;
  replay: Replay;
}

export type Round = SpotRound | ChoiceRound;

/** A tap this near the textbook's spot is right. */
export const GOOD_M = 1.5;
/** A match's points; at a tie, one more decides. */
export const QUESTIONS = 8;
/** A player's sprint, in metres a second. */
export const SPRINT = 6;

type Random = () => number;
const pick = <T>(random: Random, items: readonly T[]): T => items[Math.floor(random() * items.length) % items.length];
const shuffled = <T>(random: Random, items: readonly T[]): T[] =>
  items
    .map((item) => [random(), item] as const)
    .sort((a, b) => a[0] - b[0])
    .map(([, item]) => item);

const up = (p: Point, h: number): Point3 => ({ ...p, h });
const ours = (position: number, ...path: [number, Spot][]): Mover => ({ key: position, team: 1, label: String(position), path: path.map(([t, s]) => [t, F(s).x, F(s).y]) });
// The other team's keys, past ours.
const THEIRS = 10;
const theirs = (position: number, ...path: [number, Spot][]): Mover => ({ key: THEIRS + position, team: 2, label: '', path: path.map(([t, s]) => [t, O(s).x, O(s).y]) });
/** Adds to `mover`'s path a move to `to` from `from` to `until` seconds. */
const go = (mover: Mover, from: number, until: number, to: Point) => {
  const at = placeAt(mover, from);
  mover.path.push([from, at.x, at.y], [until, to.x, to.y]);
};

/** The team whose point it is, running together from `from` seconds. */
function huddle(movers: Mover[], team: 1 | 2, from: number) {
  const centre = HUDDLE[team];
  const around = movers
    .filter((m) => m.team === team)
    .map((m) => {
      const at = placeAt(m, from);
      return { m, angle: Math.atan2(at.y - centre.y, at.x - centre.x) };
    })
    // In their order around the centre: nobody crosses.
    .sort((a, b) => a.angle - b.angle);
  around.forEach(({ m }, k) => {
    const angle = around[0].angle + (k * 2 * Math.PI) / around.length;
    go(m, from, from + HUDDLE_S, { x: centre.x + HUDDLE_M * Math.cos(angle), y: centre.y + HUDDLE_M * Math.sin(angle) });
  });
  return from + HUDDLE_S + 0.4;
}
const HUDDLE_S = 1.2;
const HUDDLE_M = 1.1;

// From behind the team's end line, the whole court before them; the rules' closer views.
const BEHIND: Camera = { eye: { x: 14.5, y: 0, h: 6.2 }, target: { x: -0.5, y: 0, h: 0 }, fov: 50 };
const SIDE: Camera = { eye: { x: 4.5, y: 13, h: 7 }, target: { x: 3, y: 0, h: 0.5 }, fov: 48 };
const ABOVE: Camera = { eye: { x: 12.5, y: 0, h: 10 }, target: { x: 3.5, y: 0, h: 0 }, fov: 48 };

// The other team's places before its attack, and ours facing it: each row in its zones.
const THEIR_BASE: Record<number, Spot> = { 4: [1.2, -3], 3: [1.2, 0], 2: [1, 3], 5: [6, -3], 6: [7, 0], 1: [6, 3] };
const OUR_BASE: Record<number, Spot> = { 4: [0.8, -3], 3: [0.8, 0], 2: [0.8, 3], 5: [5.5, -2.8], 6: [6.5, 0], 1: [5.5, 2.8] };

// How far from their spot the player starts: past GOOD_M, staying put never answers.
const AWAY_M = 2.5;

/** A start on our half AWAY_M to a metre more from `spot`. */
function away(random: Random, [depth, across]: Spot, from = 1): Spot {
  for (;;) {
    const angle = random() * 2 * Math.PI;
    const off = AWAY_M + random();
    const start: Spot = [Math.min(8.5, Math.max(from, depth + off * Math.cos(angle))), Math.min(4, Math.max(-4, across + off * Math.sin(angle)))];
    if (Math.hypot(start[0] - depth, start[1] - across) >= AWAY_M) {
      return start;
    }
  }
}

/** Our team's attack after a good dig or pass at `t` to `place` by `me`: a set, a hit, the ball down in the other court. */
function counter(add: ReturnType<typeof touches>['add'], movers: Mover[], me: number, t: number, random: Random, setBy?: Mover, hitBy?: Mover): number {
  const hitter = hitBy ?? (movers.find((m) => m.team === 1 && m.key === (me === 4 ? 2 : 4)) as Mover);
  const setSpot = F([1.3, 1]);
  const setter = setBy ?? movers.filter((m) => m.team === 1 && m.key !== me && m.key !== hitter.key).sort((a, b) => distance(placeAt(a, t), setSpot) - distance(placeAt(b, t), setSpot))[0];
  const across = hitter.key === 4 ? -3 : hitter.key === 3 ? 0 : 3;
  go(setter, t + 0.1, t + 0.85, F([1.5, 1]));
  go(hitter, t + 0.7, t + 1.95, F([0.7, across]));
  add(t + 1, 'set', setter, up(setSpot, 2.4));
  add(t + 2, 'attack', hitter, up(F([0.5, across]), 3));
  add(t + 2.45, 'floor', null, up(O([pick(random, [4, 5, 6]), pick(random, [-2.5, 0, 2.5])]), 0.11), 'point');
  return huddle(movers, 1, t + 2.6);
}

/** Where a player at `from` when the ball is hit stands `seconds` later, running to `to`. */
export function reached(from: Point, to: Point, seconds: number): Point {
  const far = distance(from, to);
  const share = far > 0 ? Math.min(1, (SPRINT * seconds) / far) : 0;
  return { x: from.x + (to.x - from.x) * share, y: from.y + (to.y - from.y) * share };
}

/** Where `me` goes from the hit on: from where they stood to where they get, as fast as a sprint lets them. */
function answered(mover: Mover, hit: number, answer: Answer) {
  const at = placeAt(mover, hit);
  const run = Math.max(0.3, distance(answer.from, answer.pick) / SPRINT);
  mover.path = [...mover.path.filter(([t]) => t < hit), [hit, at.x, at.y], [hit + 0.001, answer.from.x, answer.from.y], [hit + run, answer.pick.x, answer.pick.y]];
}

// The other team's attacks: by its 4 (on our right), its 2, its 3 under a single block, its 4 under one.
const ATTACKS = [
  { attacker: 4, a: 3, double: true },
  { attacker: 2, a: -3, double: true },
  { attacker: 3, a: 0, double: false },
  { attacker: 4, a: 3, double: false },
] as const;

/** A defence's spot's reason, by its place in the perimeter. */
function defenceWhy([depth, across]: Spot, a: number, double: boolean): string {
  if (depth >= 7) {
    return 'deep';
  }
  if (depth >= 5) {
    return Math.sign(across) === Math.sign(a) ? 'line' : 'cross';
  }
  if (!double && Math.abs(a) < 1.5) {
    return 'wing';
  }
  return Math.sign(across) === Math.sign(a) ? 'tip' : 'off';
}

/** The other team attacks: where does `me` defend? */
export function defence(random: Random): SpotRound {
  const { attacker, a, double } = pick(random, ATTACKS);
  const spots = perimeter(a, double);
  const blockers = blocking(spots);
  const me = pick(
    random,
    [...spots.keys()].filter((p) => !blockers.includes(p)),
  );
  const SET = 1.3;
  const ATTACK = SET + (attacker === 3 ? 0.75 : 1.1);
  const ask = SET + 0.2;
  const land = ATTACK + 0.55;
  const spot = F(spots.get(me) as Spot);
  const start = away(random, spots.get(me) as Spot, 1.5);
  const clip = (answer: Answer | null): Clip => {
    const setter = attacker === 2 ? 3 : 2;
    const them = [4, 3, 2, 5, 6, 1].map((p) => {
      if (p === attacker) {
        const from: Spot = attacker === 3 ? [2.4, 0] : [3.6, -a * 1.1];
        return theirs(p, [0, from], [SET + 0.15, from], [ATTACK - 0.05, [0.7, -a]]);
      }
      if (p === setter) {
        return theirs(p, [0, THEIR_BASE[p]], [SET - 0.3, [0.8, 1]]);
      }
      return theirs(p, [0, THEIR_BASE[p]]);
    });
    const us = [4, 3, 2, 5, 6, 1].map((p) => {
      const m = ours(p, [0, p === me ? start : OUR_BASE[p]]);
      if (p !== me) {
        go(m, SET + 0.1, ATTACK - 0.25, F(spots.get(p) as Spot));
      }
      if (blockers.includes(p)) {
        m.jumps = [[ATTACK + 0.05, 0.6]];
      }
      return m;
    });
    const movers = [...them, ...us];
    const by = (key: number) => movers.find((m) => m.key === key) as Mover;
    const { contacts, places, add } = touches();
    add(0.15, 'pass', by(THEIRS + 6), up(O([6.8, 0]), 0.8));
    add(SET, 'set', by(THEIRS + setter), up(O([0.7, 1]), 2.5));
    add(ATTACK, 'attack', by(THEIRS + attacker), up(O([0.5, -a]), 3.05));
    let end = ATTACK;
    if (answer) {
      answered(by(me), ATTACK, answer);
      if (answer.good) {
        add(land, 'dig', by(me), up(spot, 0.7));
        end = counter(add, movers, me, land, random);
      } else {
        add(land, 'floor', null, up(spot, 0.11), 'point');
        end = huddle(movers, 2, land + 0.2);
      }
    }
    return { movers, contacts, places, end, missed: answer && !answer.good ? me : undefined, won: answer ? (answer.good ? 1 : 2) : undefined };
  };
  return {
    kind: 'spot',
    level: 'defence',
    ask,
    cameras: [[0, BEHIND]],
    question: ['ask.defence', { n: me }],
    why: [`why.${defenceWhy(spots.get(me) as Spot, a, double)}`],
    me,
    spot,
    hit: ATTACK,
    land,
    clip,
  };
}

/** The other team serves: where does `me` wait for it? The receivers in a line, the setter at the net. */
export function reception(random: Random): SpotRound {
  const me = pick(random, [...RECEIVERS, 2, 4, 3]);
  const front = me === 4 || me === 3;
  const SERVE = 1.3;
  const ask = 0.35;
  const PASS = SERVE + 1.15;
  // The player starts off their spot: the setter at the back, a receiver further than GOOD_M.
  const startSpot: Spot = me === 2 ? [4.5, 1.5] : away(random, RECEPTION[me], 3);
  const spot = F(RECEPTION[me]);
  const served = me === 2 ? pick(random, RECEIVERS) : me;
  const serverAcross = pick(random, [-2.5, 0, 2.5]);
  const land = me === 2 ? PASS + 1.1 : front ? PASS + 1 : PASS;
  const clip = (answer: Answer | null): Clip => {
    const them = [4, 3, 2, 5, 6, 1].map((p) => theirs(p, [0, p === 1 ? [9.8, serverAcross] : THEIR_BASE[p]]));
    const us = [4, 3, 2, 5, 6, 1].map((p) => ours(p, [0, p === me ? startSpot : RECEPTION[p]]));
    const movers = [...them, ...us];
    const by = (key: number) => movers.find((m) => m.key === key) as Mover;
    const { contacts, places, add } = touches();
    add(SERVE, 'serve', by(THEIRS + 1), up(O([9.5, serverAcross]), 2.7));
    let end = ask;
    if (answer) {
      answered(by(me), SERVE, answer);
      const receive = F(RECEPTION[served]);
      if (front) {
        // The pass goes to the setter, who sets the front player waiting at the net: there or not.
        add(PASS, 'pass', by(served), up(receive, 0.9));
        if (answer.good) {
          end = counter(add, movers, me, PASS, random, by(2), by(me));
        } else {
          add(land, 'set', by(2), up(F([1.5, 1]), 2.4));
          add(land + 1, 'floor', null, up(F([0.9, me === 4 ? -3 : 0]), 0.11), 'point');
          end = huddle(movers, 2, land + 1.2);
        }
      } else if (me !== 2) {
        if (answer.good) {
          add(PASS, 'pass', by(me), up(receive, 0.9));
          end = counter(add, movers, me, PASS, random);
        } else {
          add(PASS + 0.05, 'floor', null, up(receive, 0.11), 'point');
          end = huddle(movers, 2, PASS + 0.25);
        }
      } else {
        add(PASS, 'pass', by(served), up(receive, 0.9));
        if (answer.good) {
          // The pass reaches the setter: on to the attack.
          end = counter(add, movers, me, PASS, random, by(me));
        } else {
          add(land, 'floor', null, up(F([1.4, 2]), 0.11), 'point');
          end = huddle(movers, 2, land + 0.2);
        }
      }
    }
    return { movers, contacts, places, end, missed: answer && !answer.good ? me : undefined, won: answer ? (answer.good ? 1 : 2) : undefined };
  };
  return {
    kind: 'spot',
    level: 'reception',
    ask,
    cameras: [[0, BEHIND]],
    question: ['ask.reception', { n: me }],
    why: [me === 2 ? 'why.setter' : front ? 'why.front' : 'why.receive'],
    me,
    spot,
    hit: SERVE,
    land,
    clip,
  };
}

/** Our team attacks: where does `me` cover the ball the block sends back? */
export function covering(random: Random): SpotRound {
  const attacker = pick(random, [4, 4, 3] as const);
  const spots = cover(attacker);
  // The setter, who has just set, covers from where they stand.
  const me = pick(
    random,
    [...spots.keys()].filter((p) => p !== 2),
  );
  const SET = 1.2;
  const ATTACK = SET + (attacker === 3 ? 0.7 : 1.1);
  const ask = SET + 0.2;
  const BLOCK = ATTACK + 0.08;
  const land = BLOCK + 0.9;
  const across = attacker === 4 ? -3 : 0;
  const spot = F(spots.get(me) as Spot);
  const STARTS: Record<number, Spot> = { 4: [3.6, -3.4], 3: [2.4, 0], 2: [1, 2], 5: [6, -2.8], 6: [6, 0], 1: [6, 2.8], [me]: away(random, spots.get(me) as Spot, 1.5) };
  const clip = (answer: Answer | null): Clip => {
    const us = [4, 3, 2, 5, 6, 1].map((p) => {
      const m = ours(p, [0, STARTS[p]]);
      if (p === attacker) {
        go(m, SET + 0.15, ATTACK - 0.05, F([0.7, across]));
      } else if (p === 2) {
        go(m, 0.2, SET - 0.3, F([0.9, 1]));
      }
      if (p !== me && spots.has(p)) {
        go(m, SET + 0.2, ATTACK, F(spots.get(p) as Spot));
      }
      return m;
    });
    // Their block: the two players facing the attack.
    const blockAt = (side: number): Spot => [0.5, -across + side * 0.45];
    const them = [4, 3, 2, 5, 6, 1].map((p) => {
      const blocker = attacker === 4 ? p === 2 || p === 3 : p === 3 || p === 4;
      const m = theirs(p, [0, THEIR_BASE[p]]);
      if (blocker) {
        go(m, SET + 0.1, ATTACK - 0.3, O(blockAt(p === 3 ? (attacker === 4 ? -1 : 1) : attacker === 4 ? 1 : -1)));
        m.jumps = [[ATTACK + 0.05, 0.6]];
      }
      return m;
    });
    const movers = [...us, ...them];
    const by = (key: number) => movers.find((m) => m.key === key) as Mover;
    const { contacts, places, add } = touches();
    add(0.15, 'pass', by(6), up(F([6, 0]), 0.9));
    add(SET, 'set', by(2), up(F([0.9, 1]), 2.4));
    add(ATTACK, 'attack', by(attacker), up(F([0.5, across]), 3));
    let end = ATTACK;
    if (answer) {
      answered(by(me), ATTACK, answer);
      add(BLOCK, 'block', by(THEIRS + (attacker === 4 ? 2 : 3)), up(O([0.25, -across]), 2.85));
      if (answer.good) {
        add(land, 'dig', by(me), up(spot, 0.6));
        end = counter(add, movers, me, land, random);
      } else {
        add(land, 'floor', null, up(spot, 0.11), 'point');
        end = huddle(movers, 2, land + 0.2);
      }
    }
    return { movers, contacts, places, end, missed: answer && !answer.good ? me : undefined, won: answer ? (answer.good ? 1 : 2) : undefined };
  };
  return {
    kind: 'spot',
    level: 'cover',
    ask,
    cameras: [[0, BEHIND]],
    question: ['ask.cover', { n: me, attacker }],
    why: [closeCover(attacker).includes(me) ? 'why.coverClose' : 'why.coverDeep'],
    me,
    spot,
    hit: ATTACK,
    land,
    clip,
  };
}

// The rules' questions.
const FAULT: Text[] = [['choice.fault'], ['choice.fine']];

/** A ball landing by a line of our court: in, touching the line (in), out. */
function lineCall(random: Random, kind: 'in' | 'touch' | 'out'): ChoiceRound {
  // The drawn ball's centre past the line's outer edge: the drawn ball is bigger than a real one.
  const past = { in: -0.4, touch: 0.12, out: 0.5 }[kind];
  const endLine = random() < 0.5;
  const sideSign = pick(random, [-1, 1]);
  const at: Point = endLine ? { x: 9 + past, y: (random() - 0.5) * 5 } : { x: 3.5 + random() * 4, y: sideSign * (4.5 + past) };
  const attacker = pick(random, [4, 2]);
  const them = [4, 3, 2, 5, 6, 1].map((p) => theirs(p, [0, p === attacker ? [0.8, attacker === 4 ? -3 : 3] : p === 2 ? [0.8, 1] : THEIR_BASE[p]]));
  const us = [4, 3, 2, 5, 6, 1].map((p) => ours(p, [0, OUR_BASE[p]]));
  const movers = [...them, ...us];
  const by = (key: number) => movers.find((m) => m.key === key) as Mover;
  const { contacts, places, add } = touches();
  add(0.05, 'set', by(THEIRS + (attacker === 2 ? 3 : 2)), up(O([0.8, 1]), 2.5));
  add(1.05, 'attack', by(THEIRS + attacker), up(O([0.5, attacker === 4 ? -3 : 3]), 3.1));
  add(1.75, 'floor', null, up(at, 0.11));
  // From outside, facing the court: the line across the view, the court beyond it.
  const close: Camera = endLine
    ? { eye: { x: 11.4, y: at.y + (at.y > 0 ? -1 : 1), h: 1.7 }, target: { x: 8.7, y: at.y, h: 0 }, fov: 40 }
    : { eye: { x: at.x + 1, y: sideSign * 6.9, h: 1.7 }, target: { x: at.x, y: sideSign * 4.2, h: 0 }, fov: 40 };
  return {
    kind: 'choice',
    level: 'rules',
    ask: 1.8,
    cameras: [
      [0, BEHIND],
      [1.6, close],
    ],
    question: ['ask.line'],
    why: [`why.line_${kind}`],
    choices: [['choice.in'], ['choice.out']],
    right: kind === 'out' ? 1 : 0,
    clip: { movers, contacts, places, end: 1.85, quiet: true },
    call: { signal: kind === 'out' ? 'out' : 'in', to: kind === 'out' ? 1 : 2 },
    // The ball's last metres, then where it fell.
    replay: { from: 1.6, to: 1.85, speed: 0.12 },
  };
}

/** Our team plays three touches, four, or the block and three. */
function touchCount(kind: 'three' | 'four' | 'block'): ChoiceRound {
  const them = [4, 3, 2, 5, 6, 1].map((p) => theirs(p, [0, p === 4 ? [0.8, -3] : p === 2 ? [0.8, 1] : THEIR_BASE[p]]));
  const spots = perimeter(3, true);
  const us = [4, 3, 2, 5, 6, 1].map((p) => ours(p, [0, spots.get(p) as Spot]));
  const movers = [...them, ...us];
  const by = (key: number) => movers.find((m) => m.key === key) as Mover;
  const { contacts, places, add } = touches();
  add(0.05, 'set', by(THEIRS + 2), up(O([0.8, 1]), 2.5));
  add(1.05, 'attack', by(THEIRS + 4), up(O([0.5, -3]), 3.1));
  let t = 1.7;
  if (kind === 'block') {
    by(2).jumps = by(3).jumps = [[1.1, 0.6]];
    add(1.12, 'block', by(2), up(F([0.3, 2.8]), 2.95));
    go(by(6), 1.2, 2.1, F([4.7, 0.5]));
    add((t = 2.3), 'dig', by(6), up(F([4.5, 0.5]), 0.8));
  } else {
    add(t, 'dig', by(5), up(F([6, -2.5]), 0.7));
  }
  if (kind === 'four') {
    go(by(6), t, t + 0.8, F([4.2, -0.5]));
    add((t += 1.1), 'pass', by(6), up(F([4, -0.5]), 1));
  }
  go(by(2), t, t + 0.9, F([1.5, 1]));
  go(by(4), t + 0.8, t + 2, F([0.7, -3]));
  add((t += 1.1), 'set', by(2), up(F([1.3, 1]), 2.4));
  add((t += 1), 'attack', by(4), up(F([0.5, -3]), 3));
  add(t + 0.45, 'floor', null, up(O([5, 2]), 0.11), 'point');
  return {
    kind: 'choice',
    level: 'rules',
    ask: t + 0.5,
    cameras: [[0, SIDE]],
    question: ['ask.touches'],
    why: [`why.touches_${kind}`],
    choices: FAULT,
    right: kind === 'four' ? 0 : 1,
    clip: { movers, contacts, places, end: t + 0.5 },
    call: { signal: kind === 'four' ? 'four' : 'in', to: kind === 'four' ? 2 : 1 },
    replay: { from: 1, to: t + 0.1, speed: 0.7, counted: true },
  };
}

/** A back-row player attacks from behind the 3 m line, or from in front of it. */
function backRow(random: Random, kind: 'ok' | 'fault'): ChoiceRound {
  const takeoff = kind === 'ok' ? 3.6 : 2.1;
  const across = pick(random, [0, 2]);
  const attacker = across === 0 ? 6 : 1;
  const them = [4, 3, 2, 5, 6, 1].map((p) => theirs(p, [0, THEIR_BASE[p]]));
  const us = [4, 3, 2, 5, 6, 1].map((p) => ours(p, [0, RECEPTION[p]]));
  const movers = [...them, ...us];
  const by = (key: number) => movers.find((m) => m.key === key) as Mover;
  const { contacts, places, add } = touches();
  add(0.15, 'pass', by(5), up(F([6, -2.8]), 0.9));
  go(by(2), 0.2, 1, F([1, 1]));
  // There when the jump starts: the feet's place is what the rule looks at.
  go(by(attacker), 1, 1.9, F([takeoff, across]));
  add(1.25, 'set', by(2), up(F([0.9, 1]), 2.4));
  add(2.3, 'attack', by(attacker), up(F([takeoff - 0.3, across]), 3.05));
  add(2.75, 'floor', null, up(O([5, -1]), 0.11), 'point');
  // Along the 3 m line, the net on the left.
  const along: Camera = { eye: { x: 3, y: 12, h: 1.8 }, target: { x: 3, y: 0, h: 1.3 }, fov: 36 };
  return {
    kind: 'choice',
    level: 'rules',
    ask: 2.45,
    cameras: [
      [0, BEHIND],
      [1.3, along],
    ],
    question: ['ask.back', { n: attacker }],
    why: [`why.back_${kind}`],
    choices: FAULT,
    right: kind === 'fault' ? 0 : 1,
    clip: { movers, contacts, places, end: 3 },
    call: { signal: kind === 'fault' ? 'down' : 'in', to: kind === 'fault' ? 2 : 1 },
    replay: { from: 1.75, to: 2.35, speed: 0.2, marks: [F([takeoff, across])] },
  };
}

/** Our team before the other's serve: well placed, or two players overlapping. */
function overlapping(random: Random, kind: 'ok' | 'depth' | 'side'): ChoiceRound {
  const jitter = () => (random() - 0.5) * 0.6;
  const base: Record<number, Spot> = { 4: [1.5, -2.8], 3: [2, 0], 2: [1.5, 2.8], 5: [5.5, -2.6], 6: [6, 0], 1: [5.5, 2.6] };
  const spots = Object.fromEntries(Object.entries(base).map(([p, [d, a]]) => [p, [d + jitter(), a + jitter()] as Spot])) as Record<number, Spot>;
  let why: Text = ['why.overlap_ok'];
  let at: number[] = [];
  if (kind === 'depth') {
    const [front, back] = pick(random, [
      [4, 5],
      [3, 6],
      [2, 1],
    ]);
    // The front player hides behind the back one, as in a reception: one step too far.
    spots[front] = [spots[back][0] + 0.5, spots[back][1] + 0.3];
    why = ['why.overlap_depth', { front, back }];
    at = [front, back];
  } else if (kind === 'side') {
    const [left, middle, right] = pick(random, [
      [4, 3, 2],
      [5, 6, 1],
    ]);
    const outside = pick(random, [left, right]);
    spots[middle] = [spots[middle][0], spots[outside][1] + (outside === left ? -0.5 : 0.5)];
    why = ['why.overlap_side', { middle, left, right }];
    at = [middle, outside];
  }
  const them = [4, 3, 2, 5, 6, 1].map((p) => theirs(p, [0, p === 1 ? [9.8, 2] : THEIR_BASE[p]]));
  const us = [4, 3, 2, 5, 6, 1].map((p) => ours(p, [0, spots[p]]));
  const movers = [...them, ...us];
  const { contacts, places, add } = touches();
  // The question is before the serve: the ball in the server's hand.
  add(1.6, 'serve', movers.find((m) => m.key === THEIRS + 1) as Mover, up(O([9.5, 2]), 2.7));
  return {
    kind: 'choice',
    level: 'rules',
    ask: 0.6,
    cameras: [[0, ABOVE]],
    badges: true,
    question: ['ask.overlap'],
    why,
    choices: FAULT,
    right: overlap(spots) ? 0 : 1,
    clip: { movers, contacts, places, end: 0.6 },
    call: { signal: kind === 'ok' ? 'go' : 'rotate', to: 2 },
    // Nobody moves: the players at fault, marked.
    replay: { from: 0.6, to: 0.6, speed: 1, marks: at.map((p) => F(spots[p])) },
  };
}

/** The other team attacks wide of our block: off a hand and out, or out without a touch. */
function blockOut(random: Random, kind: 'touched' | 'missed'): ChoiceRound {
  const sign = pick(random, [-1, 1]);
  const attacker = sign < 0 ? 4 : 2;
  const blockers = sign < 0 ? [3, 2] : [3, 4];
  const them = [4, 3, 2, 5, 6, 1].map((p) => theirs(p, [0, p === attacker ? [0.8, sign * 3] : p === (attacker === 2 ? 3 : 2) ? [0.8, 1] : THEIR_BASE[p]]));
  // Facing the attack, a touch apart, or too far in to reach it.
  const inside = kind === 'touched' ? 2.75 : 2.15;
  const us = [4, 3, 2, 5, 6, 1].map((p) => {
    const k = blockers.indexOf(p);
    const m = ours(p, [0, k >= 0 ? [0.5, -sign * (inside - 0.45 + k * 0.9)] : (perimeter(-sign * 3, true).get(p) as Spot)]);
    if (k >= 0) {
      // High enough for the outer hand to meet the ball over the net.
      m.jumps = [[1.12, 0.75]];
    }
    return m;
  });
  const movers = [...them, ...us];
  const by = (key: number) => movers.find((m) => m.key === key) as Mover;
  const { contacts, places, add } = touches();
  add(0.05, 'set', by(THEIRS + (attacker === 2 ? 3 : 2)), up(O([0.8, 1]), 2.5));
  add(1.05, 'attack', by(THEIRS + attacker), up(O([0.5, sign * 3]), 2.9));
  // Touched: off the outer hand, the ball pops up and away, plain to see; missed: past it, untouched.
  const land = kind === 'touched' ? 2.55 : 1.85;
  if (kind === 'touched') {
    add(1.13, 'block', by(blockers[1]), up({ x: 0.4, y: sign * 3.45 }, 2.45));
    add(land, 'floor', null, up({ x: 3.2, y: sign * 8.4 }, 0.11));
  } else {
    add(land, 'floor', null, up({ x: 7.2, y: sign * 6.4 }, 0.11));
  }
  // From behind the attacker, the blockers' hands facing the camera: the touch shows against them.
  const facing: Camera = { eye: { x: -2.6, y: sign * 6.6, h: 2.9 }, target: { x: 0.4, y: sign * 3.3, h: 2.2 }, fov: 44 };
  return {
    kind: 'choice',
    level: 'rules',
    ask: land + 0.3,
    cameras: [[0, facing]],
    speed: 0.5,
    question: ['ask.blockout'],
    why: [`why.block_${kind}`],
    choices: [['choice.attack'], ['choice.defence']],
    right: kind === 'touched' ? 0 : 1,
    clip: { movers, contacts, places, end: land + 0.3 },
    call: { signal: kind === 'touched' ? 'touched' : 'out', to: kind === 'touched' ? 2 : 1 },
    replay: { from: 0.95, to: 1.4, speed: 0.12 },
  };
}

// The rules' topics, each with its variants.
const RULES: ((random: Random) => ChoiceRound)[][] = [
  [(r) => lineCall(r, 'in'), (r) => lineCall(r, 'touch'), (r) => lineCall(r, 'out')],
  [() => touchCount('three'), () => touchCount('four'), () => touchCount('block')],
  [(r) => backRow(r, 'ok'), (r) => backRow(r, 'fault')],
  [(r) => overlapping(r, 'ok'), (r) => overlapping(r, 'depth'), (r) => overlapping(r, 'side')],
  [(r) => blockOut(r, 'touched'), (r) => blockOut(r, 'missed')],
];

// A match's rounds: its points and the one that decides a tie.
const ROUNDS = QUESTIONS + 1;

/** A rules game: every topic before one comes back, never one twice in a row, its variants each once. */
function rulesGame(random: Random): ChoiceRound[] {
  const variants = RULES.map((topic) => shuffled(random, topic));
  const order: number[] = [];
  while (order.length < ROUNDS) {
    let next = shuffled(
      random,
      RULES.map((_, i) => i),
    );
    if (next[0] === order[order.length - 1]) {
      next = [...next.slice(1), next[0]];
    }
    order.push(...next);
  }
  return order.slice(0, ROUNDS).map((topic) => {
    const make = variants[topic].shift() ?? pick(random, RULES[topic]);
    return make(random);
  });
}

// Tries for a play not seen yet in the game before one may come back.
const FRESH_TRIES = 200;

/** A placement play's situation: who answers and where. */
const situation = (round: SpotRound) => `${round.me}:${round.spot.x.toFixed(1)},${round.spot.y.toFixed(1)}`;

const MAKERS: Record<Exclude<Level, 'rules'>, (random: Random) => SpotRound> = { defence, reception, cover: covering };

/** A match of `level`: QUESTIONS rounds and the deciding one, each situation once before any comes back, never the same
 * player twice in a row. */
export function rounds(level: Level, random: Random = Math.random): Round[] {
  if (level === 'rules') {
    return rulesGame(random);
  }
  const out: SpotRound[] = [];
  const seen = new Set<string>();
  while (out.length < ROUNDS) {
    const last = out[out.length - 1];
    let round: SpotRound | null = null;
    let again: SpotRound | null = null;
    for (let i = 0; i < FRESH_TRIES && !round; i++) {
      const candidate = MAKERS[level](random);
      if (candidate.me !== last?.me) {
        if (!seen.has(situation(candidate))) {
          round = candidate;
        } else {
          again ??= candidate;
        }
      }
    }
    // None new for another player: one seen comes back, the unseen ones still to come.
    round ??= again;
    if (round) {
      seen.add(situation(round));
      out.push(round);
    }
  }
  return out;
}
