import { useEffect, useMemo, useRef, useState, type RefObject } from 'react';
import { Check, CircleCheck, CircleOff, CircleStop, Flag, Hand, MessageSquareText, PenLine, Play, Plus, RotateCcw, SquarePlus, Star, Trash2, TriangleAlert, Undo2, UserPlus } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import { Button } from '@/components/ui/button';
import { useRunning } from '@/hooks/useRunning';
import { useKeydown } from '@/hooks/useKeydown';
import { useReported } from '@/hooks/useReported';
import { listedAt } from '@/components/Review/helpers/timeline';
import { useFollowList } from '@/components/Review/hooks/useFollowList';
import { useAutosave } from '@/components/Review/hooks/useAutosave';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { Swatch } from '@/components/Swatch';
import { clock } from '@/lib/format';
import { cn } from '@/lib/utils';
import { contacts, GROUPS, groupName, hasTeams, match, rallies, teamColor, teamRing, type Contact, type Group } from '@/lib/match';
import { nearestPlayers, type Edit, type Named, type Question, type ReportChanges, type Timeout, type TimeoutChange, type Was } from '@/lib/review';
import { PlayerSelect } from '@/components/Review/PlayerSelect';
import { RallyComment } from '@/components/Review/RallyComment';
import { ReportRow, autoReport } from '@/components/Review/ReportRow';
import { TimeoutAsk } from '@/components/Review/TimeoutAsk';
import { TimeoutRow } from '@/components/Review/TimeoutRow';
import type { NameOf } from '@/components/Review/helpers/players';
import {
  aboutEnd,
  joinEnd,
  joinStart,
  liveReports,
  changedSince,
  closedEnd,
  cutChanges,
  comingFirstTouch,
  freeFrame,
  goneFrom,
  goneWith,
  LEAD_S,
  NEXT_TOUCH_S,
  nextServer,
  nextTouch,
  offGiven,
  pieceOf,
  rallyAt,
  rallyOf,
  restored,
  runningScores,
  settled,
  sliceOf,
  type Span,
  splitAfter,
  startsRally,
  timeoutsAfter,
  withAdded,
  withSplits,
} from '@/components/Review/helpers/report';
import { problems, warningTimes, type Problem } from '@/components/Review/helpers/checks';
import { labelled, noBall } from '@/helpers/contacts';
import { Tip } from '@/components/Tip';
import { ask, choose } from '@/components/ask';
import { fate, forget, keep, NONE_HELD, readKept, type Held } from '@/components/Review/helpers/kept';
import { SLOW_BEFORE_S } from '@/helpers/slow';
import { did, type Detail } from '@/components/Review/helpers/did';
import { KeyHint } from '@/components/Review/KeyHint';
import { Checkbox } from '@/components/ui/checkbox';
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select';
import { Toggle } from '@/components/ui/toggle';
import { covered, keyName, pressable, typing } from '@/lib/keys';

export const TYPES = ['serve', 'pass', 'set', 'attack', 'relance', 'block', 'dig', 'fault', 'missed'] as const;
/** Outside the fields, a key gives the touch named over the video its action, by its French name's letter. */
export const TYPE_KEYS: Record<string, (typeof TYPES)[number]> = { s: 'serve', r: 'pass', p: 'set', a: 'attack', l: 'relance', c: 'block', d: 'dig', f: 'fault', m: 'missed' };
/** Outside the fields, this key validates the rally on the video, this one adds a touch at its moment. */
export const VALIDATE_KEY = 'v';
export const ADD_KEY = 'n';
export const REMOVE_KEYS = ['delete', 'backspace'];
const KEY_OF = Object.fromEntries(Object.entries(TYPE_KEYS).map(([key, type]) => [type, key.toUpperCase()]));
/** A type's name with its key, for the touch the keys act on. */
export const typeLabel = (t: TFunction, type: string) => (KEY_OF[type] ? t('review.withKey', { label: t(`types.${type}`), key: KEY_OF[type] }) : t(`types.${type}`));
// Between two touches a key moves past, a frame's doubt.
const STEP_PAST_S = 0.04;
export const RESULTS = ['play', 'point', 'error'] as const;
/** A touch's row lights up, and the video's caption names it, as the video slows down at it. */
const TOUCH_LEAD_S = SLOW_BEFORE_S;
// The automatic reports about one touch, by their kind's start: shown under it. A viewer's report is about the touch it
// replayed, the one this close to its moment, in seconds.
const TOUCH_REPORTS = ['auto.record.', 'auto.notOver'];
const REPORTED_S = 0.6;
/** A fault may be put on this many of the team's touches just before it. */
const CAUSE_TOUCHES = 2;
/** The list shows this many rallies before and after the one the video is in, or those the user scrolled to. */
const AROUND_RALLIES = 2;
/** A rally started this close to a serve already has its serve. */
const SERVE_NEAR_S = 1;
/** Played to a rally's end, the video stops there again only once moved back this far. */
const REPLAY_BACK_S = 0.5;
// Played past an unchecked rally's end, the video stops this long after it (never past the next
// rally's start): a rally's end may come before the ball reaches the ground.
const STOP_AFTER_S = 1.5;

/** The touch named over the video: `setPlayer` changes its player, `likely` the players its list offers first. */
/** The touch named over the video, which its editor (a click on it) changes: its action and result, its player. */
export type Caption = {
  team: Group;
  /** The action, then the player. */
  parts: string[];
  key: string;
  type: string;
  result: string;
  player: string;
  likely: string[];
  /** What looks wrong in the touch, as its card says it. */
  warning?: string;
  setType?: (type: string) => void;
  setResult?: (result: string) => void;
  setPlayer?: (player: string) => void;
  /** Its rally's last touch: checks that rally. */
  validate?: { label: string; busy: boolean; disabled: boolean; run: () => void };
};

/** `cause`: the frame of the teammate's touch a fault is put on, 0 for nobody else. */
type Fix = { player?: string; type?: string; result?: string; cause?: number; partner?: string };
/** `join`: the rally and the next one are one, ending at the next one's end. `redo`: to replay,
 * nobody gets the point; false takes back what the page shows. `wrong`: the referee gave the
 * point to the wrong team, `winner` being the one that got it; false likewise. */
type RallyFix = { winner?: Group; play?: false; end?: number; join?: true; redo?: boolean; wrong?: boolean };
/** The team of a player given as "TEAM:IDENTITY". */
const teamOf = (player: string) => Number(player.split(':')[0]) as Group;
const frameOf = (time: number) => Math.round(time * match.fps);
/** A touch added: its team the picked player's, else the touch before's. */
type Added = { frame: number; time: number; team: Group; type: string; result: string; player?: string; cause?: number; partner?: string };
/** The editor's corrections as saved ones give them. */
const fixesOf = (c: Partial<ReportChanges>): Record<number, Fix> => Object.fromEntries((c.touches ?? []).map(({ frame, ...fix }) => [frame, fix]));
const addedOf = (c: Partial<ReportChanges>): Added[] => (c.added ?? []).map((a) => ({ ...a, time: a.frame / match.fps }));
const rallyFixesOf = (c: Partial<ReportChanges>): Record<number, RallyFix> =>
  Object.fromEntries((c.rallies ?? []).map(({ start, end, ...fix }) => [start, { ...fix, ...(end !== undefined ? { end: end / match.fps } : {}) }]));
/** A touch as listed: one of the page's, or one added. */
type Row = {
  frame: number;
  time: number;
  rally: number;
  team: Group;
  type: string;
  result: string;
  player: string;
  cause: number;
  partner: string;
  removed: boolean;
  added: boolean;
  contact?: Contact;
};

/** Where the ball lands (`closedEnd`), in order. */
const landings = contacts
  .filter((c) => c.type === 'floor' || c.type === 'net')
  .map((c) => c.t)
  .sort((a, b) => a - b);

/** A player of `match.people` as "TEAM:IDENTITY", '' for none. */
const playerOf = (person: number | null | undefined) => {
  const p = person == null ? undefined : match.people[person];
  return p && p.number !== null ? `${p.team}:${p.number}` : '';
};

/** The page's touches a player makes, with that player as "TEAM:IDENTITY", and the one its fault is shared with. */
const touches = contacts
  .filter((c) => (TYPES as readonly string[]).includes(c.type) && c.team !== null)
  .map((c) => ({ contact: c, frame: c.f ?? frameOf(c.t), player: playerOf(c.person), partner: playerOf(c.partner) }));
/** The same, by frame, as the corrections say a touch. */
const pageTouches = new Map(touches.map(({ contact: c, frame, player, partner }) => [frame, { type: c.type, result: labelled(c), player, cause: c.cause ?? 0, partner }]));

/** The match's touches beside its video: those of the rallies around where the video stands, the
 * one it plays centred, to correct (player of either team, action, result), remove or add at the
 * video's moment, or start a rally there (one missed, or the second of two taken for one), or delete a
 * rally; under it the winner or to replay, end and joining with the next one of the rally it is in (or just ended). It starts from the corrections saved and not applied yet (`saved`), marked as
 * such; saving sends them all, with the new ones. */
