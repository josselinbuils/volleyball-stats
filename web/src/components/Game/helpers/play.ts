import type { Contact, Person, Rally } from '@/lib/match';
import type { Mood, SceneState } from '@/scene3d/scene';
import { isTouch } from '@/helpers/contacts';
import { ball3dAt, trail3dAt, type Point3 } from '@/components/Watch/helpers/flight';
import { ballBeforeServe, blended, keyed, posesAt, restPose, SPEED_S, type Arm, type Dot, type Pose } from '@/components/Watch/helpers/pose';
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
 * (a line call); `missed` the figure who let the ball fall, their team fuming at them; `won` the team whose point it is once
 * the ball is down, cheering. */
export interface Clip {
  movers: Mover[];
  contacts: Contact[];
  places: Map<number, Point3>;
  end: number;
  quiet?: boolean;
  missed?: number;
  won?: 1 | 2;
}

/** When the ball is down, the point won; null in a play without. */
export const pointAt = (clip: Clip): number | null => (clip.won === undefined ? null : (clip.contacts.find((c) => c.type === 'floor')?.t ?? null));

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
      return { ...blended(pose, { ...pose, crouch: 0, arms: [BLOCK_ARMS, BLOCK_ARMS] }, arms), jump: u > 0 && u < 1 ? height * 4 * u * (1 - u) : 0 };
    }
  }
  return pose;
}

// A ball let fall: the team turns on the culprit over FUME_S, then keeps at it to a beat, as in a cartoon.
const FUME_S = 0.4;
const BEAT_HZ = 2.4;
const CHEER_HZ = 1.1;
export const arm = (pitch: number, roll: number, bend: number, stretch = 1): Arm => ({ pitch, roll, stretch, bend });
export const STILL: Pose = { jump: 0, crouch: 0, lean: 0, stride: 0, shift: { x: 0, y: 0 }, arms: [arm(0, 0, 0.2), arm(0, 0, 0.2)] };
/** How a teammate fumes, `beat` swinging between -1 and 1: hopping with fists shaken overhead, stamping with arms spread
 * wide, a finger jabbed at the culprit, hands on the head. */
const FUMES: ((beat: number) => Partial<Pose>)[] = [
  (beat) => ({ jump: 0.16 * Math.abs(beat), arms: [arm(2.7 + 0.25 * beat, -0.3, 1 + 0.5 * beat), arm(2.7 - 0.25 * beat, -0.3, 1 - 0.5 * beat)] }),
  (beat) => ({ lean: 0.2, stride: 0.5 * beat, arms: [arm(0.7 + 0.2 * beat, -0.9, 1.3, 1.1), arm(0.7 + 0.2 * beat, -0.9, 1.3, 1.1)] }),
  (beat) => ({ lean: 0.3, arms: [arm(1.45, 0.1, 0, 1.3 + 0.2 * beat), arm(0.3, -0.6, 1.6)] }),
  (beat) => ({ lean: -0.12 + 0.08 * beat, arms: [arm(2.5, 0.25, 2), arm(2.5, 0.25, 2)] }),
];
/** The culprit: small, a hand behind the head. */
const SORRY: Pose = { ...STILL, crouch: 0.6, lean: 0.15, arms: [arm(2.5, 0.25, 2.1), STILL.arms[1]] };

// A point won: the winners gather at their half's centre and cheer over CHEER_S.
const CHEER_S = 0.3;
export const HUDDLE: Record<1 | 2, Point> = { 1: { x: 4, y: 0 }, 2: { x: -4, y: 0 } };
/** How a winner cheers, `beat` swinging between -1 and 1: jumping with both arms up, pumping a fist, hopping with the arms
 * waving wide, clapping overhead. */
const CHEERS: ((beat: number) => Partial<Pose>)[] = [
  (beat) => ({ jump: 0.5 * Math.abs(beat), arms: [arm(2.9, -0.35, 0.1, 1.15), arm(2.9, -0.35, 0.1, 1.15)] }),
  (beat) => ({ jump: 0.25 * Math.abs(beat), lean: -0.05, arms: [arm(2.4 + 0.4 * beat, -0.1, 0.9 - 0.6 * beat), arm(0.5, -0.5, 1.4)] }),
  (beat) => ({ jump: 0.35 * Math.abs(beat), arms: [arm(2.6, -0.7 + 0.4 * beat, 0.1), arm(2.6, -0.7 - 0.4 * beat, 0.1)] }),
  (beat) => ({ jump: 0.12 * Math.abs(beat), arms: [arm(2.8, 0.1 + 0.35 * Math.abs(beat), 0.4), arm(2.8, 0.1 + 0.35 * Math.abs(beat), 0.4)] }),
];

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
  const culprit = clip.movers.find((m) => m.key === clip.missed);
  const fell = culprit && clip.contacts.find((c) => c.type === 'floor')?.t;
  const fuming = fell === undefined ? 0 : Math.min(1, Math.max(0, (t - fell) / FUME_S));
  const team = clip.movers.filter((m) => m.team === culprit?.team && m !== culprit);
  const blamed = culprit && placeAt(culprit, t);
  const down = pointAt(clip);
  const cheering = down === null ? 0 : Math.min(1, Math.max(0, (t - down) / CHEER_S));
  const winners = cheering > 0 ? clip.movers.filter((m) => m.team === clip.won) : [];
  return {
    players: clip.movers.map((m) => {
      const dot = dots.find((d) => d.person === m.key) as Dot;
      let pose = blockPose(m, t, poses.get(m.key) ?? restPose(m.key, t, 0, 1));
      const k = team.indexOf(m);
      const mood: Mood | undefined = fuming === 0 ? undefined : m === culprit ? 'sorry' : k >= 0 ? 'angry' : undefined;
      if (mood) {
        // Each to their own gesture and beat.
        const fume = mood === 'angry' ? { ...STILL, ...FUMES[k % FUMES.length](Math.sin(2 * Math.PI * (BEAT_HZ * wall + k * 0.37))) } : SORRY;
        pose = blended(pose, fume, fuming);
      }
      const w = winners.indexOf(m);
      if (w >= 0) {
        const cheer = CHEERS[w % CHEERS.length](Math.sin(2 * Math.PI * (CHEER_HZ * wall + w * 0.29)));
        // Their legs still run while they gather.
        pose = blended(pose, { ...STILL, stride: pose.stride, ...cheer }, cheering);
      }
      return {
        key: m.key,
        team: m.team,
        label: m.label,
        x: dot.x + pose.shift.x,
        y: dot.y + pose.shift.y,
        jump: pose.jump,
        pose,
        tip: tip?.key === m.key ? tip.text : undefined,
        mood,
        faces: mood === 'angry' ? blamed : w >= 0 ? HUDDLE[m.team] : undefined,
      };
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
