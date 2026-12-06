import type { Contact, Person, Rally } from '@/lib/match';
import type { SceneState } from '@/scene3d/scene';
import { isTouch } from '@/helpers/contacts';
import { ball3dAt, trail3dAt, type Point3 } from '@/components/Watch/helpers/flight';
import { ballBeforeServe, keyed, posesAt, restPose, SPEED_S, type Dot, type Pose } from '@/components/Watch/helpers/pose';
import type { Point } from '@/components/Game/helpers/spots';

/** A figure of a scripted play: where it stands over time, [time, x, y] in time order, and its jumps without the ball
 * (a block), each [time at its top, height]. */
export interface Mover {
  key: number;
  team: 1 | 2;
  label: string;
  path: [number, number, number][];
  jumps?: [number, number][];
}

/** A scripted play: its figures, the ball's touches with their 3D places, its length; `quiet` without the landings' rings
 * (a line call). */
export interface Clip {
  movers: Mover[];
  contacts: Contact[];
  places: Map<number, Point3>;
  end: number;
  quiet?: boolean;
}

/** A touch of a scripted play: by `mover` (none for the floor) at `at`, `t` seconds in. */
export function touch(i: number, t: number, type: Contact['type'], mover: Mover | null, at: Point3, result: Contact['result'] = 'play'): Contact {
  const g = mover?.team ?? (at.x < 0 ? 2 : 1);
  return {
    i,
    t,
    type,
    side: g === 1 ? 'right' : 'left',
    team: g,
    g,
    rally: 0,
    set: 1,
    x: at.x,
    y: at.y,
    zone: null,
    result,
    person: mover?.key ?? null,
    player: mover?.key ?? null,
    name: null,
  };
}

/** Builds a clip's touches in order: each `add` numbers its touch and keeps its place. */
export function touches() {
  const contacts: Contact[] = [];
  const places = new Map<number, Point3>();
  return {
    contacts,
    places,
    add(t: number, type: Contact['type'], mover: Mover | null, at: Point3, result: Contact['result'] = 'play') {
      const c = touch(contacts.length, t, type, mover, at, result);
      contacts.push(c);
      places.set(c.i, at);
      return c;
    },
  };
}

/** Where `mover` stands at `t`. */
export function placeAt(mover: Mover, t: number): Point {
  const path = mover.path;
  return {
    x: keyed(
      path.map(([at, x]) => [at, x]),
      t,
    ),
    y: keyed(
      path.map(([at, , y]) => [at, y]),
      t,
    ),
  };
}

// A block's jump: its time in the air either side of its top; its arms overhead.
const BLOCK_HALF_S = 0.35;
const BLOCK_ARMS = { pitch: Math.PI * 0.95, roll: 0.12, stretch: 1.25, bend: 0.1 };

const people = (movers: Mover[]): Record<string, Person> => Object.fromEntries(movers.map((m) => [m.key, { team: m.team, number: m.key, jersey: null, name: null }]));

/** The pose of `mover` at `t`: its touches' from `posesAt`, its block jumps here. */
function blockPose(mover: Mover, t: number, pose: Pose): Pose {
  for (const [top, height] of mover.jumps ?? []) {
    const u = (t - top + BLOCK_HALF_S) / (2 * BLOCK_HALF_S);
    // The arms rise before the takeoff and come down after the landing.
    const arms = Math.min(1, Math.max(0, 1 - Math.abs(t - top) / (BLOCK_HALF_S + 0.3)) * 2);
    if (arms > 0) {
      return {
        ...pose,
        jump: u > 0 && u < 1 ? height * 4 * u * (1 - u) : 0,
        crouch: pose.crouch * (1 - arms),
        arms: pose.arms.map((a) => ({
          pitch: a.pitch + (BLOCK_ARMS.pitch - a.pitch) * arms,
          roll: a.roll + (BLOCK_ARMS.roll - a.roll) * arms,
          stretch: a.stretch + (BLOCK_ARMS.stretch - a.stretch) * arms,
          bend: a.bend + (BLOCK_ARMS.bend - a.bend) * arms,
        })) as Pose['arms'],
      };
    }
  }
  return pose;
}

/** What the scene shows of `clip` at `t`; `moved` puts a figure elsewhere (the player going to their pick while the
 * play waits), running at `speed`; `tip` names one. */
export function frameAt(
  clip: Clip,
  t: number,
  { moved, speed = 0, wall = t, tip }: { moved?: { key: number; at: Point }; speed?: number; wall?: number; tip?: { key: number; text: string } } = {},
): Omit<SceneState, 'colors'> {
  const dotsAt = (at: number): Dot[] => clip.movers.map((m) => ({ person: m.key, ...(moved?.key === m.key ? moved.at : placeAt(m, at)) }));
  const dots = dotsAt(t);
  const rally: Rally = { i: 0, start: 0, end: clip.end + 2, set: 1, left: 2, flipped: false, winner: null, score: null, contacts: clip.contacts };
  const poses = posesAt(rally, t, dots, dotsAt(t - SPEED_S), dotsAt(t + SPEED_S), clip.places, people(clip.movers));
  if (moved) {
    poses.set(moved.key, restPose(moved.key, wall, speed, 1));
  }
  const first = clip.contacts.find(isTouch);
  const server = first?.type === 'serve' ? dots.find((d) => d.person === first.person) : undefined;
  return {
    players: clip.movers.map((m) => {
      const dot = dots.find((d) => d.person === m.key) as Dot;
      const pose = blockPose(m, t, poses.get(m.key) ?? restPose(m.key, t, 0, 1));
      return { key: m.key, team: m.team, label: m.label, x: dot.x + pose.shift.x, y: dot.y + pose.shift.y, jump: pose.jump, pose, tip: tip?.key === m.key ? tip.text : undefined };
    }),
    ball: ballBeforeServe(rally, t, server, clip.places, ball3dAt(clip.contacts, t, clip.places)),
    trail: trail3dAt(clip.contacts, t, clip.places),
    rings: clip.contacts.flatMap((c) => {
      const at = dots.find((d) => d.person === c.person);
      return at && t >= c.t - 0.1 && t <= c.t + 0.6 ? [{ x: at.x, y: at.y, f: (t - c.t + 0.1) / 0.7 }] : [];
    }),
    landings: clip.contacts.flatMap((c) => (!clip.quiet && c.type === 'floor' && c.x !== null && c.y !== null && t >= c.t && t <= c.t + 0.9 ? [{ x: c.x, y: c.y, f: (t - c.t) / 0.9 }] : [])),
    board: null,
  };
}
