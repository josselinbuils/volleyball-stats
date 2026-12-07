import type { Cause } from '@/components/Coach/helpers/coach';
import type { Insight } from '@/components/Stats/helpers/insights';

/** A point on the drill's court seen from the side, in metres: x from the net (the trained side at x < 0), y across. */
export type At = [number, number];

/** What a drill's court shows: players, the one feeding the balls, the balls' paths, the players' runs and the targets
 * ([x, y, width, height]). */
export interface Diagram {
  players: At[];
  feeders?: At[];
  balls?: [At, At][];
  runs?: [At, At][];
  zones?: [number, number, number, number][];
}

/** What a drill trains: a skill the coach names, or the body (`fitness`, without a ball). */
export type Skill = Cause | 'fitness';

/** A drill: its id names its texts (`drills.items.ID`), `players` the fewest it needs; `home`, done alone at home, its
 * diagram a room instead of the court (a few metres, the wall along x = `WALL`); none for a fitness drill. */
export interface Drill {
  id: string;
  skill: Skill;
  players: number;
  home?: boolean;
  diagram?: Diagram;
}

/** A home drill's wall, in metres from the room's middle. */
export const WALL = -3;

// The setter's target, between zones 2 and 3 a metre off the net, and the front left where attacks start.
const TARGET: At = [-1, 1];
const TARGET_ZONE: [number, number, number, number] = [-2, 0, 1.6, 2];
const LEFT: At = [-0.9, -3.3];