export function ReportEditor({
  reports,
  players,
  nameOf,
  now,
  timeOf,
  isPlaying,
  onPlay,
  onPause,
  onSend,
  onOnward,
  flush,
  green,
  checked,
  restorable,
  onCaption,
  onRallyLabel,
  questions,
  onHandled,
  onWarnings,
  onUnsaved,
  running,
  onHeld,
  onTouches,
  onRallies,
  saved: given,
  comments,
  onComment,
  picks,
  onPick,
  timeouts,
  onTimeout,
  place,
}: {
  /** The moments viewers reported: their touches are flagged. */
  reports: { time: number }[];
  players: Named[];
  nameOf: NameOf;
  /** Where the video stands: its touch's row is highlighted and kept in view. */
  now: number;
  /** Where the video stands, to the frame. */
  timeOf: () => number;
  /** Whether the video plays: played to the end of a rally not checked, it stops there. */
  isPlaying: () => boolean;
  /** Plays the video from a moment. */
  onPlay: (time: number) => void;
  /** Stops the video at a moment. */
  onPause: (time: number) => void;
  /** Saves the corrections, rallies (by their key) checked or unchecked with them: whether it went. */
  onSend: (body: Edit) => Promise<boolean>;
  /** A rally checked where the video stands, by its key: the video goes to the next one. */
  onOnward: (rally: number) => void;
  /** Set to what saves the corrections waiting at once: whether all went. */
  flush: RefObject<(() => Promise<boolean>) | null>;
  /** The rallies checked with no report open nor corrections not saved since, by their key: shown green. */
  green: Set<number>;
  /** The rallies checked, by their key, a report open on them or not. */
  checked: Set<number>;
  /** The rallies an edit unchecked, by their key: as they were when last checked, to put back. */
  restorable: Record<string, Was>;
  /** The report questions left: each a rally's reports, listed under it. */
  questions: Question[];
  /** Marks a rally's reports handled, the corrections as they stand saved with them; `wrong`, a record to confirm said
   * wrong: its reading leaves the page. */
  onHandled: (question: Question, changes: ReportChanges, wrong?: boolean) => Promise<unknown>;
  /** The warnings as they stand: their moments, the rallies they make orange and the rallies joined, by their key. */
  onWarnings?: (found: { times: number[]; warned: number[]; joined: number[] }) => void;
  /** The rallies with corrections not saved yet, by their key. */
  onUnsaved?: (keys: number[]) => void;
  /** A run goes (an apply): the saves wait until it ends (`useAutosave`). */
  running: boolean;
  /** The rallies checked or unchecked while a run went, not saved yet. */
  onHeld?: (held: Held) => void;
  /** The moments of the ball's touches as they stand with the corrections, sorted. */
  onTouches?: (times: number[]) => void;
  /** The rallies as they stand with the corrections, those deleted left out, those joined as one. */
  onRallies?: (rallies: Span[]) => void;
  /** The touch the video is on in its rally, as it stands with the corrections: to show over the video. */
  onCaption?: (caption: Caption | null) => void;
  /** The video's rally, its number and times: the timeline's title. */
  onRallyLabel?: (label: string | null) => void;
  saved: Partial<ReportChanges>;
  /** The owner's notes on the rallies, by their key. */
  comments: Record<number, string>;
  onComment: (rally: number, text: string) => Promise<boolean>;
  /** The touches in the films, by their frame. */
  picks: Set<number>;
  onPick: (frame: number, picked: boolean) => void;
  timeouts: Timeout[];
  onTimeout: (change: TimeoutChange) => Promise<unknown>;
  /** Where the list stands and when the user last scrolled it: the editor starts again on coming back to the tab. */
  place: RefObject<{ top: number; scrolled: number }>;
}) {
  const { t } = useTranslation();
  // A touch added and saved that the page now holds is listed once.
  const saved = useMemo(() => settled(given, pageTouches), [given]);
  // The corrections a reload, a closed window or the server stopping left unsaved: taken back, saved with the next save.
  const [left] = useState(() => readKept(match.name));
  const [start] = useState(() => (left && fate(left, given) === 'restore' ? settled(left.changes, pageTouches) : saved));
  const [fixes, setFixes] = useState(() => fixesOf(start));
  const [added, setAdded] = useState(() => addedOf(start));
  // The rallies started by the review, by their start frame.
  const [splits, setSplits] = useState<number[]>(() => start.splits ?? []);
  // The players nearest the ball at each touch added, nearest first (`nearestPlayers`), by its frame.
  const [near, setNear] = useState<Record<number, string[]>>({});
  // The faults whose second player is being picked, by frame.
  const [sharing, setSharing] = useState<number[]>([]);
  // By the rally's key: a rally started before one keeps its index from moving its fixes.
  const [rallyFixes, setRallyFixes] = useState(() => rallyFixesOf(start));
  /** The corrections as `c` gives them, all of them. */
  const load = (c: Partial<ReportChanges>) => {
    setFixes(fixesOf(c));
    setAdded(addedOf(c));
    setSplits(c.splits ?? []);
    setRallyFixes(rallyFixesOf(c));
  };
  // The touches and rallies the saved corrections change.
  const savedFrames = new Set([...(saved.touches ?? []), ...(saved.added ?? [])].map((x) => x.frame));
  const savedStarts = new Set([...(saved.rallies ?? []).map((r) => r.start), ...(saved.splits ?? [])]);

  // The rallies as they will be: those the review started, each starting at a serve added before it.
  const split = withSplits(rallies, splits, match.fps);
  const shown = withAdded(split, added);
  /** What the answers name a rally by. */
  const keyOf = (k: number) => shown[k].key;
  const fixOf = (k: number): RallyFix | undefined => (shown[k] ? rallyFixes[shown[k].key] : undefined);
  const joins = (k: number) => !!fixOf(k)?.join && k + 1 < shown.length;
  const toReplay = (k: number) => fixOf(k)?.redo ?? shown[k]?.redo ?? false;
  const calledWrong = (k: number) => fixOf(k)?.wrong ?? shown[k]?.wrongCall ?? false;

  // A change back to the touch's own value is no change.
  const edit = (row: Row, change: Fix) =>
    setFixes((all) => {
      const c = row.contact!;
      const next: Fix = { ...all[row.frame], ...change };
      const mine = touches.find((x) => x.frame === row.frame);
      const own: Fix = { player: mine?.player || undefined, type: c.type, result: labelled(c), cause: c.cause ?? 0, partner: mine?.partner || 'none' };
      for (const k of ['player', 'type', 'result', 'cause', 'partner'] as const) {
        if (next[k] === undefined || next[k] === own[k]) {
          delete next[k];
        }
      }
      const out = { ...all };
      delete out[row.frame];
      return Object.keys(next).length ? { ...out, [row.frame]: next } : out;
    });
  const editAdded = (frame: number, change: Partial<Added>) => setAdded((all) => all.map((a) => (a.frame === frame ? { ...a, ...change } : a)));
  const editRally = (k: number, change: RallyFix) =>
    setRallyFixes((all) => {
      const key = keyOf(k);
      const next: RallyFix = { ...all[key], ...change };
      // Joined, the rally's winner is the next one's.
      // Marked as the referee's error, the winner is said: no last touch gives it.
      if (!(next.wrong ?? shown[k].wrongCall) && next.winner === (next.join ? shown[joinEnd(k + 1, joins)]?.winner : shown[k].winner)) {
        delete next.winner;
      }
      if (next.redo === !!shown[k].redo) {
        delete next.redo;
      }
      if (next.wrong === !!shown[k].wrongCall) {
        delete next.wrong;
      }
      for (const key of ['winner', 'play', 'end', 'join', 'redo', 'wrong'] as const) {
        if (next[key] === undefined) {
          delete next[key];
        }
      }
      const out = { ...all };
      delete out[key];
      return Object.keys(next).length ? { ...out, [key]: next } : out;
    });

  // A touch's action or result changed.
  const changeRow = (row: Row, said: Fix) => {
    // A touch no longer a fault is put on nobody, nor shared.
    const c: Fix = said.result && said.result !== 'error' ? { ...said, cause: 0, partner: 'none' } : said;
    // A point or a fault said on a touch ends the rally: it is no longer to replay.
    const owner = joinStart(row.rally, joins);
    if (c.result && c.result !== 'play' && toReplay(owner)) {
      editRally(owner, { redo: false });
    }
    if (row.added) {
      editAdded(row.frame, c);
    } else {
      edit(row, c);
    }
  };
  // Each fix the owner makes, by the rally it is in, with its touch and what it changed (`did`, the owner's time).
  const fixed = (what: string, k: number, detail?: Detail) => {
    did.fix(what, shown[k]?.key, detail);
    // A rally checked during a run and fixed since is to check again.
    if (shown[k]) {
      release(shown[k].key);
    }
  };
  // A playing fault is always one, its player's.
  const setType = (row: Row, type: string) => {
    fixed('type', row.rally, { frame: row.frame, was: row.type, to: type });
    changeRow(row, { type, ...(noBall({ type }) ? { result: 'error', cause: 0 } : {}) });
  };
  // A touch added takes its player's team.
  const setPlayer = (row: Row, who: string) => {
    fixed('player', row.rally, { frame: row.frame, was: row.player, to: who });
    return row.added ? editAdded(row.frame, { player: who, team: teamOf(who) }) : changeRow(row, { player: who });
  };
  // A touch's result or the touch its fault came from.
  const setResult = (row: Row, said: Fix) => {
    fixed(said.cause !== undefined ? 'cause' : 'result', row.rally, { frame: row.frame, ...(said.result ? { was: row.result, to: said.result } : {}) });
    changeRow(row, said);
  };
  // A fault shared with a second player of its team, '' for no one.
  const setPartner = (row: Row, who: string) => {
    fixed('partner', row.rally);
    setSharing((all) => all.filter((f) => f !== row.frame));
    return row.added ? editAdded(row.frame, { partner: who || 'none' }) : edit(row, { partner: who || 'none' });
  };

  // The rally the video is in, or just ended, and those listed: around it, or those the user scrolled to (`scrolledTo`)
  // until the list follows the video again.
  const here = rallyAt(shown, now);
  const [scrolledTo, setScrolledTo] = useState<{ first: number; last: number }>();
  const first = scrolledTo?.first ?? Math.max(0, here - AROUND_RALLIES);
  const last = Math.min(shown.length - 1, scrolledTo?.last ?? here + AROUND_RALLIES);
  // A player the list cannot offer is no one: the field and the video's caption show the same.
  const offered = new Set(players.map((p) => `${p.team}:${p.identity}`));
  const listed = (player: string) => (offered.has(player) ? player : '');
  // Every touch, to check every rally; those of the rallies around listed.
  const allRows: Row[] = [
    ...touches.map(({ contact: c, frame, player, partner }) => {
      const fix = fixes[frame] ?? {};
      return {
        frame,
        time: c.t,
        rally: pieceOf(split, c.rally, c.t),
        team: fix.player && fix.player !== 'none' ? teamOf(fix.player) : (c.team as Group),
        type: fix.type ?? c.type,
        result: fix.result ?? labelled(c),
        player: fix.player === 'none' ? '' : listed(fix.player ?? player),
        cause: fix.cause ?? c.cause ?? 0,
        partner: listed(fix.partner === 'none' ? '' : (fix.partner ?? partner)),
        removed: fix.player === 'none',
        added: false,
        contact: c,
      };
    }),
    ...added.map((a) => ({ ...a, rally: rallyOf(shown, a.time, a.type), player: listed(a.player ?? ''), cause: a.cause ?? 0, partner: listed(a.partner ?? ''), removed: false, added: true })),
  ].sort((a, b) => a.time - b.time);
  const rows = allRows.filter((row) => (row.rally >= first && row.rally <= last) || Math.abs(row.rally - here) <= AROUND_RALLIES);
  // The touches kept, by rally.
  const kept = new Map<number, Row[]>();
  for (const row of allRows) {
    if (!row.removed) {
      kept.set(row.rally, [...(kept.get(row.rally) ?? []), row]);
    }
  }
  // The players with touches in each set, most first: those likely on court, offered first for a touch of their set,
  // its team's before the other's.
  const inSet = new Map<number, Map<string, number>>();
  for (const row of allRows) {
    const set = shown[row.rally]?.set;
    if (!row.removed && row.player && set !== undefined) {
      const counts = inSet.get(set) ?? new Map<string, number>();
      counts.set(row.player, (counts.get(row.player) ?? 0) + 1);
      inSet.set(set, counts);
    }
  }
  // A touch added lists first its team's players nearest the ball.
  const likelyFor = (row: Row): string[] => [
    ...new Set([
      ...(near[row.frame] ?? []).filter((player) => teamOf(player) === row.team),
      ...[...(inSet.get(shown[row.rally]?.set ?? -1) ?? new Map<string, number>())]
        .sort(([a, x], [b, y]) => Number(teamOf(b) === row.team) - Number(teamOf(a) === row.team) || y - x)
        .map(([player]) => player),
    ]),
  ];
  /** Where a rally starts: at its first touch kept (its serve), never before the one before ends, as the apply puts it
   * (`web.started`): removing its first touches moves it. */
  const startOf = (k: number) => Math.max(kept.get(k)?.[0]?.time ?? shown[k].start, shown[k - 1]?.end ?? 0);
  /** A rally's touches kept, those of the rallies joined after it too. */
  const mineOf = (k: number): Row[] => [...(kept.get(k) ?? []), ...(joins(k) ? mineOf(k + 1) : [])];
  /** Where a rally ends, as corrected; checked, with its last action (`closedEnd`, as the apply puts it: `web.closed`). */
  const endOfRally = (k: number) => {
    const end = fixOf(k)?.end ?? shown[k].end;
    const w = joinStart(k, joins);
    const actions = mineOf(w).filter((row) => row.type !== 'floor' && row.type !== 'net');
    return (checked.has(keyOf(w)) || checked.has(keyOf(k))) && joinEnd(k, joins) === k ? closedEnd(end, actions.at(-1), landings) : end;
  };

  const changes: ReportChanges = {
    touches: Object.entries(fixes).map(([frame, c]) => ({ frame: Number(frame), ...c })),
    ...(added.length
      ? {
          added: added.map(({ frame, team, type, result, player, cause, partner }) => ({
            frame,
            team,
            type,
            result,
            ...(player ? { player } : {}),
            ...(cause ? { cause } : {}),
            ...(partner && partner !== 'none' && result === 'error' ? { partner } : {}),
          })),
        }
      : {}),
    ...(Object.keys(rallyFixes).length ? { rallies: Object.entries(rallyFixes).map(([key, f]) => ({ start: Number(key), ...f, ...(f.end !== undefined ? { end: frameOf(f.end) } : {}) })) } : {}),
    ...(splits.length ? { splits } : {}),
  };
  /** The rallies `c` changes from the corrections `from`, by their key: a rally started or taken back, the one it ends too. */
  const changedIn = (c: ReportChanges, from: Partial<ReportChanges>) => {
    const since = changedSince(c, from);
    const before = new Set(from.splits ?? []);
    const cut = (c.splits ?? []).filter((f) => !before.has(f)).concat([...before].filter((f) => !c.splits?.includes(f)));
    // The rally before a cut, when the cut changes it.
    const beforeCut = (f: number) => {
      const k = rallyAt(shown, (f - 1) / match.fps);
      const piece = shown.findIndex((r) => r.key === f);
      const frames = [...(kept.get(k) ?? []), ...(piece >= 0 ? (kept.get(piece) ?? []) : [])].map((row) => row.frame);
      const key = shown[k]?.key;
      return cutChanges(f, c.rallies?.find((r) => r.start === key)?.end, frames, Math.round(LEAD_S * match.fps)) ? key : undefined;
    };
    // A touch gone: the rally it was in, unless it went with it.
    const then = withAdded(withSplits(rallies, from.splits ?? [], match.fps), addedOf(from));
    const still = shown.map((r) => r.key);
    const at = (frame: number) => {
      const row = allRows.find((r) => r.frame === frame);
      return row ? shown[row.rally]?.key : goneFrom(then, from.added?.find((a) => a.frame === frame)?.type, frame / match.fps, still);
    };
    const keys = [...since.starts, ...cut.map(beforeCut), ...since.frames.map(at)];
    return new Set(keys.filter((k): k is number => k !== undefined));
  };
  // The rallies with corrections not saved yet: one checked is unchecked by its save.
  const unsaved = changedIn(changes, saved);
  useReported([...unsaved], onUnsaved);
  /** The corrections of rally `key` in `from`, on the frames it covers with them (from just before its start, `LEAD_S`, to
   * just before the next one's); null for a rally they do not make. */
  const wasOf = (key: number, from: Partial<ReportChanges>): Was | null => {
    const then = withAdded(withSplits(rallies, from.splits ?? [], match.fps), addedOf(from));
    const k = then.findIndex((r) => r.key === key);
    if (k < 0) {
      return null;
    }
    return sliceOf(from, key, k > 0 ? frameOf(then[k].start - LEAD_S) : 0, then[k + 1] ? frameOf(then[k + 1].start - LEAD_S) : Number.MAX_SAFE_INTEGER);
  };
  const { send, autosave, held, setHeld, release } = useAutosave({
    changes,
    saved,
    checked,
    here,
    flush,
    onSend,
    changedIn,
    wasOf,
    running,
    heldAtStart: left && fate(left, given) !== 'ask' ? (left.held ?? NONE_HELD) : NONE_HELD,
  });
  const waiting = held.checked.length > 0 || held.unchecked.length > 0;
  useEffect(() => onHeld?.(held), [JSON.stringify(held)]);
  // Kept in the browser until saved; those kept from before asked about when the saved ones changed since (another window).
  const keeping = useRef(false);
  const changesText = JSON.stringify(changes);
  useEffect(() => {
    if (unsaved.size || waiting) {
      keep(match.name, changes, given, held);
      keeping.current = true;
    } else if (keeping.current) {
      forget(match.name);
      keeping.current = false;
    }
  }, [changesText, given, JSON.stringify(held)]);
  useEffect(() => {
    if (!left) {
      return;
    }
    const was = fate(left, given);
    // Taken back with nothing to save (all of it in the page since): no longer kept.
    if ((was === 'saved' || (was === 'restore' && !unsaved.size)) && !waiting) {
      forget(match.name);
    } else if (was === 'ask') {
      void choose({ title: t('review.keptTitle'), text: t('review.keptText'), confirm: t('review.keptRestore'), other: t('review.keptDrop') }).then((yes) => {
        if (yes) {
          load(settled(left.changes, pageTouches));
          setHeld(left.held ?? NONE_HELD);
        } else if (yes === false) {
          forget(match.name);
        }
      });
    }
  }, []);
  /** Whether the rally `key` is checked as it shows: an edit not saved yet unchecks it; a check held during a run counts. */
  const isChecked = (key: number) => !held.unchecked.includes(key) && (held.checked.includes(key) || (checked.has(key) && !unsaved.has(key)));

  useReported(
    allRows.filter((row) => !row.removed && !noBall(row)).map((row) => row.time),
    onTouches,
  );

  // The touch the video is on: the last one started, highlighted until 3 s after it; a removed one
  // gives way to the touch still there.
  const started = rows.filter((row) => !row.removed && row.time - TOUCH_LEAD_S <= now).at(-1);
  const playing = started && now - started.time < 3 ? started.frame : undefined;
  // The touches a viewer reported from (the moment replayed then).
  const reported = new Set(rows.filter((row) => reports.some((r) => Math.abs(r.time - row.time) <= REPORTED_S)).map((row) => row.frame));
  const canAdd = rallies.length > 0;
  const add = () => {
    const frame = freeFrame([...contacts.map((c) => c.f ?? frameOf(c.t)), ...added.map((a) => a.frame)], frameOf(timeOf()));
    const time = frame / match.fps;
    // What follows the touch before it in its rally; with none, a serve by the last rally's winner.
    const before = rows.filter((row) => !row.removed && row.time <= time).at(-1);
    const follows = before && before.rally === rallyAt(shown, time) && time - before.time < NEXT_TOUCH_S;
    const guess = nextTouch(follows ? before : undefined, (before && winnerOf(before.rally)) ?? before?.team ?? GROUPS[0], before ? time - before.time : Infinity);
    // A serve far before the next rally: a rally the pipeline missed, started here.
    if (guess.type === 'serve' && startsRally(shown, time)) {
      startHere();
      return;
    }
    // The type guessed: a later type fix on this frame says what it was.
    fixed('add', rallyAt(shown, time), { frame, was: guess.type });
    // The ball played on after a point or a fault: that touch was in play (a playing fault stays one), the touch added
    // the fault ending the rally (a dig or a block after a winning attack).
    const ended = follows && before.result !== 'play' && !noBall(before);
    if (ended) {
      changeRow(before, { result: 'play' });
    }
    setAdded((all) => [...all, { frame, time, ...guess, result: ended ? 'error' : 'play', player: guess.type === 'serve' ? serverOf(guess.team, time) : undefined }]);
    guessPlayer(frame, guess.type);
    showAdded(frame);
    onPause(time);
  };
  // A serve's player: as the serves before it in the set say (`nextServer`).
  const serverOf = (team: Group, time: number) => {
    const set = shown[rallyAt(shown, time)]?.set;
    const serves = allRows.filter((row) => !row.removed && row.type === 'serve' && row.player && row.time < time && shown[row.rally]?.set === set);
    return nextServer(serves, team) || undefined;
  };
  // The players nearest the ball where a touch is added; the nearest of its team made it, unless one was picked meanwhile.
  const guessPlayer = (frame: number, type: string) =>
    void nearestPlayers(frame, type)
      .then((found) => {
        setNear((all) => ({ ...all, [frame]: found }));
        setAdded((all) =>
          all.map((a) => {
            const pick = found.find((player) => teamOf(player) === a.team);
            return a.frame === frame && a.player === undefined && pick && offered.has(pick) ? { ...a, player: pick } : a;
          }),
        );
      })
      // No guess leaves the field to fill, as without one.
      .catch(() => undefined);
  // A rally's last touch removed, the touch now last ends it as it ended: a point if its team won it, else a fault
  // (a touch in play said none: the rally's winner given).
  const remove = (row: Row) => {
    fixed('remove', row.rally, { frame: row.frame, was: row.type });
    const k = joinStart(row.rally, joins);
    const mine = mineOf(k);
    const won = winnerOf(k);
    const before = mine.at(-2);
    if (mine.at(-1) === row && won !== null && !calledWrong(k) && before && before.result === 'play' && !noBall(before)) {
      changeRow(before, { result: before.team === won ? 'point' : 'error' });
    }
    if (row.added) {
      setAdded((all) => all.filter((a) => a.frame !== row.frame));
    } else {
      edit(row, { player: 'none' });
    }
  };
  // Put back as its rally's last touch ending it, the touch before it is in play again, as when it was removed.
  const restore = (row: Row) => {
    fixed('restore', row.rally);
    const k = joinStart(row.rally, joins);
    const last = mineOf(k).at(-1);
    if (last && last.time < row.time && row.result !== 'play' && last.result !== 'play' && !noBall(last) && !calledWrong(k)) {
      changeRow(last, { result: 'play' });
    }
    edit(row, { player: undefined });
  };
  // A rally started where one already starts is that one. A new one comes with its serve (unless one is there), by
  // the last rally's winner.
  const startHere = () => {
    const frame = freeFrame([...contacts.map((c) => c.f ?? frameOf(c.t)), ...added.map((a) => a.frame)], frameOf(timeOf()));
    const time = frame / match.fps;
    fixed('start', rallyAt(shown, time));
    if (!shown.some((r) => r.key === frame || frameOf(r.start) === frame)) {
      setSplits((all) => [...all, frame]);
      if (!allRows.some((row) => !row.removed && row.type === 'serve' && Math.abs(row.time - time) < SERVE_NEAR_S)) {
        const team = serverAt(time);
        setAdded((all) => [...all, { frame, time, type: 'serve', team, result: 'play', player: serverOf(team, time) }]);
        guessPlayer(frame, 'serve');
        showAdded(frame);
      }
    }
    onPause(time);
  };
  // Who serves a rally started at `time`: the winner of the one before, else of the touches before it in the rally it
  // splits, as their last result says.
  const serverAt = (time: number): Group => {
    const k = shown.findLastIndex((r) => r.start < time);
    if (k < 0) {
      return GROUPS[0];
    }
    const last = (kept.get(k) ?? []).filter((row) => row.time < time && !noBall(row)).at(-1);
    const said = time > shown[k].end ? null : last?.result === 'point' ? last.team : last?.result === 'error' ? ((3 - last.team) as Group) : null;
    return said ?? winnerOf(joinStart(k, joins)) ?? GROUPS[0];
  };

  // The rally's touches after its new end go to a new rally, started at the first of them.
  const endHere = () => {
    fixed('end', here);
    const at = Math.round(timeOf() * 100) / 100;
    editRally(here, { end: at });
    const frame = splitAfter(
      (kept.get(here) ?? []).map((row) => row.time),
      at,
      match.fps,
    );
    if (frame !== undefined && !shown.some((r) => r.key === frame)) {
      setSplits((all) => [...all, frame]);
    }
  };

  const inHere = started && started.rally === here ? started : undefined;
  const who = (player: string) => {
    const [team, n] = player.split(':').map(Number);
    return player ? (nameOf(team as Group, n) ?? t('player', { n })) : t('players.rest');
  };
  const coming = comingFirstTouch(
    allRows.filter((row) => !row.removed),
    shown,
    now,
    TOUCH_LEAD_S,
  );
  useEffect(() => () => onCaption?.(null), []);
  const isCurrent = (o: Timeout) => o.start / match.fps <= now && now < o.end / match.fps;
  const inTimeout = timeouts.find(isCurrent);
  // A serve can light up just before its rally starts: the list goes straight to it.
  const followed = started && started.rally >= here ? started : undefined;
  const current = inTimeout ? `o${inTimeout.start}` : followed ? `t${followed.frame}` : `r${here}`;
  // The list follows the video, its touch (else its rally) centred, except while a field in it is
  // being filled or shortly after the user scrolled it.
  const { list, setEditing, rail, centre, away } = useFollowList(place, current, first, now);
  const onScrolled = () => {
    const box = list.current;
    if (!box || !away()) {
      return;
    }
    // Its scroll goes on: the list does not follow the video meanwhile.
    place.current.scrolled = Date.now();
    const groups = [...box.querySelectorAll<HTMLElement>('[data-rally]')].map((e) => ({ k: Number(e.dataset.rally), top: e.offsetTop, bottom: e.offsetTop + e.offsetHeight }));
    const next = listedAt(groups, box.scrollTop, box.scrollTop + box.clientHeight, shown.length);
    if (next) {
      setScrolledTo(next);
    }
  };
  useEffect(() => {
    if (!away()) {
      setScrolledTo(undefined);
    }
  }, [current]);
  // A touch brought in view: one just added, or with `focus` the one whose player is asked, its field ready to type in.
  const [fresh, setFresh] = useState<{ key: string; focus?: boolean }>();
  useEffect(() => {
    const item = fresh && centre(fresh.key);
    if (fresh?.focus) {
      item?.querySelector('input')?.focus({ preventScroll: true });
    }
  }, [fresh]);
  // A touch added keeps the keys (the owner, 12 Dec): no field focused, nor the button that added it, which Enter would press again.
  const showAdded = (frame: number) => {
    setScrolledTo(undefined);
    (document.activeElement as HTMLElement | null)?.blur();
    setFresh({ key: `t${frame}` });
  };

  const rally = shown[here];
  const fix = fixOf(here) ?? {};
  const end = fix.end ?? rally?.end;
  const endOf = (k: number) => clock(endOfRally(k));
  const rallyLabel = (k: number) =>
    (joins(k)
      ? t('review.reportRallyJoined', { n: k + 1, m: k + 2, from: clock(startOf(k)), to: endOf(joinEnd(k, joins)) })
      : t(joins(k - 1) ? 'review.reportRallyJoinedTo' : 'review.reportRally', { n: k + 1, m: k, from: clock(startOf(k)), to: endOf(k) })) +
    (splits.includes(shown[k].key) ? ` · ${t('review.reportRallyNew')}` : '') +
    (toReplay(k) ? ` · ${t('review.reportRedo')}` : '') +
    (calledWrong(k) ? ` · ${t('review.reportWrongCall')}` : '');
  const hereLabel = rally ? rallyLabel(here) : null;
  useEffect(() => onRallyLabel?.(hereLabel), [hereLabel]);
  useEffect(() => () => onRallyLabel?.(null), []);
  // Joined only to the next rally of its set.
  const canJoin = shown[here + 1]?.set === rally?.set;

  // What looks wrong in each rally shown, as it stands with the corrections: a rally joined to the
  // next one is checked with its touches, one said no play not at all.
  // A rally's winner: the one set, else the one its last touch's result says, else the page's.
  const lastOf = (k: number) => mineOf(k).at(-1);
  const winnerOf = (k: number): Group | null => {
    if (toReplay(k)) {
      return null;
    }
    if (calledWrong(k)) {
      return fixOf(k)?.winner ?? shown[joinEnd(k, joins)]?.winner ?? null;
    }
    // As on the page: the last touch says it, a point for its team or a fault for the other's; one
    // in play, or none, leaves the winner given.
    const last = lastOf(k);
    const said = last?.result === 'point' ? last.team : last?.result === 'error' ? ((3 - last.team) as Group) : undefined;
    return said ?? fixOf(k)?.winner ?? shown[joinEnd(k, joins)]?.winner ?? null;
  };
  const setLastResult = (k: number, result: string) => {
    const last = lastOf(k);
    if (last?.added) {
      editAdded(last.frame, { result });
    } else if (last) {
      edit(last, { result });
    }
  };
  // A winner picked makes the rally's last touch a point for them or a fault of the other team.
  const pickWinner = (k: number, w: Group) => {
    fixed('winner', k);
    const last = lastOf(k);
    if (last) {
      setLastResult(k, last.team === w ? 'point' : 'error');
    }
    editRally(k, { winner: w, redo: false, wrong: false });
  };
  // To replay: nobody gets the point, its last touch stays in play.
  const pickReplay = (k: number) => {
    fixed('replay', k);
    setLastResult(k, 'play');
    editRally(k, { winner: undefined, redo: true, wrong: false });
  };
  // The referee's error: the winner stays the team that got the point, the last touch says what
  // really happened (the other team won it); taken back, it says the winner won it.
  const markWrongCall = (k: number, on: boolean) => {
    fixed('wrongCall', k);
    const w = winnerOf(k);
    const last = lastOf(k);
    if (w === null) {
      return;
    }
    if (last) {
      setLastResult(k, (last.team === w) === on ? 'error' : 'point');
    }
    editRally(k, { winner: w, wrong: on });
  };
  // How the rally ends is said on the first of those joined.
  const whole = joinStart(here, joins);
  const winner = rally ? winnerOf(whole) : null;
  const isEmpty = (k: number) => !mineOf(k).length && !joins(k) && !joins(k - 1);
  const isDeleted = (k: number) => fixOf(k)?.play === false;
  // Joined, rallies are deleted once taken apart.
  const deletable = (k: number) => !joins(k) && !joins(k - 1);
  // A touchless rally whose end was said explains a point: it is validated, not deleted at once.
  const canDelete = (k: number) => isEmpty(k) && fixOf(k)?.play !== false && fixOf(k)?.winner === undefined && !toReplay(k) && !calledWrong(k);
  const otherRallies = (key: number) => (changes.rallies ?? []).filter((r) => r.start !== key);
  // The rally whose change is being saved: its button shows a loader, the others wait.
  const [saving, run] = useRunning();
  const busyOn = (k: number) => saving === String(keyOf(k));
  /** Corrections changed by an action and saved with it, a rally checked or unchecked: shown at once. */
  const apply = (c: ReportChanges, rally: Edit) => {
    load(c);
    return send({ changes: c, ...rally });
  };
  // A rally the review started goes away; one of the page's is said no play.
  const deleteRally = async (k: number) => {
    fixed('noPlay', k);
    const key = keyOf(k);
    if (splits.includes(key)) {
      // The serve it came with (all its touches, when it was made of them) goes with it.
      const gone = new Set(goneWith(kept.get(k) ?? [], key));
      const left = changes.added?.filter((a) => !gone.has(a.frame)) ?? [];
      return apply({ ...changes, added: left, splits: splits.filter((f) => f !== key), rallies: otherRallies(key) }, { unchecked: [key] });
    }
    if ((await apply({ ...changes, rallies: [...otherRallies(key), { ...changes.rallies?.find((r) => r.start === key), start: key, play: false }] }, { checked: [key] })) && k === here) {
      onOnward(key);
    }
  };
  const restoreRally = (k: number) => {
    fixed('restoreRally', k);
    const key = keyOf(k);
    const { play: _, ...rest } = changes.rallies?.find((r) => r.start === key) ?? { start: key };
    return apply({ ...changes, rallies: [...otherRallies(key), ...(Object.keys(rest).length > 1 ? [rest] : [])] }, { unchecked: [key] });
  };
  // A rally an edit unchecked, back as it was when last checked, and checked again.
  const putBack = (k: number) => {
    fixed('putBack', k);
    const key = keyOf(k);
    return apply(restored(changes, key, restorable[String(key)]), { checked: [key] });
  };
  const canPutBack = (k: number) => !!restorable[String(keyOf(k))] && !checked.has(keyOf(k)) && !isDeleted(k);
  // `validated`: as it would stand checked.
  const problemsAt = (k: number, validated: boolean) => {
    // After the referee's error the serve may follow what really happened or the point given: no check.
    const before = joinStart(k - 1, joins);
    const previous = k > 0 && shown[k - 1].set === shown[k].set && fixOf(before)?.play !== false && !calledWrong(before) ? winnerOf(before) : null;
    return problems(mineOf(k), winnerOf(k), previous, hasTeams && !toReplay(k), validated);
  };
  const found = new Map<number, ReturnType<typeof problems>>();
  for (let k = 0; k < shown.length; k++) {
    if (fixOf(k)?.play === false || joins(k - 1)) {
      continue;
    }
    const f = problemsAt(k, isChecked(keyOf(k)));
    found.set(k, f);
  }
  const problemsOf = (row: Row): Problem[] => {
    const k = joinStart(row.rally, joins);
    const mine = mineOf(k);
    return row.removed ? [] : (found.get(k)?.touch.get(mine.indexOf(row)) ?? []);
  };
  const describe = (list: Problem[]) => list.map((p) => t(`feedback.kinds.auto.${p}`)).join(' · ');
  const rallyProblems = (k: number) => {
    const f = found.get(k);
    return f ? [...f.rally, ...[...f.touch.values()].flat()] : [];
  };
  // The same said: each touch's warnings with its moment, to find it in the list.
  const rallyNote = (k: number) => {
    const f = found.get(k);
    const mine = mineOf(k);
    const touches = [...(f?.touch ?? [])].sort(([a], [b]) => a - b).map(([n, list]) => `${describe(list)} (${clock(mine[n]?.time ?? 0)})`);
    return [...(f?.rally.length ? [describe([...new Set(f.rally)])] : []), ...touches].join(' · ');
  };
  // The score after each rally as it stands with the corrections, the rallies out of view with
  // their winner set or the page's; a set ending off the final score given is flagged.
  const scores = hasTeams ? runningScores(shown.map((r, k) => ({ set: r.set, winner: winnerOf(k), skip: fixOf(k)?.play === false || joins(k - 1) }))) : [];
  const off = offGiven(
    shown.map((r) => r.set),
    scores,
    match.scores,
  );
  // A warning outweighs the check: the rally needs another look.
  const warnedAt = (k: number) => rallyProblems(k).length > 0 || off.has(k);
  const warningsAt = shown.map((_, k) => warningTimes(found.get(k), mineOf(k), startOf(k), endOfRally(joinEnd(k, joins)), off.has(k)));
  const joinedKeys = shown.flatMap((r, k) => (joins(k) || joins(k - 1) ? [r.key] : []));
  useReported(
    {
      times: warningsAt.flat(),
      warned: shown.flatMap((r, k) => (warningsAt[joinStart(k, joins)].length ? [r.key] : [])),
      joined: joinedKeys,
    },
    onWarnings,
  );
  // The timeout nobody took after the rally just checked: asked about before the video goes on from `rally`, if it does.
  const [asked, setAsked] = useState<{ timeout: Timeout; rally?: number } | null>(null);
  // A set's last rally: the video stops after it, and nothing plays on from it by itself.
  const setEnds = (k: number) => shown[k + 1]?.set !== shown[k].set;
  // What still warns once a rally is checked (a doubt no longer does): asked about before checking it.
  const validate = async (k: number) => {
    const w = joinStart(k, joins);
    const f = problemsAt(w, true);
    const left = [...new Set([...f.rally, ...[...f.touch.values()].flat()])];
    const text = [...left.map((p) => t(`feedback.kinds.auto.${p}`)), ...(off.has(w) ? [t('feedback.kinds.auto.scoreOff')] : [])].join(' · ');
    if (text && !(await ask({ title: t('review.validateWarned', { n: k + 1 }), text, confirm: t('review.validateAnyway') }))) {
      return;
    }
    fixed('check', k);
    if ((await run(String(keyOf(k)), () => send({ changes, checked: [keyOf(k)] }))) && k === here) {
      const last = joinEnd(k, joins);
      const rally = setEnds(last) ? undefined : keyOf(k);
      const untaken = timeoutsAfter(shown, timeouts, last, match.fps).find((o) => !o.team);
      if (untaken) {
        onPause(timeOf());
        setAsked({ timeout: untaken, rally });
      } else if (rally === undefined) {
        onPause(timeOf());
      } else {
        onOnward(rally);
      }
    }
  };
  const answerTimeout = async (key: string, change: TimeoutChange) => {
    const { rally } = asked!;
    const saved = await run(key, () => onTimeout(change));
    setAsked(null);
    if (saved && rally !== undefined) {
      onOnward(rally);
    }
  };
  // Whether the rally's header offers "Valider".
  const validatable = (k: number) => !isDeleted(k) && !isChecked(keyOf(k)) && !canDelete(k);
  // A rally to validate keeps its last touch named, its "Valider" with it, until the next rally's first touch: the video
  // stops after its end, past the automatic zoom's hold.
  const ending = inHere && !inHere.removed && lastOf(joinStart(inHere.rally, joins)) === inHere && validatable(inHere.rally);
  const named = coming && !joins(coming.rally - 1) && !ending ? coming : inHere;
  // The action, then the player: a click on either opens its field.
  const parts = named && (named.removed ? [t(`types.${named.type}`), t('review.reportRemoved')] : [t(`actions.${named.type}.${named.result}`), who(named.player)]);
  const caption = parts && parts.join(' · ');
  // The video's caption on its rally's last touch offers "Valider", as the button under the video does.
  const closing = named && !named.removed && lastOf(joinStart(named.rally, joins)) === named && validatable(named.rally) ? named.rally : null;
  const validateRef = useRef(validate);
  validateRef.current = validate;
  useEffect(() => {
    onCaption?.(
      named && caption
        ? {
            team: named.team,
            parts: parts!,
            key: `t${named.frame}`,
            type: named.type,
            result: named.result,
            player: named.player,
            likely: likelyFor(named),
            warning: describe(problemsOf(named)) || undefined,
            setType: named.removed ? undefined : (type) => setType(named, type),
            setResult: named.removed ? undefined : (result) => setResult(named, { result }),
            setPlayer: named.removed ? undefined : (who) => setPlayer(named, who),
            validate:
              closing === null ? undefined : { label: t('review.validateRally', { n: closing + 1 }), busy: busyOn(closing), disabled: saving !== null, run: () => void validateRef.current(closing) },
          }
        : null,
    );
  }, [caption, named?.team, named?.frame, named?.type, named?.result, named?.player, named && likelyFor(named).join(), named && describe(problemsOf(named)), closing, saving]);
  useKeydown((event) => {
    // A key held acts once: no touch added per repeat, no rally validated unseen.
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || event.repeat || typing(event.target) || covered()) {
      return;
    }
    const key = keyName(event);
    const type = TYPE_KEYS[key];
    if (type && named && !named.removed) {
      event.preventDefault();
      setType(named, type);
    } else if (key === VALIDATE_KEY && shown[here] && validatable(here) && saving === null) {
      event.preventDefault();
      void validate(here);
    } else if (key === ADD_KEY && canAdd) {
      event.preventDefault();
      add();
    } else if (key === 'enter' && named && !named.removed && !pressable(event.target)) {
      // As in the questions: the video stops on the touch, its player field ready to type in, its list open.
      event.preventDefault();
      onPause(timeOf());
      setScrolledTo(undefined);
      setFresh({ key: `t${named.frame}`, focus: true });
    } else if (REMOVE_KEYS.includes(key) && named && !named.removed) {
      event.preventDefault();
      remove(named);
    } else if (key === 'arrowup' || key === 'arrowdown') {
      // The touch before or after the one the video is on (one coming counts as on), the video stopped on it.
      const at = timeOf();
      const on = named?.time ?? at;
      const left = allRows.filter((row) => !row.removed);
      const to = key === 'arrowup' ? left.findLast((row) => row.time < Math.min(at, on) - STEP_PAST_S) : left.find((row) => row.time > Math.max(at, on) + STEP_PAST_S);
      if (to) {
        event.preventDefault();
        onPause(to.time);
      }
    }
  });
  const spans: Span[] = shown.flatMap((r, k) =>
    joins(k - 1) || fixOf(k)?.play === false
      ? []
      : [{ key: r.key, n: k + 1, start: startOf(k), end: endOfRally(joinEnd(k, joins)), set: r.set, winner: winnerOf(k), redo: toReplay(k), wrongCall: calledWrong(k) }],
  );
  useReported(spans, onRallies);
  // Played past the end of a rally not checked, or of a set, the video stops just after it: time to check it. Once, until moved back.
  const lastNow = useRef(now);
  const stoppedAt = useRef<number | null>(null);
  // Played onto a touch that may be one seen twice, the video stops on it, once until moved back: two touches that near
  // pass too fast to tell.
  const twice = [...found].flatMap(([k, f]) => [...f.touch].flatMap(([n, list]) => (list.includes('doubleTouch') ? [mineOf(k)[n]] : [])));
  const stoppedOn = useRef(new Set<number>());
  const stopOf = (k: number) => Math.max(endOfRally(k), Math.min(endOfRally(k) + STOP_AFTER_S, shown[k + 1] ? startOf(k + 1) : Infinity));
  useEffect(() => {
    const from = lastNow.current;
    lastNow.current = now;
    if (now < from - REPLAY_BACK_S) {
      stoppedAt.current = null;
      stoppedOn.current.clear();
    }
    if (now <= from || now - from > 1 || !isPlaying()) {
      return;
    }
    const doubt = twice.find((row) => from < row.time && row.time <= now && !stoppedOn.current.has(row.frame));
    if (doubt) {
      stoppedOn.current.add(doubt.frame);
      onPause(doubt.time);
      return;
    }
    const k = shown.findIndex((_, k) => !joins(k) && fixOf(k)?.play !== false && from < stopOf(k) && stopOf(k) <= now);
    const key = k < 0 ? undefined : keyOf(joinStart(k, joins));
    if (key !== undefined && stoppedAt.current !== key && (!isChecked(key) || setEnds(k))) {
      stoppedAt.current = key;
      onPause(timeOf());
    }
  }, [now]);
  const openQuestions = liveReports(questions, new Set(joinedKeys));

  // The reports under their rally's header; those in no rally between the rallies, as the timeouts.
  // The corrections waiting go first, a rally checked they change unchecked.
  const handled = (q: Question, wrong = false) =>
    void run(`${wrong ? 'wrong' : 'report'}:${q.id}`, async () => {
      fixed('report', rallyOfReport(q));
      void autosave();
      await onHandled(q, changes, wrong);
    });
  const reportRows = (list: Question[]) => list.map((q) => <ReportRow key={`q${q.id}`} question={q} saving={saving} onPlay={onPlay} onHandled={() => handled(q)} onWrong={() => handled(q, true)} />);
  const rallyOfReport = (q: Question) => shown.findIndex((r) => r.key === q.rally);
  // A report about one touch (a record, a point without crossing the net, a relance played high, a viewer's) sits under that
  // touch, not the rally's header: its touch, the nearest within REPORTED_S of its moment.
  const anchorOf = (q: Question): number | undefined => {
    const k = rallyOfReport(q);
    if (k < 0 || !q.reports?.length || !q.reports.every((r) => !r.kind?.startsWith('auto.') || TOUCH_REPORTS.some((kind) => r.kind!.startsWith(kind)))) {
      return undefined;
    }
    const at = q.reports[0].at?.[0] ?? q.reports[0].time;
    const near = rows.filter((row) => row.rally === k && !row.removed && Math.abs(row.time - at) <= REPORTED_S).sort((a, b) => Math.abs(a.time - at) - Math.abs(b.time - at))[0];
    return near?.frame;
  };
  // What is wrong with a rally as a whole: no touch above its touches, no winner below them.
  const rallyWarning = (k: number, place: 'start' | 'end') => {
    // Rallies joined end with the last of them.
    const list = place === 'end' && joins(k) ? [] : (found.get(place === 'end' ? joinStart(k, joins) : k)?.rally ?? []).filter((p) => (p === 'noWinner') === (place === 'end'));
    return list.length
      ? [
          <li key={`p${k}${place}`} className="flex items-center gap-1.5 px-2 text-xs">
            <TriangleAlert aria-hidden className="size-3.5 shrink-0 text-warning" />
            {describe(list)}
          </li>,
        ]
      : [];
  };
  const reportsIn = (k: number) => reportRows(openQuestions.filter((q) => rallyOfReport(q) === k && !aboutEnd(q) && anchorOf(q) === undefined));
  const openOn = (row: Row) => openQuestions.filter((q) => anchorOf(q) === row.frame);
  const reportsAtEnd = (k: number) => reportRows(openQuestions.filter((q) => rallyOfReport(q) === k && aboutEnd(q)));
  const reportsAfter = (k: number) => reportRows(openQuestions.filter((q) => rallyOfReport(q) < 0 && shown.findLastIndex((r) => r.start <= (q.reports?.[0]?.time ?? q.clip.start)) === k));
  const timeoutRows = (k: number) =>
    timeoutsAfter(shown, timeouts, k, match.fps).map((o) => (
      <TimeoutRow key={`o${o.start}`} timeout={o} current={isCurrent(o)} now={now} saving={saving} onPlay={onPlay} onChange={(key, change) => void run(key, () => onTimeout(change))} />
    ));

  return (
    <>
      {/* Beside the video and the rally's section under it; in full screen, the window's height: the
       * buttons under the list cover none of it. */}
      <div className="relative lg:row-span-2 lg:self-stretch lg:[[data-full]_&]:sticky lg:[[data-full]_&]:top-0 lg:[[data-full]_&]:h-[calc(100vh-(--spacing(8)))] lg:[[data-full]_&]:self-start">
        <div className="flex max-h-[70vh] flex-col gap-2 lg:absolute lg:inset-0 lg:max-h-none">
          <div className="flex shrink-0 flex-wrap gap-2">
            <Tip label={t('review.withKey', { label: t('review.reportAdd', { time: clock(now) }), key: ADD_KEY.toUpperCase() })}>
              <Button variant="outline" className="flex-1 bg-card" disabled={!canAdd} onClick={add}>
                <Plus aria-hidden />
                {t('review.reportAdd', { time: clock(now) })}
              </Button>
            </Tip>
            <Tip label={t('review.reportStartHelp')}>
              <Button variant="outline" className="flex-1 bg-card" onClick={startHere}>
                <SquarePlus aria-hidden />
                {t('review.reportStart', { time: clock(now) })}
              </Button>
            </Tip>
            <Button
              variant="outline"
              className="flex-1 bg-card"
              busy={saving === 'timeout:add'}
              disabled={!!inTimeout || saving !== null}
              onClick={() => void run('timeout:add', () => onTimeout({ frame: frameOf(timeOf()) }))}
            >
              <Hand aria-hidden />
              {t('review.timeoutAdd', { time: clock(now) })}
            </Button>
          </div>
          <ol
            ref={list}
            aria-label={t('review.reportTouches')}
            className="relative grid min-h-0 flex-1 auto-rows-max grid-cols-[minmax(0,1fr)] gap-1.5 overflow-y-auto overscroll-contain pr-1 pl-4"
            onScroll={(e) => {
              place.current.top = e.currentTarget.scrollTop;
              onScrolled();
            }}
            onWheel={() => {
              place.current.scrolled = Date.now();
              onScrolled();
            }}
            onTouchMove={() => {
              place.current.scrolled = Date.now();
              onScrolled();
            }}
            // A press, or leaving a field, must not scroll the list: the button pressed would move from under the pointer.
            onPointerDown={() => (place.current.scrolled = Date.now())}
            onFocus={(event) => setEditing(event.target.matches('input, select'))}
            onBlur={() => {
              place.current.scrolled = Date.now();
              setEditing(false);
            }}
          >
            <li aria-hidden className="pointer-events-none absolute top-0 left-1 w-0.5 rounded-full bg-border" style={{ height: rail.height }}>
              <div className="w-full rounded-full bg-primary" style={{ height: rail.at }} />
            </li>
            {first === 0 && [...reportsAfter(-1), ...timeoutRows(-1)]}
            {Array.from({ length: last - first + 1 }, (_, n) => first + n).flatMap((k) => [
              // The rally's whole surface: orange with a warning, else green once checked.
              <li key={`g${k}`} data-rally={k} className={cn('rounded-lg', warnedAt(k) ? 'bg-warning/10' : green.has(keyOf(k)) && 'bg-success-fill/10')}>
                <ol className="grid grid-cols-[minmax(0,1fr)] gap-1.5 p-1">
                  {[
                    <li key={`r${k}`} data-key={`r${k}`} data-at={Math.max(startOf(k) - LEAD_S, shown[k - 1]?.end ?? 0)} className="sticky top-0 z-10 rounded-md bg-card">
                      <div
                        className={cn(
                          'flex items-center overflow-hidden rounded-md border bg-muted',
                          warnedAt(k) ? 'border-warning/50 bg-warning/15' : green.has(keyOf(k)) && 'border-success-fill/60 bg-success-fill/20',
                          // The rally the video is in: the same border, darker.
                          k === here && (warnedAt(k) ? 'border-warning' : green.has(keyOf(k)) ? 'border-success' : 'border-foreground/60'),
                        )}
                      >
                        <Tip label={t('review.reportRallyPlay')}>
                          <button
                            type="button"
                            onClick={() => onPlay(startOf(k))}
                            className={cn(
                              'flex min-w-0 flex-1 items-center gap-1.5 px-2 py-1 text-left text-sm font-medium outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset',
                              warnedAt(k) && 'hover:bg-warning/25',
                              fixOf(k)?.play === false && 'line-through',
                            )}
                          >
                            <Play aria-hidden className="size-3.5 shrink-0 fill-current" />
                            <span className="truncate">{rallyLabel(k)}</span>
                            {green.has(keyOf(k)) && <CircleCheck aria-label={t('review.rallyChecked')} className="size-3.5 shrink-0 text-success" />}
                            {rallyProblems(k).length > 0 && (
                              <Tip label={rallyNote(k)}>
                                <span role="img" aria-label={rallyNote(k)} className="shrink-0">
                                  <TriangleAlert aria-hidden className="size-3.5 text-warning" />
                                </span>
                              </Tip>
                            )}
                            {comments[keyOf(k)] && (
                              <Tip label={comments[keyOf(k)]}>
                                <span role="img" aria-label={comments[keyOf(k)]} className="shrink-0">
                                  <MessageSquareText aria-hidden className="size-3.5 text-muted-foreground" />
                                </span>
                              </Tip>
                            )}
                            {savedStarts.has(keyOf(k)) && (
                              <Tip label={t('review.reportSaved')}>
                                <span role="img" aria-label={t('review.reportSaved')} className="ml-auto shrink-0">
                                  <PenLine aria-hidden className="size-3.5" />
                                </span>
                              </Tip>
                            )}
                          </button>
                        </Tip>
                        {isDeleted(k) ? (
                          <Tip label={t('review.restoreRally', { n: k + 1 })}>
                            <Button
                              variant="outline"
                              size="xs"
                              className="mr-1 shrink-0 bg-card text-foreground"
                              aria-label={t('review.restoreRally', { n: k + 1 })}
                              busy={busyOn(k)}
                              disabled={saving !== null}
                              onClick={() => void run(String(keyOf(k)), () => restoreRally(k))}
                            >
                              <Undo2 aria-hidden />
                              {t('review.restore')}
                            </Button>
                          </Tip>
                        ) : (
                          <>
                            {!canDelete(k) && deletable(k) && (
                              <Tip label={t('review.deleteRally', { n: k + 1 })}>
                                <Button
                                  variant="ghost"
                                  size="icon-xs"
                                  className="mr-1 shrink-0"
                                  aria-label={t('review.deleteRally', { n: k + 1 })}
                                  busy={busyOn(k)}
                                  disabled={saving !== null}
                                  onClick={() => void run(String(keyOf(k)), () => deleteRally(k))}
                                >
                                  <Trash2 aria-hidden />
                                </Button>
                              </Tip>
                            )}
                            {canPutBack(k) && (
                              <Tip label={t('review.putBackRally', { n: k + 1 })}>
                                <Button
                                  variant="outline"
                                  size="xs"
                                  className="mr-1 shrink-0 bg-card text-foreground"
                                  aria-label={t('review.putBackRally', { n: k + 1 })}
                                  busy={busyOn(k)}
                                  disabled={saving !== null}
                                  onClick={() => void run(String(keyOf(k)), () => putBack(k))}
                                >
                                  <Undo2 aria-hidden />
                                  {t('review.putBack')}
                                </Button>
                              </Tip>
                            )}
                            {isChecked(keyOf(k)) ? (
                              <Tip label={t('review.uncheckRally', { n: k + 1 })}>
                                <Button
                                  variant="outline"
                                  size="xs"
                                  className="mr-1 shrink-0 bg-card text-foreground"
                                  aria-label={t('review.uncheckRally', { n: k + 1 })}
                                  busy={busyOn(k)}
                                  disabled={saving !== null}
                                  onClick={() => {
                                    fixed('uncheck', k);
                                    void run(String(keyOf(k)), () => send({ changes, unchecked: [keyOf(k)] }));
                                  }}
                                >
                                  <CircleOff aria-hidden />
                                  {t('review.uncheck')}
                                </Button>
                              </Tip>
                            ) : canDelete(k) ? (
                              <Tip label={t('review.deleteRally', { n: k + 1 })}>
                                <Button
                                  variant="outline"
                                  size="xs"
                                  className="mr-1 shrink-0 bg-card text-foreground"
                                  aria-label={t('review.deleteRally', { n: k + 1 })}
                                  busy={busyOn(k)}
                                  disabled={saving !== null}
                                  onClick={() => void run(String(keyOf(k)), () => deleteRally(k))}
                                >
                                  <Trash2 aria-hidden />
                                  {t('review.delete')}
                                </Button>
                              </Tip>
                            ) : (
                              <Tip label={t('review.withKey', { label: t('review.validateRally', { n: k + 1 }), key: VALIDATE_KEY.toUpperCase() })}>
                                <Button
                                  variant="outline"
                                  size="xs"
                                  className="mr-1 shrink-0 bg-card text-foreground"
                                  aria-label={t('review.validateRally', { n: k + 1 })}
                                  busy={busyOn(k)}
                                  disabled={saving !== null}
                                  onClick={() => void validate(k)}
                                >
                                  <Check aria-hidden />
                                  {t('review.validate')}
                                  {k === here && <KeyHint k={VALIDATE_KEY.toUpperCase()} />}
                                </Button>
                              </Tip>
                            )}
                          </>
                        )}
                      </div>
                    </li>,
                    ...rallyWarning(k, 'start'),
                    ...reportsIn(k),
                    ...rows
                      .filter((row) => row.rally === k)
                      .flatMap((row) => {
                        // A fault may be put on one of the team's two touches just before it (and on one picked before, kept
                        // shown). A playing fault is always its player's.
                        const earlier = (
                          row.removed || row.result !== 'error' || noBall(row) ? [] : mineOf(joinStart(row.rally, joins)).filter((r) => r.team === row.team && r.time < row.time && !noBall(r))
                        ).sort((a, b) => a.time - b.time);
                        const causes = earlier.filter((r, n) => n >= earlier.length - CAUSE_TOUCHES || r.frame === row.cause);
                        const about = openOn(row);
                        const mentioned = about.length > 0;
                        const warned = problemsOf(row).length > 0;
                        return [
                          <li
                            key={`t${row.frame}`}
                            data-key={`t${row.frame}`}
                            data-at={row.time - TOUCH_LEAD_S}
                            className={cn(
                              'grid grid-cols-[minmax(0,1fr)] gap-1.5 rounded-md border bg-card p-1.5 transition-colors',
                              row.frame === playing && 'border-foreground/60',
                              // Its reports' edge, else its warnings', marks the touch they are about.
                              mentioned && !about.every(autoReport) ? 'border-l-4 border-l-primary' : (mentioned || warned) && 'border-l-4 border-l-warning',
                              row.removed && 'bg-muted/50',
                            )}
                          >
                            <div className="flex items-center gap-1.5">
                              <Tip label={t('review.reportPlay')}>
                                <button
                                  type="button"
                                  aria-label={`${t('review.reportPlay')} ${clock(row.time)}`}
                                  onClick={() => onPlay(row.time)}
                                  className="flex shrink-0 items-center gap-1.5 rounded-md px-1.5 py-1 text-sm tabular-nums outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50"
                                >
                                  <Play aria-hidden className="size-3.5 fill-current" />
                                  <Swatch color={teamColor(row.team)} ring={teamRing(row.team)} />
                                  {clock(row.time)}
                                  {reported.has(row.frame) && <Flag aria-label={t('review.reportedTouch')} className="size-3.5 text-primary" />}
                                  {savedFrames.has(row.frame) && (
                                    <Tip label={t('review.reportSaved')}>
                                      <span role="img" aria-label={t('review.reportSaved')}>
                                        <PenLine aria-hidden className="size-3.5 text-muted-foreground" />
                                      </span>
                                    </Tip>
                                  )}
                                </button>
                              </Tip>
                              {row.removed ? (
                                <span className="min-w-0 flex-1 truncate text-sm text-muted-foreground line-through">{t(`types.${row.type}`)}</span>
                              ) : (
                                <>
                                  <NativeSelect
                                    className="min-w-0 flex-1"
                                    aria-label={t('review.reportType')}
                                    value={row.type}
                                    onChange={(e) => (setType(row, e.target.value), e.currentTarget.blur())}
                                  >
                                    {TYPES.map((type) => (
                                      <NativeSelectOption key={type} value={type}>
                                        {row.frame === named?.frame ? typeLabel(t, type) : t(`types.${type}`)}
                                      </NativeSelectOption>
                                    ))}
                                  </NativeSelect>
                                  <NativeSelect
                                    className="min-w-0 flex-1"
                                    aria-label={t('review.reportResult')}
                                    value={row.result}
                                    // A playing fault is always one.
                                    disabled={noBall(row)}
                                    onChange={(e) => {
                                      setResult(row, { result: e.target.value });
                                      e.currentTarget.blur();
                                    }}
                                  >
                                    {RESULTS.map((result) => (
                                      <NativeSelectOption key={result} value={result}>
                                        {t(`results.${result}`)}
                                      </NativeSelectOption>
                                    ))}
                                  </NativeSelect>
                                </>
                              )}
                              {!row.removed && (
                                <Tip label={t('review.inHighlights')}>
                                  <Toggle className="shrink-0 px-0" aria-label={t('review.inHighlights')} pressed={picks.has(row.frame)} onPressedChange={(on) => onPick(row.frame, on)}>
                                    <Star aria-hidden className={cn(picks.has(row.frame) && 'fill-(--rally) text-(--rally)')} />
                                  </Toggle>
                                </Tip>
                              )}
                              <Tip
                                label={
                                  row.frame === named?.frame && !row.removed
                                    ? t('review.withKey', { label: t('review.reportRemove'), key: t('review.deleteKey') })
                                    : t(row.removed ? 'review.reportRestore' : 'review.reportRemove')
                                }
                              >
                                <Button
                                  variant="ghost"
                                  size="icon"
                                  className="size-8 shrink-0"
                                  aria-label={t(row.removed ? 'review.reportRestore' : 'review.reportRemove')}
                                  onClick={() => (row.removed ? restore(row) : remove(row))}
                                >
                                  {row.removed ? <Undo2 aria-hidden /> : <Trash2 aria-hidden />}
                                </Button>
                              </Tip>
                            </div>
                            {problemsOf(row).length > 0 && (
                              <p className="m-0 flex items-center gap-1.5 px-1 text-xs">
                                <TriangleAlert aria-hidden className="size-3.5 shrink-0 text-warning" />
                                <span className="min-w-0 flex-1">{describe(problemsOf(row))}</span>
                                {problemsOf(row).includes('noServe') && (
                                  <Button variant="outline" size="sm" className="h-7 shrink-0 text-foreground" onClick={() => setType(row, 'serve')}>
                                    <PenLine aria-hidden />
                                    {t('review.makeServe')}
                                  </Button>
                                )}
                              </p>
                            )}
                            {!row.removed && (
                              <div className="flex items-center gap-1.5">
                                <PlayerSelect
                                  // Anyone of either team: the touch takes the player's team.
                                  players={players}
                                  nameOf={nameOf}
                                  value={row.player}
                                  empty={t('review.pickPlayer')}
                                  label={t('review.reportPlayer')}
                                  className="min-w-0 flex-1"
                                  likely={likelyFor(row)}
                                  // Done, the keys work again.
                                  onDone={() => (document.activeElement as HTMLElement | null)?.blur()}
                                  onChange={(who) => who && setPlayer(row, who)}
                                />
                                {row.result === 'error' && !row.partner && !sharing.includes(row.frame) && (
                                  <Tip label={t('review.partner')}>
                                    <Button variant="ghost" size="icon" className="size-8 shrink-0" aria-label={t('review.partner')} onClick={() => setSharing((all) => [...all, row.frame])}>
                                      <UserPlus aria-hidden />
                                    </Button>
                                  </Tip>
                                )}
                              </div>
                            )}
                            {!row.removed && row.result === 'error' && (row.partner || sharing.includes(row.frame)) && (
                              <PlayerSelect
                                // A teammate: the fault is the team's once.
                                players={players.filter((p) => p.team === row.team)}
                                nameOf={nameOf}
                                exclude={row.player ? { team: teamOf(row.player), identity: Number(row.player.split(':')[1]) } : undefined}
                                value={row.partner}
                                empty={t('review.partner')}
                                label={t('review.partner')}
                                className="min-w-0"
                                autoFocus={!row.partner}
                                likely={likelyFor(row)}
                                onDone={() => (document.activeElement as HTMLElement | null)?.blur()}
                                onChange={(who) => setPartner(row, who)}
                              />
                            )}
                            {causes.length > 0 && (
                              <NativeSelect
                                className="w-full"
                                aria-label={t('review.cause')}
                                value={causes.some((r) => r.frame === row.cause) ? row.cause : 0}
                                onChange={(e) => (setResult(row, { cause: Number(e.target.value) }), e.currentTarget.blur())}
                              >
                                <NativeSelectOption value={0}>{t('review.causeSelf')}</NativeSelectOption>
                                {causes.map((r) => (
                                  <NativeSelectOption key={r.frame} value={r.frame}>
                                    {t('review.causeOf', { touch: `${t(`types.${r.type}`)} · ${who(r.player)}` })}
                                  </NativeSelectOption>
                                ))}
                              </NativeSelect>
                            )}
                          </li>,
                          ...reportRows(about),
                        ];
                      }),
                    // A touch lands at the video's moment: only the rally on the video takes it.
                    <li key={`a${k}`}>
                      <Tip label={t('review.withKey', { label: t('review.reportAdd', { time: clock(now) }), key: ADD_KEY.toUpperCase() })}>
                        <Button variant="outline" size="xs" className="w-full bg-card" disabled={k !== here} aria-label={t('review.reportAdd', { time: clock(now) })} onClick={add}>
                          <Plus aria-hidden />
                        </Button>
                      </Tip>
                    </li>,
                    ...rallyWarning(k, 'end'),
                    ...reportsAtEnd(k),
                  ]}
                </ol>
              </li>,
              // The score once the rally is over, between it and the next one.
              ...(!joins(k) && scores[joinStart(k, joins)]
                ? [
                    <li
                      key={`s${k}`}
                      data-at={endOfRally(k)}
                      className={cn(
                        'my-1 flex flex-wrap items-center justify-center gap-x-2.5 gap-y-0.5 rounded-md border-2 border-foreground/25 bg-secondary px-3 py-1.5 text-sm shadow-sm',
                        off.has(joinStart(k, joins)) && 'border-warning bg-warning/15',
                      )}
                    >
                      <span className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                        {t(shown[k + 1]?.set === shown[k].set ? 'review.reportScoreAfter' : 'review.reportScoreSet', { n: shown[k].set })}
                      </span>
                      <span className="flex items-center gap-1.5 font-medium tabular-nums">
                        <Swatch color={teamColor(1)} ring={teamRing(1)} />
                        {groupName(t, 1)}
                        <span className="text-lg font-bold">
                          {scores[joinStart(k, joins)]![0]} – {scores[joinStart(k, joins)]![1]}
                        </span>
                        {groupName(t, 2)}
                        <Swatch color={teamColor(2)} ring={teamRing(2)} />
                      </span>
                      {off.has(joinStart(k, joins)) && (
                        <span className="flex items-center gap-1">
                          <TriangleAlert aria-hidden className="size-3.5 shrink-0" />
                          {t('review.reportScoreGiven', { given: off.get(joinStart(k, joins)) })}
                        </span>
                      )}
                    </li>,
                  ]
                : []),
              ...reportsAfter(k),
              ...timeoutRows(k),
            ])}
          </ol>
        </div>
      </div>
      <TimeoutAsk timeout={asked?.timeout ?? null} saving={saving} onChange={(key, change) => void answerTimeout(key, change)} onClose={() => setAsked(null)} />
      {rally && (
        <div className="grid gap-3">
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3 text-sm">
            <span className="flex flex-wrap items-center gap-2">
              {t('review.reportWinner')}
              <ToggleGroup
                type="single"
                variant="outline"
                spacing={0}
                value={toReplay(whole) ? 'redo' : winner === null ? '' : String(winner)}
                onValueChange={(v) => v && (v === 'redo' ? pickReplay(whole) : pickWinner(whole, Number(v) as Group))}
              >
                {GROUPS.map((g) => (
                  <ToggleGroupItem key={g} value={String(g)} className="h-9 gap-2 px-3 data-[state=on]:bg-primary data-[state=on]:text-primary-foreground">
                    <Swatch color={teamColor(g)} ring={teamRing(g)} />
                    {groupName(t, g)}
                  </ToggleGroupItem>
                ))}
                <Tip label={t('review.reportRedoHelp')}>
                  <ToggleGroupItem value="redo" className="h-9 gap-2 px-3 data-[state=on]:bg-primary data-[state=on]:text-primary-foreground">
                    <RotateCcw aria-hidden />
                    {t('review.reportRedo')}
                  </ToggleGroupItem>
                </Tip>
              </ToggleGroup>
            </span>
            <Tip label={t('review.reportWrongCallHelp')}>
              <label className={cn('flex items-center gap-2', winner === null && 'text-muted-foreground')}>
                <Checkbox checked={calledWrong(whole)} disabled={winner === null} onCheckedChange={(checked) => markWrongCall(whole, checked === true)} />
                {t('review.reportWrongCall')}
              </label>
            </Tip>
            <label className={cn('flex items-center gap-2', !canJoin && 'text-muted-foreground')}>
              <Checkbox
                checked={fix.join === true}
                disabled={!canJoin}
                onCheckedChange={(checked) => {
                  fixed('join', here);
                  editRally(here, { join: checked === true ? true : undefined });
                }}
              />
              {t('review.reportJoin', { n: here + 2 })}
            </label>
            {/* The rally's two buttons together, beside the checkboxes while they fit; a comment's field a line of its own under them all. */}
            <span className="flex flex-wrap items-center gap-2 has-[textarea]:contents">
              <Button variant="outline" size="sm" className="bg-card" disabled={now <= rally.start} onClick={endHere}>
                <CircleStop aria-hidden />
                {t('review.reportEndHere', { time: clock(now) })}
              </Button>
              {fix.end !== undefined && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    fixed('endBack', here);
                    editRally(here, { end: undefined });
                  }}
                >
                  <Undo2 aria-hidden />
                  {t('review.reportEndReset', { time: clock(rally.end) })}
                </Button>
              )}
              {end !== undefined && fix.end !== undefined && <span className="text-muted-foreground">{t('review.reportEndMoved', { time: clock(end) })}</span>}
              {/* Typing stops the video: it would carry on to another rally's note. */}
              <RallyComment key={rally.key} text={comments[rally.key] ?? ''} onFocus={() => onPause(timeOf())} onSave={(text) => onComment(rally.key, text)} />
            </span>
          </div>
        </div>
      )}
    </>
  );
}
