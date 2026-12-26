import type { TFunction } from 'i18next';
import type { ActionType, Contact, Group, Rally, Result } from '@/lib/match';
import { clock, type Format } from '@/lib/format';
import { answer, shownResult } from '@/helpers/contacts';
import { lasted } from '@/helpers/lasted';

/** Seconds of video played before and after a touch, and around a rally. */
export const BEFORE = 2;
export const AFTER = 1.5;
export const PAD = 1;

/** A stretch of video to play. A touch's clip names its action, how it ended, team and player (name
 * or number, when known) only when its playlist mixes them; a rally's clip has its length. */
export interface Clip {
  start: number;
  end: number;
  rally: number;
  time: number;
  type?: ActionType;
  result?: Result;
  team?: Group;
  player?: number;
  name?: string;
  length?: number;
  /** A touch's clip: the touch's index in `contacts`. */
  contact?: number;
}

// The touches sending the ball over, whose clip plays the other team's answer too.
const ANSWERED = new Set(['serve', 'attack', 'relance']);

/** The clips of `contacts`, the match's touches (`every`, by their `i`) giving what follows each: a serve, attack or relance
 * plays to AFTER past the other team's answer (a defence seen whole), and an attack its team's own fault ended shows as an
 * attack alone, not defended. */
export function contactClips(contacts: Contact[], duration: number, every: Contact[]): Clip[] {
  // A touch copied keeps its `i`.
  const at = (c: Contact) => (every[c.i]?.t === c.t ? c.i : -1);
  const shown = (c: Contact) => (at(c) < 0 ? c.result : shownResult(every, at(c)));
  const mixed = (key: 'type' | 'g' | 'person') => new Set(contacts.map((c) => c[key])).size > 1;
  const showResult = new Set(contacts.map(shown)).size > 1;
  const showType = showResult || mixed('type');
  const showTeam = mixed('g');
  const showPlayer = mixed('person');
  return contacts.map((c) => ({
    start: Math.max(0, c.t - BEFORE),
    end: Math.min(duration, ((ANSWERED.has(c.type) && at(c) >= 0 && answer(every, at(c))?.t) || c.t) + AFTER),
    rally: c.rally,
    time: c.t,
    type: showType ? c.type : undefined,
    result: showResult ? shown(c) : undefined,
    team: showTeam ? c.g : undefined,
    player: showPlayer ? (c.player ?? undefined) : undefined,
    name: showPlayer ? (c.name ?? undefined) : undefined,
    contact: c.i,
  }));
}

export function rallyClips(rallies: Rally[], duration: number): Clip[] {
  return rallies.map((r) => ({
    start: Math.max(0, r.start - PAD),
    end: Math.min(duration, r.end + PAD),
    rally: r.i,
    time: r.start,
    length: lasted(r),
  }));
}

/** The rally whose clip holds `time`. */
export function rallyAt<R extends { start: number; end: number }>(rallies: R[], time: number): R | undefined {
  return rallies.find((r) => time >= r.start - PAD && time <= r.end + PAD);
}

// A report outside every rally is about the one ending up to REPORT_AFTER_S before it (a viewer reports just after), else
// the one starting up to REPORT_BEFORE_S after it (review_questions.REPORT_AFTER_S, REPORT_BEFORE_S).
export const REPORT_BEFORE_S = 3;
export const REPORT_AFTER_S = 8;

/** The rally a viewer's report at `time` is about, as the review files it: the one holding it, else the one ending up to
 * REPORT_AFTER_S before or starting up to REPORT_BEFORE_S after, the earlier first; none between them. */
export function rallyReported<R extends { start: number; end: number }>(rallies: R[], time: number): R | undefined {
  return rallies.find((r) => r.start <= time && time <= r.end) ?? rallies.find((r) => r.start - REPORT_BEFORE_S <= time && time <= r.end + REPORT_AFTER_S);
}

/** `time` on the page's video as in the match's own (the review's): on a shorter copy (`timeline.py`) by the rally it falls
 * in or near, its offset in that rally kept within the rally's own times (`real`); the same time elsewhere. */
export function matchTime<R extends { start: number; end: number; real?: [number, number] }>(rallies: R[], time: number): number {
  const rally = rallyReported(rallies, time) ?? rallyNear(rallies, time);
  if (!rally?.real) {
    return time;
  }
  const [start, end] = rally.real;
  return Math.round((start + Math.min(Math.max(time - rally.start, 0), end - start)) * 100) / 100;
}

/** `time`, or just past 0: sent to 0, a video with nothing loaded yet makes no seek, and `seeked` never comes. */
export const seekable = (time: number): number => Math.max(0.01, time);

/** The rally to show at `time` when nothing plays: the one whose clip holds it, else the next one,
 * else the last. */
export function rallyNear<R extends { start: number; end: number }>(rallies: R[], time: number): R | undefined {
  return rallyAt(rallies, time) ?? rallies.find((r) => r.start - PAD > time) ?? rallies[rallies.length - 1];
}

/** What a touch's clip shows: its action, team and player, each only when its playlist mixes them; `name` names a team. */
export const clipTouch = (clip: Clip, t: TFunction, name: (g: Group) => string): (string | 0 | undefined)[] => [
  clip.type && t(clip.result ? `actions.${clip.type}.${clip.result}` : `types.${clip.type}`, { defaultValue: t(`types.${clip.type}`) }),
  clip.team && name(clip.team),
  clip.name ?? (clip.player && t('player', { n: clip.player })),
];

/** What a clip shows, `name` naming a team. */
export function clipLabel(clip: Clip, t: TFunction, f: Format, name: (g: Group) => string): string {
  if (clip.length !== undefined) {
    return [t('rally', { n: clip.rally + 1 }), clock(clip.time), f.secs(clip.length)].join(' · ');
  }
  return [...clipTouch(clip, t, name), t('rallyLower', { n: clip.rally + 1 }), clock(clip.time)].filter(Boolean).join(' · ');
}