export const DRILLS: Drill[] = [
  {
    id: 'serveTargets',
    skill: 'serve',
    players: 2,
    diagram: {
      players: [[-9.8, 2.5]],
      balls: [
        [
          [-9.8, 2.5],
          [7.5, -3],
        ],
        [
          [-9.8, 2.5],
          [7.5, 0],
        ],
        [
          [-9.8, 2.5],
          [7.5, 3],
        ],
      ],
      zones: [
        [6.2, -4.3, 2.6, 2.6],
        [6.2, -1.3, 2.6, 2.6],
        [6.2, 1.7, 2.6, 2.6],
      ],
    },
  },
  {
    id: 'serveStreak',
    skill: 'serve',
    players: 1,
    diagram: {
      players: [[-9.8, 0]],
      balls: [
        [
          [-9.8, 0],
          [5.5, 1.5],
        ],
      ],
      zones: [[0.3, -4.3, 8.5, 8.6]],
    },
  },
  {
    id: 'serveShortLong',
    skill: 'serve',
    players: 1,
    diagram: {
      players: [[-9.8, 1]],
      balls: [
        [
          [-9.8, 1],
          [4, -2],
        ],
        [
          [-9.8, 1],
          [8, 2.5],
        ],
      ],
      zones: [
        [3.1, -4.3, 2, 8.6],
        [7, -4.3, 1.8, 8.6],
      ],
    },
  },
  {
    id: 'passTarget',
    skill: 'reception',
    players: 3,
    diagram: {
      players: [[-6, -1], TARGET],
      feeders: [[9.8, 2]],
      balls: [
        [
          [9.8, 2],
          [-6, -1],
        ],
        [[-6, -1], TARGET],
      ],
      zones: [TARGET_ZONE],
    },
  },
  {
    id: 'passThree',
    skill: 'reception',
    players: 5,
    diagram: {
      players: [[-5.5, -3], [-6.5, 0], [-5.5, 3], TARGET],
      feeders: [[9.8, -1]],
      balls: [
        [
          [9.8, -1],
          [-6, -1.5],
        ],
        [[-6, -1.5], TARGET],
      ],
      zones: [TARGET_ZONE],
    },
  },
  {
    id: 'passFootwork',
    skill: 'reception',
    players: 3,
    diagram: {
      players: [[-6, 0], TARGET],
      feeders: [[3, 0]],
      runs: [
        [
          [-6, 0],
          [-6, -2.5],
        ],
        [
          [-6, 0],
          [-6, 2.5],
        ],
      ],
      balls: [
        [
          [3, 0],
          [-6, -2.5],
        ],
        [[-6, -2.5], TARGET],
      ],
      zones: [TARGET_ZONE],
    },
  },
  {
    id: 'setTarget',
    skill: 'set',
    players: 3,
    diagram: {
      players: [TARGET, LEFT],
      feeders: [[-5, 1.5]],
      balls: [
        [[-5, 1.5], TARGET],
        [TARGET, LEFT],
      ],
      zones: [[-2, -4.3, 1.8, 2]],
    },
  },
  {
    id: 'setMoving',
    skill: 'set',
    players: 3,
    diagram: {
      players: [TARGET, LEFT],
      feeders: [[-5.5, 0]],
      runs: [[TARGET, [-2.6, 0.2]]],
      balls: [
        [
          [-5.5, 0],
          [-2.6, 0.2],
        ],
        [[-2.6, 0.2], LEFT],
      ],
      zones: [[-2, -4.3, 1.8, 2]],
    },
  },
  {
    id: 'attackApproach',
    skill: 'attack',
    players: 3,
    diagram: {
      players: [TARGET, [-4.6, -3.6], [-5.6, -3.6]],
      runs: [
        [
          [-4.6, -3.6],
          [-1.6, -3.1],
        ],
      ],
      balls: [
        [TARGET, LEFT],
        [LEFT, [6.5, 3]],
      ],
    },
  },
  {
    id: 'attackAim',
    skill: 'attack',
    players: 3,
    diagram: {
      players: [TARGET, [-4.6, -3.6]],
      runs: [
        [
          [-4.6, -3.6],
          [-1.6, -3.1],
        ],
      ],
      balls: [
        [LEFT, [7.5, 3]],
        [LEFT, [7.5, -3.4]],
        [LEFT, [2, -2]],
      ],
      zones: [
        [6.2, 1.7, 2.6, 2.6],
        [6.2, -4.3, 2.6, 1.8],
        [1, -3.2, 2, 2.4],
      ],
    },
  },
  {
    id: 'blockHeld',
    skill: 'block',
    players: 2,
    diagram: { players: [[-0.8, 0]], feeders: [[0.8, 0]] },
  },
  {
    id: 'blockMove',
    skill: 'block',
    players: 1,
    diagram: {
      players: [[-0.8, 0]],
      runs: [
        [
          [-0.8, 0],
          [-0.8, -3],
        ],
        [
          [-0.8, 0],
          [-0.8, 3],
        ],
      ],
    },
  },
  {
    id: 'digCoach',
    skill: 'defense',
    players: 2,
    diagram: {
      players: [[-6.5, -2.8]],
      feeders: [[-1.2, -3.2]],
      balls: [
        [
          [-1.2, -3.2],
          [-6.5, -2.8],
        ],
        [
          [-6.5, -2.8],
          [-3, 0.5],
        ],
      ],
      zones: [[-4, -0.5, 2, 2]],
    },
  },
  {
    id: 'digSystem',
    skill: 'defense',
    players: 5,
    diagram: {
      players: [[-0.8, -3], [-6, -3.3], [-7.5, 0], [-6, 3.3], TARGET],
      feeders: [[1.2, -3.3]],
      balls: [
        [
          [1.2, -3.3],
          [-6, 3.3],
        ],
        [[-6, 3.3], TARGET],
      ],
      zones: [TARGET_ZONE],
    },
  },
  {
    id: 'pepper',
    skill: 'defense',
    players: 2,
    diagram: {
      players: [
        [-7.5, 0],
        [-2.5, 0],
      ],
      balls: [
        [
          [-7.5, -0.5],
          [-2.5, -0.5],
        ],
        [
          [-2.5, 0.5],
          [-7.5, 0.5],
        ],
      ],
    },
  },
  {
    id: 'freeDeep',
    skill: 'relance',
    players: 2,
    diagram: {
      players: [[-4, 0]],
      feeders: [[3, 2.5]],
      balls: [
        [
          [3, 2.5],
          [-4, 0],
        ],
        [
          [-4, 0],
          [7.8, -2.5],
        ],
      ],
      zones: [[7, -4.3, 1.8, 8.6]],
    },
  },
  {
    id: 'freeAttack',
    skill: 'relance',
    players: 5,
    diagram: {
      players: [[-6, -2], [-6, 2], TARGET, [-4.6, -3.6]],
      feeders: [[5, 0]],
      runs: [
        [
          [-4.6, -3.6],
          [-1.6, -3.1],
        ],
      ],
      balls: [
        [
          [5, 0],
          [-6, -2],
        ],
        [[-6, -2], TARGET],
        [TARGET, LEFT],
      ],
    },
  },
  {
    id: 'rotations',
    skill: 'fault',
    players: 6,
    diagram: {
      players: [
        [-1.5, -3],
        [-1.5, 0],
        [-1.5, 3],
        [-6, -3],
        [-6, 0],
        [-6, 3],
      ],
      runs: [
        [
          [-6, 3],
          [-1.6, 1.2],
        ],
        [
          [-1.5, 3],
          [-4.5, 3.3],
        ],
      ],
    },
  },
  {
    id: 'landing',
    skill: 'fault',
    players: 1,
    diagram: {
      players: [[-4.2, -2]],
      runs: [
        [
          [-4.2, -2],
          [-1.3, -1.5],
        ],
      ],
      zones: [[-1.1, -4.3, 1, 8.6]],
    },
  },
  {
    id: 'callIt',
    skill: 'missed',
    players: 3,
    diagram: {
      players: [
        [-6, -2.6],
        [-6, 2.6],
      ],
      feeders: [[4, 0]],
      runs: [
        [
          [-6, -2.6],
          [-6, -0.5],
        ],
      ],
      balls: [
        [
          [4, 0],
          [-6, 0],
        ],
      ],
    },
  },
  {
    id: 'noFloor',
    skill: 'missed',
    players: 6,
    diagram: {
      players: [
        [-6, -2.5],
        [-6, 2.5],
        [-2, 0],
        [6, -2.5],
        [6, 2.5],
        [2, 0],
      ],
      balls: [
        [
          [2, 0],
          [-4.5, 0],
        ],
      ],
    },
  },
  // At home, alone: a wall and a ball.
  {
    id: 'homeToss',
    skill: 'serve',
    players: 1,
    home: true,
    diagram: {
      players: [[-0.6, 0.3]],
      balls: [
        [
          [-0.6, 0.3],
          [0.4, -0.3],
        ],
      ],
      zones: [[0.15, -0.55, 0.5, 0.5]],
    },
  },
  {
    id: 'homeWallDigs',
    skill: 'reception',
    players: 1,
    home: true,
    diagram: {
      players: [[0, 0]],
      balls: [
        [
          [0, 0],
          [-2.95, -0.2],
        ],
        [
          [-2.95, 0.2],
          [0, 0],
        ],
      ],
    },
  },
  {
    id: 'homeWallSets',
    skill: 'set',
    players: 1,
    home: true,
    diagram: {
      players: [[-1, 0]],
      balls: [
        [
          [-1, 0],
          [-2.95, -0.2],
        ],
        [
          [-2.95, 0.2],
          [-1, 0],
        ],
      ],
    },
  },
  {
    id: 'homeWallHits',
    skill: 'attack',
    players: 1,
    home: true,
    diagram: {
      players: [[0, 0]],
      balls: [
        [
          [0, 0],
          [-1.7, -0.3],
        ],
        [
          [-1.7, -0.3],
          [-2.95, 0],
        ],
        [
          [-2.95, 0.3],
          [0, 0],
        ],
      ],
      zones: [[-2, -0.6, 0.6, 0.6]],
    },
  },
  {
    id: 'homeBlockSteps',
    skill: 'block',
    players: 1,
    home: true,
    diagram: {
      players: [[-2.4, 0]],
      runs: [
        [
          [-2.4, 0],
          [-2.4, -1.2],
        ],
        [
          [-2.4, 0],
          [-2.4, 1.2],
        ],
      ],
    },
  },
  ...['fitnessBalance', 'fitnessLanding', 'fitnessShoulder', 'fitnessPlank'].map((id): Drill => ({ id, skill: 'fitness', players: 1, home: true })),
];

/** The skills the drills train, in the drills' order. */
export const SKILLS: Skill[] = [...new Set(DRILLS.map((d) => d.skill))];

/** The drills of `skill`. */
export const drillsOf = (skill: Skill): Drill[] => DRILLS.filter((d) => d.skill === skill);

// The skill a match page's thing to work on (`toWorkOn`) is trained by.
const BY_INSIGHT: Record<string, Cause> = {
  serveFaults: 'serve',
  receptionFaults: 'reception',
  receptionUnattacked: 'reception',
  receptionOver: 'reception',
  poorPasses: 'reception',
  attackFaults: 'attack',
  digFaults: 'defense',
  digUnattacked: 'defense',
  digOver: 'defense',
  relanceFaults: 'relance',
};

/** The skill that trains what `insight` tells to work on; null for a strength. */
export const skillOf = (insight: Pick<Insight, 'key'>): Cause | null => BY_INSIGHT[insight.key] ?? null;
