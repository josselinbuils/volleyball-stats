import { blended, type Pose } from '@/components/Watch/helpers/pose';
import { arm, pointAt, STILL, type Clip } from '@/components/Game/helpers/play';
import type { Camera, ChoiceRound } from '@/components/Game/helpers/scenes';

/** The first referee's signals: the ball in, out, touched by the block; four touches; a back-row attack's fault; the
 * positions'; the serve allowed. */
export type Signal = 'in' | 'out' | 'touched' | 'four' | 'down' | 'rotate' | 'go';
/** The referee's decision: the team pointed at (the point's, or who serves), then the signal. */
export interface Call {
  signal: Signal;
  to: 1 | 2;
}

const REST = STILL.arms[0];
const UPRIGHT = arm(0.9, 0, 1.9);
const gesture = (right: Pose['arms'][0], left: Pose['arms'][0]): Pose => ({ ...STILL, arms: [right, left] });
// Facing the court, the other team is on their right.
const towards = (team: 1 | 2): Pose => {
  const out = arm(0.15, -1.45, 0, 1.2);
  return team === 2 ? gesture(out, REST) : gesture(REST, out);
};

/** Each signal, `s` seconds in, as the rules' book draws them; with one arm, the left: the net's post hides the other from
 * REFEREE_VIEW. */
const SIGNALS: Record<Signal, (s: number, to: 1 | 2) => Pose> = {
  in: () => gesture(REST, arm(0.85, -0.45, 0, 1.3)),
  out: () => gesture(UPRIGHT, UPRIGHT),
  // A hand brushing the other's fingertips.
  touched: (s) => gesture(arm(1.75, 0.55 + 0.25 * Math.sin(9 * s), 0.9), UPRIGHT),
  four: () => gesture(REST, arm(2.9, -0.25, 0.05, 1.2)),
  down: (s) => gesture(REST, arm(1.3, 0, 0.55 + 0.75 * Math.cos(7 * s))),
  rotate: (s) => gesture(REST, arm(0.95 + 0.25 * Math.cos(8 * s), 0.3 + 0.3 * Math.sin(8 * s), 0.5)),
  // The arm sweeping over the net from the server's side.
  go: (s, to) => {
    const swept = arm(1.3, 0.5, 1.2);
    return blended(towards(to), to === 2 ? gesture(swept, REST) : gesture(REST, swept), Math.min(1, s / 0.5));
  },
};

// The referee points at a team first, then shows why; the view then goes to the replay.
const RISE_S = 0.25;
const POINT_S = 0.9;
export const REFEREE_S = 2.4;

/** The referee's pose `s` seconds after their whistle. */
export function callPose({ signal, to }: Call, s: number): Pose {
  if (s < POINT_S) {
    return blended(STILL, towards(to), Math.min(1, Math.max(0, s / RISE_S)));
  }
  return blended(towards(to), SIGNALS[signal](s - POINT_S, to), Math.min(1, (s - POINT_S) / RISE_S));
}

/** The referee's pose at `t` of a rally: an arm towards the point's team once the ball is down. */
export function pointPose(clip: Clip, t: number): Pose {
  const down = pointAt(clip);
  return clip.won === undefined || down === null ? STILL : blended(STILL, towards(clip.won), Math.min(1, Math.max(0, (t - down) / RISE_S)));
}

export const REFEREE_VIEW: Camera = { eye: { x: 1.7, y: -2.4, h: 3.8 }, target: { x: 0, y: -5.8, h: 2.15 }, fov: 34 };

/** After a rules answer, `s` seconds in: the referee's call, then the play again up to its key moment, held. */
export function replayAt({ ask, replay }: ChoiceRound, s: number): { t: number; again: boolean } {
  return s < REFEREE_S ? { t: ask, again: false } : { t: Math.min(replay.to, replay.from + (s - REFEREE_S) * replay.speed), again: true };
}

/** Our last touch of the ball at `t` and its number, the block not counted. */
export function touchCounted(clip: Clip, t: number): { key: number; text: string } | undefined {
  const played = clip.contacts.filter((c) => c.team === 1 && c.person !== null && c.type !== 'block' && c.t <= t);
  const last = played[played.length - 1];
  return last && { key: last.person as number, text: String(played.length) };
}

// The winners' view, and how long the camera takes to get there.
const CHEER_VIEW: Camera = { eye: { x: 10.2, y: 2.6, h: 2.8 }, target: { x: 4, y: 0, h: 1 }, fov: 42 };
const MOVE_S = 1.3;

/** `view` moving in on our team once the point is theirs. */
export function cheerView(view: Camera, clip: Clip, t: number): Camera {
  const down = pointAt(clip);
  if (clip.won !== 1 || down === null || t <= down) {
    return view;
  }
  const k = Math.min(1, (t - down) / MOVE_S);
  const u = k * k * (3 - 2 * k);
  const mix = (a: number, b: number) => a + (b - a) * u;
  const between = (a: Camera['eye'], b: Camera['eye']) => ({ x: mix(a.x, b.x), y: mix(a.y, b.y), h: mix(a.h, b.h) });
  return { eye: between(view.eye, CHEER_VIEW.eye), target: between(view.target, CHEER_VIEW.target), fov: mix(view.fov, CHEER_VIEW.fov) };
}
