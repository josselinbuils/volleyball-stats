/** Where the textbook puts each player, as leisure and club coaches teach it: the perimeter defence (`defense.py`'s, the
 * owner's team's), the reception in a line of three, the 3-2 attack cover. */

/** A place in a team's half: [metres from the net, metres to the players' right as they face it]. */
export type Spot = [number, number];

export interface Point {
  x: number;
  y: number;
}

/** The viewer's team plays the half x > 0 (`SceneState`'s court): its places on the court. */
export const ours = ([depth, across]: Spot): Point => ({ x: depth, y: -across });
/** The other team's, facing it. */
export const theirs = ([depth, across]: Spot): Point => ({ x: -depth, y: across });

export const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);

/** The positions in court order, the front row left to right, then the back row, each in its zone. */
export const POSITIONS = [4, 3, 2, 5, 6, 1] as const;
export const ZONES: Record<number, Spot> = { 4: [1, -3], 3: [1, 0], 2: [1, 3], 5: [6, -3], 6: [7, 0], 1: [6, 3] };
export const FRONT = [4, 3, 2];

// `defense.py`'s perimeter: the blockers' feet off the net, a double block's two apart, how far inside the sidelines they
// block; the off-blocker on the 3 m line 1 m inside the sideline, the tip behind a single block; the back row's corners 2 m
// inside the sidelines 6 m off the net, 6 at 7 m.
const NET_M = 0.5;
const PAIR_M = 0.9;
const REACH_M = 4;
const MIDDLE_M = 1.5;
const OFF: [number, number, number] = [3, -3.5, 4];
const TIP: [number, number, number] = [3, 1.5, 2];
const BACK: [number, number, number][] = [
  [6, -2.5, 5],
  [7, 0, 6],
  [6, 2.5, 1],
];
const MIRRORED: Record<number, number> = { 4: 2, 2: 4, 5: 1, 1: 5 };

/** Each position's spot in the perimeter defence against an attack `across` metres to the defenders' right, under a double
 * block or a single one (`defense.layout`). */
export function perimeter(across: number, double: boolean): Map<number, Spot> {
  if (across < 0) {
    const mirrored = perimeter(-across, double);
    return new Map([...mirrored].map(([p, [depth, x]]) => [MIRRORED[p] ?? p, [depth, -x || 0] as Spot]));
  }
  const at = Math.min(across, REACH_M);
  const centre = Math.min(at, REACH_M - PAIR_M / 2);
  const front: [number, number, number][] = double
    ? [
        [NET_M, centre - PAIR_M / 2, 3],
        [NET_M, centre + PAIR_M / 2, 2],
      ]
    : [[NET_M, at, 3]];
  if (across <= MIDDLE_M && !double) {
    front.push(OFF, [OFF[0], -OFF[1], 2]);
  } else {
    front.push(OFF, ...(double ? [] : [TIP]));
  }
  return new Map([...front, ...BACK].map(([depth, x, p]) => [p, [depth, x] as Spot]));
}

/** The positions blocking in a defence (`perimeter`): at the net. */
export const blocking = (spots: Map<number, Spot>) => [...spots].filter(([, [depth]]) => depth === NET_M).map(([p]) => p);

/** The reception in a line of three: the back row receives 6 m off the net, each a third of the court; the front row waits
 * at the net, the setter (2) on the right. */
export const RECEPTION: Record<number, Spot> = { 4: [1.5, -3], 3: [1.5, 0], 2: [1, 2], 5: [6, -2.8], 6: [6, 0], 1: [6, 2.8] };
export const RECEIVERS = [5, 6, 1];

/** The 3-2 cover of an attack by 4 or 3, the setter being 2: three players low around the attacker, two behind them. */
export function cover(attacker: 4 | 3): Map<number, Spot> {
  return new Map<number, Spot>(
    attacker === 4
      ? [
          [5, [2.6, -3]],
          [3, [1.8, -1.4]],
          [2, [1.3, 0.4]],
          [6, [5, -1.5]],
          [1, [5.5, 1.5]],
        ]
      : [
          [4, [1.8, -2]],
          [2, [1.5, 1.6]],
          [6, [3, 0]],
          [5, [5.5, -2.5]],
          [1, [5.5, 2.5]],
        ],
  );
}
/** The cover's close ring, the others covering deep. */
export const closeCover = (attacker: 4 | 3) => (attacker === 4 ? [5, 3, 2] : [4, 2, 6]);

/** The positions at a serve breaking the overlap rule (each front player nearer the net than the back one behind them, each
 * row in its order from left to right), as [rule, positions]; null when none does. */
export function overlap(spots: Record<number, Spot>): ['depth', number, number] | ['side', number, number, number] | null {
  for (const [front, back] of [
    [4, 5],
    [3, 6],
    [2, 1],
  ]) {
    if (spots[front][0] >= spots[back][0]) {
      return ['depth', front, back];
    }
  }
  for (const [left, middle, right] of [
    [4, 3, 2],
    [5, 6, 1],
  ]) {
    if (!(spots[left][1] < spots[middle][1] && spots[middle][1] < spots[right][1])) {
      return ['side', middle, left, right];
    }
  }
  return null;
}
