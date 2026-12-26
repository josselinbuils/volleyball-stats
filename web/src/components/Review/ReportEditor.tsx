import { useEffect, useMemo, useRef, useState, type RefObject } from 'react';
import {
  Check,
  CircleCheck,
  CircleOff,
  ChevronDown,
  ChevronUp,
  CircleStop,
  Flag,
  Hand,
  MessageSquareText,
  PenLine,
  Play,
  Plus,
  RotateCcw,
  SquarePlus,
  Star,
  Trash2,
  TriangleAlert,
  Undo2,
  UserPlus,
  type LucideIcon,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { useRunning } from '@/hooks/useRunning';
import { useKeydown } from '@/hooks/useKeydown';
import { useReported } from '@/hooks/useReported';
import { listedAt, type View } from '@/components/Review/helpers/timeline';
import { useFollowList } from '@/components/Review/hooks/useFollowList';
import { useAutosave } from '@/components/Review/hooks/useAutosave';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { Swatch } from '@/components/Swatch';
import { clock } from '@/lib/format';
import { cn } from '@/lib/utils';
import { contacts, GROUPS, groupName, hasTeams, match, rallies, teamColor, teamRing, type Contact, type Group } from '@/lib/match';
import { nearestPlayers, review, type Edit, type Named, type Question, type ReportChanges, type Timeout, type TimeoutChange, type Was } from '@/lib/review';
import { CHECKED_BG, FoldedRally, rallyRing } from '@/components/Review/FoldedRally';
import { PlayerSelect } from '@/components/Review/PlayerSelect';
import { RallyComment } from '@/components/Review/RallyComment';
import { ReportRow, autoReport } from '@/components/Review/ReportRow';
import { TimeoutRow } from '@/components/Review/TimeoutRow';
import type { NameOf } from '@/components/Review/helpers/players';
import {
  aboutEnd,
  joinEnd,
  joinStart,
  partKeys,
  wonBy,
  liveReports,
  changedSince,
  closedEnd,
  cutChanges,
  comingFirstTouch,
  freeFrame,
  isFar,
  goneFrom,
  goneWith,
  keptServer,
  LEAD_S,
  NEXT_TOUCH_S,
  nextServer,
  notTwice,
  nextTouch,
  offGiven,
  pieceOf,
  rallyAt,
  rallyOf,
  replayed,
  REPORT_LEAD_S,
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
import { beyond, fate, forget, keep, NONE_HELD, readKept, type Held } from '@/components/Review/helpers/kept';
import { SLOW_BEFORE_S } from '@/helpers/slow';
import { did, type Detail } from '@/components/Review/helpers/did';
import { KeyHint, withKey } from '@/components/Review/KeyHint';
import { actionOf, useShortcuts } from '@/components/Review/helpers/shortcuts';
import { Checkbox } from '@/components/ui/checkbox';
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select';
import { Toggle } from '@/components/ui/toggle';
import { combined, covered, keyName, pressable, typing } from '@/lib/keys';

export const TYPES = ['serve', 'pass', 'set', 'attack', 'relance', 'block', 'dig', 'fault', 'missed'] as const;
const REMOVE_KEYS = ['delete', 'backspace'];
// The video takes about this long to get where it is sent.
const SEEKING_MS = 700;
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
const AROUND_RALLIES = 8;
/** A rally started this close to a serve already has its serve. */
const SERVE_NEAR_S = 1;
/** Played to a rally's end, the video stops there again only once moved back this far. */
const REPLAY_BACK_S = 0.5;
// Played past an unchecked rally's end, the video stops this long after it (never past the next
// rally's start): a rally's end may come before the ball reaches the ground.
const STOP_AFTER_S = 1.5;

/** The touch named over the video, which its editor (a click on it) changes: its action and result, its player, `likely` the
 * players its list offers first; or, without a team nor a key, a timeout asking who took it. */
export type Caption = {
  team?: Group;
  /** The action, then the player. */
  parts: string[];
  key?: string;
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
  /** The pipeline is unsure of its player, not said since. */
  unsure?: boolean;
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

/** The match's touches beside its video: the rallies around where the video stands, folded but the one it is in, its touches
 * to correct (player of either team, action, result), remove or add at the
 * video's moment, or start a rally there (one missed, or the second of two taken for one), or delete a
 * rally; under it the winner or to replay, end and joining with the next one of the rally it is in (or just ended). It starts from the corrections saved and not applied yet (`saved`), marked as
 * such; saving sends them all, with the new ones. */
export function ReportEditor({
  reports,
  players,
  nameOf,
  now,
  target,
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
  onView,
  onRallyLabel,
  questions,
  onHandled,
  onWarnings,
  onUnsaved,
  running,
  frozen,
  onHeld,
  onTouches,
  onRallies,
  saved: given,
  comments,
  onComment,
  picks,
  unsure,
  said,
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
  /** The moment the video was just sent to, before it gets there (its lead-in too): the list shows it at once. */
  target?: number;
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
  /** The match is analysed again: nothing is corrected, its rallies and touches would be others'. */
  frozen: boolean;
  /** The rallies checked or unchecked while a run went, not saved yet. */
  onHeld?: (held: Held) => void;
  /** The moments of the ball's touches as they stand with the corrections, sorted. */
  onTouches?: (times: number[]) => void;
  /** The rallies as they stand with the corrections, those deleted left out, those joined as one. */
  onRallies?: (rallies: Span[]) => void;
  /** The touch the video is on in its rally, as it stands with the corrections: to show over the video. */
  onCaption?: (caption: Caption | null) => void;
  /** The part of the match the list shows once the user scrolled it, null when it follows the video again. */
  onView?: (view: View | null) => void;
  /** The video's rally, its number and times: the timeline's title. */
  onRallyLabel?: (label: string | null) => void;
  saved: Partial<ReportChanges>;
  /** The owner's notes on the rallies, by their key. */
  comments: Record<number, string>;
  onComment: (rally: number, text: string) => Promise<boolean>;
  /** The touches in the films, by their frame. */
  picks: Set<number>;
  /** The touches whose player the pipeline is unsure of, by their frame. */
  unsure: number[];
  /** The touches whose player was answered, by their frame: kept as said. */
  said: number[];
  onPick: (frame: number, picked: boolean) => void;
  timeouts: Timeout[];
  onTimeout: (change: TimeoutChange) => Promise<unknown>;
  /** Where the list stands and when the user last scrolled it: the editor starts again on coming back to the tab. */
  place: RefObject<{ top: number; scrolled: number }>;
}) {
  const { t } = useTranslation();
  const { shownKey } = useShortcuts();
  // A touch added and saved that the page now holds is listed once.
  const saved = useMemo(() => settled(given, pageTouches), [given]);
  // The corrections a reload, a closed window or the server stopping left unsaved: taken back, saved with the next save.
  const [left] = useState(() => readKept(match.name));
  const [leftFate] = useState(() => left && fate(left, given, review?.built, review?.analysis));
  /** The corrections kept as they go on the page: with none saved, an apply put the earlier ones in it. */
  const takenBack = (changes: ReportChanges) => settled(Object.keys(given).length ? changes : beyond(changes, review?.built ?? {}), pageTouches);
  const [start] = useState(() => (left && leftFate === 'restore' ? takenBack(left.changes) : saved));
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
  // A touch takes its player's team; the other team's, it is no longer shared nor put on its old one's touch.
  const setPlayer = (row: Row, who: string) => {
    fixed('player', row.rally, { frame: row.frame, was: row.player, to: who });
    const moved = teamOf(who) !== row.team ? { partner: 'none', cause: 0 } : {};
    return row.added ? editAdded(row.frame, { player: who, team: teamOf(who), ...moved }) : changeRow(row, { player: who, ...moved });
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

  // The rally the video is in, or just ended, or on its way to, and those listed: around it, or those the user scrolled
  // to (`scrolledTo`) until the list follows the video again.
  const at = target ?? now;
  const here = rallyAt(shown, at);
  // The one on the video's picture, during its way to another still the one it leaves: what the keys act on.
  const seen = rallyAt(shown, now);
  const [scrolledTo, setScrolledTo] = useState<{ first: number; last: number }>();
  const first = scrolledTo?.first ?? Math.max(0, here - AROUND_RALLIES);
  const last = Math.min(shown.length - 1, scrolledTo?.last ?? here + AROUND_RALLIES);
  // A player the list cannot offer is no one: the field and the video's caption show the same.
  const offered = new Set(players.map((p) => `${p.team}:${p.identity}`));
  const listed = (player: string) => (offered.has(player) ? player : '');
  // Every touch, to check every rally; those of the rally open listed.
  const unsureOf = new Set(unsure);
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
        unsure: fix.player === undefined && unsureOf.has(frame),
        contact: c,
      };
    }),
    ...added.map((a) => ({ ...a, rally: rallyOf(shown, a.time, a.type), player: listed(a.player ?? ''), cause: a.cause ?? 0, partner: listed(a.partner ?? ''), removed: false, added: true })),
  ].sort((a, b) => a.time - b.time);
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
    heldAtStart: left && leftFate !== 'ask' && leftFate !== 'gone' ? (left.held ?? NONE_HELD) : NONE_HELD,
  });
  const waiting = held.checked.length > 0 || held.unchecked.length > 0;
  useEffect(() => onHeld?.(held), [JSON.stringify(held)]);
  // Kept in the browser until saved; those kept from before asked about when the saved ones changed since (another window).
  const keeping = useRef(false);
  const changesText = JSON.stringify(changes);
  useEffect(() => {
    if (unsaved.size || waiting) {
      keep(match.name, changes, given, held, review?.analysis);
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
    // Taken back with nothing to save (all of it in the page since): no longer kept.
    if ((leftFate === 'saved' || (leftFate === 'restore' && !unsaved.size)) && !waiting) {
      forget(match.name);
    } else if (leftFate === 'ask') {
      void choose({ title: t('review.keptTitle'), text: t('review.keptText'), confirm: t('review.keptRestore'), other: t('review.keptDrop') }).then((yes) => {
        if (yes) {
          load(takenBack(left.changes));
          setHeld(left.held ?? NONE_HELD);
        } else if (yes === false) {
          forget(match.name);
        }
      });
    }
  }, []);
  /** Whether the rally `key` is checked as it shows: an edit not saved yet unchecks it; a check held during a run counts. */
  const isChecked = (key: number) => !held.unchecked.includes(key) && (held.checked.includes(key) || (checked.has(key) && !unsaved.has(key)));
  /** So for the rally `k`, whole: with those it is joined to. */
  const isWholeChecked = (k: number) => partKeys(k, joins, keyOf).every(isChecked);

  useReported(
    allRows.filter((row) => !row.removed && !noBall(row)).map((row) => row.time),
    onTouches,
  );

  // The touch the video is on: the last one started, highlighted until 3 s after it; a removed one
  // gives way to the touch still there.
  const startedAt = (time: number) => allRows.findLast((row) => !row.removed && row.time - TOUCH_LEAD_S <= time);
  const started = startedAt(now);
  const playing = started && now - started.time < 3 ? started.frame : undefined;
  // The touches a viewer reported from (the moment replayed then).
  const reported = new Set(allRows.filter((row) => reports.some((r) => Math.abs(r.time - row.time) <= REPORTED_S)).map((row) => row.frame));
  const canAdd = rallies.length > 0;
  const add = () => {
    const frame = freeFrame([...contacts.map((c) => c.f ?? frameOf(c.t)), ...added.map((a) => a.frame)], frameOf(timeOf()));
    const time = frame / match.fps;
    // What follows the touch before it in its rally; with none, a serve by the last rally's winner.
    const before = allRows.findLast((row) => !row.removed && row.time <= time);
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
  const guessPlayer = (frame: number, type: string) => {
    const mine = allRows.filter((row) => !row.removed && row.rally === rallyAt(shown, frame / match.fps));
    const before = mine.findLast((row) => row.frame < frame);
    const after = mine.find((row) => row.frame > frame);
    void nearestPlayers(frame, type)
      .then((nearest) => {
        const found = notTwice(nearest, type, before, after);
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
  };
  // The player a touch removed here had been given, by its frame: put back with it.
  const dropped = useRef(new Map<number, string | undefined>());
  const drop = (row: Row) => {
    if (row.added) {
      setAdded((all) => all.filter((a) => a.frame !== row.frame));
    } else {
      dropped.current.set(row.frame, fixes[row.frame]?.player);
      edit(row, { player: 'none' });
    }
  };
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
    drop(row);
  };
  // Put back as its rally's last touch ending it, the touch before it is in play again, as when it was removed.
  const restore = (row: Row) => {
    fixed('restore', row.rally);
    const k = joinStart(row.rally, joins);
    const last = mineOf(k).at(-1);
    if (last && last.time < row.time && row.result !== 'play' && last.result !== 'play' && !noBall(last) && !calledWrong(k)) {
      changeRow(last, { result: 'play' });
    }
    edit(row, { player: dropped.current.get(row.frame) });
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

  const inHere = started && started.rally === seen ? started : undefined;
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
  useEffect(
    () => () => {
      onCaption?.(null);
      onView?.(null);
    },
    [],
  );
  const timeoutAt = (time: number) => timeouts.find((o) => o.start / match.fps <= time && time < o.end / match.fps);
  const inTimeout = timeoutAt(now);
  const listedTimeout = timeoutAt(at);
  // A serve can light up just before its rally starts: the list goes straight to it.
  const begun = startedAt(at);
  const followed = begun && begun.rally >= here ? begun : undefined;
  const current = listedTimeout ? `o${listedTimeout.start}` : followed ? `t${followed.frame}` : `r${here}`;
  // The rally shown whole, with those joined to it; the video playing on by itself leaves it open while a field in it is
  // being filled.
  const [editing, setEditing] = useState(false);
  const lastNow = useRef(now);
  const opened = useRef(followed?.rally ?? here);
  if (!editing || target !== undefined || now < lastNow.current || now - lastNow.current > 1) {
    opened.current = followed?.rally ?? here;
  }
  const open = Math.min(opened.current, shown.length - 1);
  const isOpen = (k: number) => joinStart(k, joins) === joinStart(open, joins);
  // The list follows the video, its touch (else its rally) centred, except while a field in it is
  // being filled or shortly after the user scrolled it.
  const { list, rail, centre, away, scrolling, side, look } = useFollowList(place, current, first, open, shown[last]?.end ?? 0, now, editing, target !== undefined, (view) => onView?.(view));
  const onScrolled = () => {
    const box = list.current;
    look(scrolling());
    if (!box || !scrolling()) {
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

  // Back to the rally open, its current row centred.
  const comeBack = () => {
    place.current.scrolled = 0;
    setScrolledTo(undefined);
    setFresh({ key: current });
  };
  // Played from the list, the list goes there too, wherever it was scrolled.
  const playFrom = (time: number) => {
    place.current.scrolled = 0;
    onPlay(time);
  };
  // The same, the video stopped there.
  const stopAt = (time: number) => {
    place.current.scrolled = 0;
    onPause(time);
  };
  // The touch the replay's key last played, and when: the video may not be there yet.
  const back = useRef<{ time: number; since: number } | null>(null);
  const playBack = () => {
    const last = back.current;
    const going = last && performance.now() - last.since < SEEKING_MS;
    const times = allRows.filter((row) => !row.removed).map((row) => row.time);
    const time = replayed(times, going ? last.time - REPORT_LEAD_S : timeOf(), TOUCH_LEAD_S, last?.time);
    if (time !== undefined) {
      back.current = { time, since: performance.now() };
      playFrom(time);
    }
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

  const lastOf = (k: number) => mineOf(k).at(-1);
  // A rally's winner: the one its last touch says (`wonBy`), else the one set, else the page's.
  const winnerOf = (k: number): Group | null => {
    if (toReplay(k)) {
      return null;
    }
    if (calledWrong(k)) {
      return fixOf(k)?.winner ?? shown[joinEnd(k, joins)]?.winner ?? null;
    }
    return wonBy(lastOf(k)) ?? fixOf(k)?.winner ?? shown[joinEnd(k, joins)]?.winner ?? null;
  };
  // A playing fault or a ball let fall stays one.
  const setLastResult = (last: Row | undefined, result: string) => {
    if (!last || noBall(last)) {
      return;
    }
    if (last.added) {
      editAdded(last.frame, { result });
    } else {
      edit(last, { result });
    }
  };
  // A winner picked makes the rally's last touch a point for them or a fault of the other team. A playing fault or a ball
  // let fall of theirs ending it did not happen: it goes.
  const pickWinner = (k: number, w: Group) => {
    fixed('winner', k);
    const mine = mineOf(k);
    const until = mine.findLastIndex((row) => !noBall(row) || row.team !== w);
    mine.slice(until + 1).forEach(drop);
    const last = mine[until];
    setLastResult(last, last?.team === w ? 'point' : 'error');
    editRally(k, { winner: w, redo: false, wrong: false });
  };
  // To replay: nobody gets the point, its last touch stays in play.
  const pickReplay = (k: number) => {
    fixed('replay', k);
    setLastResult(lastOf(k), 'play');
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
      setLastResult(last, (last.team === w) === on ? 'error' : 'point');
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
  // The change being saved, by its action and rally: its button shows a loader, the others wait.
  const [saving, run] = useRunning();
  type Action = 'check' | 'uncheck' | 'delete' | 'restore' | 'putBack';
  const actionOn = (what: Action, k: number) => `${what}:${keyOf(k)}`;
  const busyOn = (what: Action, k: number) => saving === actionOn(what, k);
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
  // What looks wrong in a rally, as it stands with the corrections: one joined to the next is checked with its touches,
  // one said no play not at all. `validated`: as it would stand checked.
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
    const f = problemsAt(k, isWholeChecked(k));
    found.set(k, f);
  }
  const problemsOf = (row: Row): Problem[] => {
    const k = joinStart(row.rally, joins);
    const mine = mineOf(k);
    return row.removed ? [] : (found.get(k)?.touch.get(mine.indexOf(row)) ?? []);
  };
  const describe = (list: Problem[]) => list.map((p) => t(`feedback.kinds.auto.${p}`)).join(' · ');
  // What a rally warns of, each touch's warnings with its moment, to find it in the list.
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
  // A set's last rally: the video stops after it, and nothing plays on from it by itself.
  const setEnds = (k: number) => shown[k + 1]?.set !== shown[k].set;
  // The servers put on the next rally by a check, by their touch's frame: another check may change them, never a player said.
  const carried = useRef(new Map<number, string>());
  /** The corrections once the rally `k` is checked: its server on the next serve too when their team keeps it (`keptServer`). */
  const withServer = (k: number): ReportChanges => {
    const w = joinStart(k, joins);
    let n = joinEnd(k, joins) + 1;
    while (n < shown.length && isDeleted(n)) {
      n++;
    }
    const next = shown[n]?.set === shown[w].set && !isWholeChecked(n) ? mineOf(n)[0] : undefined;
    const serve = mineOf(w)[0];
    const player = keptServer(serve, !calledWrong(w) && (toReplay(w) || winnerOf(w) === serve?.team), next);
    const fix = next && fixes[next.frame];
    if (!player || !next || next.added || said.includes(next.frame) || (fix?.player && fix.player !== carried.current.get(next.frame))) {
      return changes;
    }
    carried.current.set(next.frame, player);
    const { player: _, ...rest } = fix ?? {};
    const own = pageTouches.get(next.frame)?.player === player;
    const others = changes.touches.filter((x) => x.frame !== next.frame);
    return { ...changes, touches: own && !Object.keys(rest).length ? others : [...others, { frame: next.frame, ...rest, ...(own ? {} : { player }) }] };
  };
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
    if ((await run(actionOn('check', k), () => apply(withServer(k), { checked: partKeys(k, joins, keyOf) }))) && k === here) {
      goOn(joinEnd(k, joins));
    }
  };
  // The timeout nobody took the video plays after a rally checked, `last` its index: once answered, the video goes on.
  const watched = useRef<{ start: number; last: number } | null>(null);
  /** On from the rally checked, `last` (of those joined): a timeout nobody took plays first, to see who took it
   * (`answered`: the one just said), then the next rally. */
  const goOn = (last: number, answered?: number) => {
    const untaken = timeoutsAfter(shown, timeouts, last, match.fps).find((o) => !o.team && o.start !== answered);
    watched.current = untaken ? { start: untaken.start, last } : null;
    place.current.scrolled = 0;
    if (untaken) {
      // From where the video stands once in it.
      const at = timeOf() + REPORT_LEAD_S;
      onPlay(at < untaken.end / match.fps ? Math.max(untaken.start / match.fps, at) : untaken.start / match.fps);
    } else if (setEnds(last)) {
      onPause(timeOf());
    } else {
      onOnward(keyOf(joinStart(last, joins)));
    }
  };
  const changeTimeout = async (o: Timeout, key: string, change: TimeoutChange) => {
    const answer = ('team' in change && !!change.team && change.team !== o.team) || 'removed' in change;
    const asked = watched.current?.start === o.start ? watched.current : null;
    if ((await run(key, () => onTimeout(change))) && answer && asked && rallyAt(shown, timeOf()) === asked.last) {
      goOn(asked.last, o.start);
    }
  };
  // Whether the rally's header offers "Valider".
  const validatable = (k: number) => !isDeleted(k) && !isWholeChecked(k) && !canDelete(k);
  // A rally to validate keeps its last touch named, its "Valider" with it, until the next rally's first touch: the video
  // stops after its end, past the automatic zoom's hold.
  const ending = inHere && !inHere.removed && lastOf(joinStart(inHere.rally, joins)) === inHere && validatable(inHere.rally);
  // A timeout nobody took asks its question there instead, the video playing on to see it.
  const asking = !!inTimeout && !inTimeout.team;
  const named = asking ? undefined : coming && !joins(coming.rally - 1) && !ending ? coming : inHere;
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
              closing === null
                ? undefined
                : { label: t('review.validateRally', { n: closing + 1 }), busy: busyOn('check', closing), disabled: saving !== null, run: () => void validateRef.current(closing) },
          }
        : asking
          ? { parts: [t('review.timeout')], warning: t('review.timeoutAsk'), type: '', result: '', player: '', likely: [] }
          : null,
    );
  }, [caption, asking, named?.team, named?.frame, named?.type, named?.result, named?.player, named && likelyFor(named).join(), named && describe(problemsOf(named)), closing, saving]);
  useKeydown((event) => {
    // A key held acts once: no touch added per repeat, no rally validated unseen.
    if (event.defaultPrevented || combined(event) || event.shiftKey || event.repeat || typing(event.target) || covered() || frozen) {
      return;
    }
    const key = keyName(event);
    const action = actionOf('match', event);
    const type = TYPES.find((one) => one === action);
    if ((type || REMOVE_KEYS.includes(key)) && named && !named.removed && isFar(named, timeOf())) {
      // Shown first, changed by the next press.
      event.preventDefault();
      onPause(named.time);
    } else if (type && named && !named.removed) {
      event.preventDefault();
      setType(named, type);
    } else if (action === 'validate' && shown[here] && here === seen && validatable(here) && saving === null) {
      event.preventDefault();
      void validate(here);
    } else if (action === 'replay') {
      event.preventDefault();
      playBack();
    } else if (action === 'add' && canAdd) {
      event.preventDefault();
      add();
    } else if (key === 'enter' && named && !named.removed && !pressable(event)) {
      // As in the questions: the video stops on the touch, its player field ready to type in, its list open.
      event.preventDefault();
      // One coming: on it, its rally open.
      onPause(Math.max(timeOf(), named.time));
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
  const reportRows = (list: Question[]) => list.map((q) => <ReportRow key={`q${q.id}`} question={q} saving={saving} onPlay={playFrom} onHandled={() => handled(q)} onWrong={() => handled(q, true)} />);
  const rallyOfReport = (q: Question) => shown.findIndex((r) => r.key === q.rally);
  // A report about one touch (a record, a point without crossing the net, a relance played high, a viewer's) sits under that
  // touch, not the rally's header: its touch, the nearest within REPORTED_S of its moment.
  const anchorOf = (q: Question): number | undefined => {
    const k = rallyOfReport(q);
    if (k < 0 || !q.reports?.length || !q.reports.every((r) => !r.kind?.startsWith('auto.') || TOUCH_REPORTS.some((kind) => r.kind!.startsWith(kind)))) {
      return undefined;
    }
    const at = q.reports[0].at?.[0] ?? q.reports[0].time;
    const near = allRows.filter((row) => row.rally === k && !row.removed && Math.abs(row.time - at) <= REPORTED_S).sort((a, b) => Math.abs(a.time - at) - Math.abs(b.time - at))[0];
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
      <TimeoutRow
        key={`o${o.start}`}
        timeout={o}
        current={o === listedTimeout}
        now={now}
        saving={saving}
        onPlay={playFrom}
        onOpen={stopAt}
        onChange={(key, change) => void changeTimeout(o, key, change)}
      />
    ));

  /** When the list's rail reaches a rally's header: as the video comes to it, the one before over. */
  const headerAt = (k: number) => Math.max(startOf(k) - LEAD_S, shown[k - 1]?.end ?? 0);
  const iconOf = (Icon: LucideIcon, label: string, className?: string) => (
    <Tip label={label}>
      <span role="img" aria-label={label} className="shrink-0">
        <Icon aria-hidden className={cn('size-3.5', className)} />
      </span>
    </Tip>
  );
  /** A button of a rally's header on that rally, waiting while anything saves. */
  const headerButton = (k: number, what: Action, label: string, Icon: LucideIcon, text: string, onClick: (k: number) => Promise<unknown>) => (
    <Tip label={label}>
      <Button
        variant="outline"
        size="xs"
        className="shrink-0 bg-card text-foreground"
        aria-label={label}
        busy={busyOn(what, k)}
        disabled={saving !== null}
        onClick={() => void run(actionOn(what, k), () => onClick(k))}
      >
        <Icon aria-hidden />
        {text}
      </Button>
    </Tip>
  );
  /** A rally's header, open or folded: its sign plays it from its start, its name opens it there, the video stopped; what is to
   * know about it; its score, once over, and open its buttons. */
  const headerOf = (k: number, whole: boolean) => {
    const key = keyOf(k);
    const n = k + 1;
    const note = [rallyNote(k), off.has(k) ? t('review.reportScoreGiven', { given: off.get(k) }) : ''].filter(Boolean).join(' · ');
    const asked = openQuestions.filter((q) => rallyOfReport(q) === k);
    const about = [
      // Open, its first touch says it.
      !whole && clock(startOf(k)),
      joins(k - 1) && t('review.reportJoinedTo', { n: k }),
      splits.includes(key) && t('review.reportRallyNew'),
      toReplay(k) && t('review.reportRedo'),
      calledWrong(k) && t('review.reportWrongCall'),
    ].filter(Boolean);
    const score = joins(k) ? null : scores[joinStart(k, joins)];
    return (
      <div className="flex min-h-8 items-center pr-1">
        <Tip label={t('review.reportRallyPlay')}>
          <button
            type="button"
            aria-label={t('review.reportRallyPlay')}
            onClick={() => playFrom(startOf(k))}
            className="grid h-8 w-7 shrink-0 place-items-center rounded-lg outline-none hover:bg-foreground/6 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset"
          >
            <Play aria-hidden className={cn('size-3 fill-current', !whole && 'text-muted-foreground')} />
          </button>
        </Tip>
        <Tip label={t('review.reportRallyOpen')}>
          <button
            type="button"
            onClick={() => stopAt(startOf(k))}
            className="flex min-w-0 flex-1 items-center gap-1.5 rounded-lg px-1 py-1.5 text-left text-sm outline-none hover:bg-foreground/6 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset"
          >
            <span className={cn('shrink-0 font-medium', whole && 'font-semibold', isDeleted(k) && 'text-muted-foreground line-through')}>{t('rally', { n })}</span>
            {green.has(key) && iconOf(CircleCheck, t('review.rallyChecked'), 'text-success')}
            {note && iconOf(TriangleAlert, note, 'text-warning')}
            {!whole && asked.length > 0 && iconOf(Flag, t('review.reportedTouch'), asked.every(autoReport) ? 'text-warning' : 'text-primary')}
            {comments[key] && iconOf(MessageSquareText, comments[key], 'text-muted-foreground')}
            {savedStarts.has(key) && iconOf(PenLine, t('review.reportSaved'), 'text-muted-foreground')}
            <span className="truncate text-xs text-muted-foreground tabular-nums">{about.join(' · ')}</span>
          </button>
        </Tip>
        {score && (
          <span className="flex shrink-0 items-center gap-1.5 px-1 text-sm font-medium tabular-nums">
            <Swatch color={teamColor(1)} ring={teamRing(1)} className="size-2" />
            {score[0]} – {score[1]}
            <Swatch color={teamColor(2)} ring={teamRing(2)} className="size-2" />
          </span>
        )}
        {isDeleted(k) ? (
          headerButton(k, 'restore', t('review.restoreRally', { n }), Undo2, t('review.restore'), restoreRally)
        ) : whole ? (
          <>
            {!canDelete(k) && deletable(k) && (
              <Tip label={t('review.deleteRally', { n })}>
                <Button
                  variant="ghost"
                  size="icon-xs"
                  className="shrink-0"
                  aria-label={t('review.deleteRally', { n })}
                  busy={busyOn('delete', k)}
                  disabled={saving !== null}
                  onClick={() => void run(actionOn('delete', k), () => deleteRally(k))}
                >
                  <Trash2 aria-hidden />
                </Button>
              </Tip>
            )}
            {canPutBack(k) && headerButton(k, 'putBack', t('review.putBackRally', { n }), Undo2, t('review.putBack'), putBack)}
            {isWholeChecked(k) ? (
              headerButton(k, 'uncheck', t('review.uncheckRally', { n }), CircleOff, t('review.uncheck'), () => {
                fixed('uncheck', k);
                return send({ changes, unchecked: partKeys(k, joins, keyOf) });
              })
            ) : canDelete(k) ? (
              headerButton(k, 'delete', t('review.deleteRally', { n }), Trash2, t('review.delete'), deleteRally)
            ) : (
              <Tip label={withKey(t, t('review.validateRally', { n }), shownKey('validate'))}>
                <Button
                  variant="outline"
                  size="xs"
                  className="shrink-0 bg-card text-foreground"
                  aria-label={t('review.validateRally', { n })}
                  busy={busyOn('check', k)}
                  disabled={saving !== null}
                  onClick={() => void validate(k)}
                >
                  <Check aria-hidden className="text-success" />
                  {t('review.validate')}
                  {k === here && <KeyHint k={shownKey('validate')} />}
                </Button>
              </Tip>
            )}
          </>
        ) : null}
      </div>
    );
  };

  return (
    <>
      {/* Beside the video and the rally's section under it; in full screen, the window's height: the
       * buttons under the list cover none of it. */}
      <div className="relative lg:row-span-2 lg:self-stretch lg:[[data-full]_&]:sticky lg:[[data-full]_&]:top-0 lg:[[data-full]_&]:h-[calc(100vh-(--spacing(8)))] lg:[[data-full]_&]:self-start">
        <div className="flex max-h-[70vh] flex-col gap-2 lg:absolute lg:inset-0 lg:max-h-none">
          <div className="flex shrink-0 flex-wrap gap-2">
            <Tip label={withKey(t, t('review.reportAdd', { time: clock(now) }), shownKey('add'))}>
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
          <div className="relative flex min-h-0 flex-1 flex-col">
            <ol
              ref={list}
              aria-label={t('review.reportTouches')}
              className={cn(
                'relative grid min-h-0 flex-1 auto-rows-max grid-cols-[minmax(0,1fr)] gap-1.5 overflow-y-auto overscroll-contain rounded-xl bg-foreground/5 pr-2 pl-5 [overflow-anchor:none] before:h-0.5 dark:bg-black/30',
                // Its end clear of the button over it.
                side ? 'after:h-10' : 'after:h-0.5',
              )}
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
              <li aria-hidden className="pointer-events-none absolute top-0 left-2 w-0.5 rounded-full bg-foreground/15" style={{ height: rail.height }}>
                <div className="w-full rounded-full bg-primary" style={{ height: rail.at }} />
              </li>
              {first === 0 && [...reportsAfter(-1), ...timeoutRows(-1)]}
              {Array.from({ length: last - first + 1 }, (_, n) => first + n).flatMap((k) => [
                !isOpen(k) ? (
                  <FoldedRally
                    key={`g${k}`}
                    k={k}
                    at={headerAt(k)}
                    checked={green.has(keyOf(k))}
                    onPlay={playFrom}
                    touches={(isDeleted(k) ? [] : (kept.get(k) ?? [])).map((row) => ({
                      frame: row.frame,
                      time: row.time,
                      team: row.team,
                      type: row.type,
                      result: row.result,
                      about: `${who(row.player)} · ${clock(row.time)}`,
                      warned: problemsOf(row).length > 0,
                    }))}
                  >
                    {headerOf(k, false)}
                  </FoldedRally>
                ) : (
                  <li key={`g${k}`} data-rally={k} data-open className={cn('rounded-xl p-1 shadow-md', rallyRing(green.has(keyOf(k))), green.has(keyOf(k)) ? CHECKED_BG : 'bg-card')}>
                    <ol className="grid grid-cols-[minmax(0,1fr)] gap-0.5">
                      {[
                        <li key={`r${k}`} data-key={`r${k}`} data-at={headerAt(k)} className={cn('sticky top-0 z-10 rounded-lg', green.has(keyOf(k)) ? CHECKED_BG : 'bg-card')}>
                          {headerOf(k, true)}
                        </li>,
                        ...rallyWarning(k, 'start'),
                        ...reportsIn(k),
                        ...allRows
                          .filter((row) => row.rally === k)
                          .flatMap((row) => {
                            // A fault may be put on one of the team's two touches just before it (and on one picked before, kept
                            // shown). A playing fault is always its player's.
                            const earlier = (
                              row.removed || row.result !== 'error' || noBall(row) ? [] : mineOf(joinStart(row.rally, joins)).filter((r) => r.team === row.team && r.time < row.time && !noBall(r))
                            ).sort((a, b) => a.time - b.time);
                            const causes = earlier.filter((r, n) => n >= earlier.length - CAUSE_TOUCHES || r.frame === row.cause);
                            const about = openOn(row);
                            return [
                              <li
                                key={`t${row.frame}`}
                                data-key={`t${row.frame}`}
                                data-at={row.time - TOUCH_LEAD_S}
                                // Its time, then what it is: who, and under it what they did.
                                className={cn('grid grid-cols-[auto_minmax(0,1fr)] gap-1.5 rounded-lg p-1.5 transition-colors', row.frame === playing && 'bg-foreground/8')}
                              >
                                <Tip label={t('review.reportPlay')}>
                                  <button
                                    type="button"
                                    aria-label={`${t('review.reportPlay')} ${clock(row.time)}`}
                                    onClick={() => playFrom(row.time)}
                                    className={cn(
                                      'flex h-8 min-w-17 items-center gap-1.5 rounded-md px-1.5 text-sm tabular-nums outline-none hover:bg-foreground/6 focus-visible:ring-3 focus-visible:ring-ring/50',
                                      row.frame === playing ? 'font-semibold' : 'text-muted-foreground',
                                    )}
                                  >
                                    <Play aria-hidden className="size-3 shrink-0 fill-current" />
                                    {clock(row.time)}
                                  </button>
                                </Tip>
                                <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-1.5">
                                  <div className="flex items-center gap-1.5">
                                    <Swatch color={teamColor(row.team)} ring={teamRing(row.team)} />
                                    {row.removed ? (
                                      <span className="min-w-0 flex-1 truncate px-1.5 text-sm text-muted-foreground line-through">{t(`types.${row.type}`)}</span>
                                    ) : (
                                      <span className="group/who relative min-w-0 flex-1">
                                        <PlayerSelect
                                          // Anyone of either team: the touch takes the player's team.
                                          players={players}
                                          nameOf={nameOf}
                                          value={row.player}
                                          empty={t('review.pickPlayer')}
                                          label={t('review.reportPlayer')}
                                          plain
                                          className={cn(row.frame === playing && '[&_input]:font-semibold', row.frame === named?.frame && '[&_input]:pr-8')}
                                          likely={likelyFor(row)}
                                          // Done, the keys work again.
                                          onDone={() => (document.activeElement as HTMLElement | null)?.blur()}
                                          onChange={(who) => who && setPlayer(row, who)}
                                        />
                                        {row.frame === named?.frame && (
                                          <span aria-hidden className="pointer-events-none absolute inset-y-0 right-2 flex items-center group-focus-within/who:hidden">
                                            <KeyHint k="↵" />
                                          </span>
                                        )}
                                      </span>
                                    )}
                                    {reported.has(row.frame) && iconOf(Flag, t('review.reportedTouch'), 'text-primary')}
                                    {savedFrames.has(row.frame) && iconOf(PenLine, t('review.reportSaved'), 'text-muted-foreground')}
                                    <span className="flex shrink-0">
                                      {!row.removed && row.result === 'error' && !row.partner && !sharing.includes(row.frame) && (
                                        <Tip label={t('review.partner')}>
                                          <Button variant="ghost" size="icon" className="size-8" aria-label={t('review.partner')} onClick={() => setSharing((all) => [...all, row.frame])}>
                                            <UserPlus aria-hidden />
                                          </Button>
                                        </Tip>
                                      )}
                                      {!row.removed && (
                                        <Tip label={t('review.inHighlights')}>
                                          <Toggle className="px-0" aria-label={t('review.inHighlights')} pressed={picks.has(row.frame)} onPressedChange={(on) => onPick(row.frame, on)}>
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
                                          className="size-8"
                                          aria-label={t(row.removed ? 'review.reportRestore' : 'review.reportRemove')}
                                          onClick={() => (row.removed ? restore(row) : remove(row))}
                                        >
                                          {row.removed ? <Undo2 aria-hidden /> : <Trash2 aria-hidden />}
                                        </Button>
                                      </Tip>
                                    </span>
                                  </div>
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
                                  {!row.removed && (
                                    <div className="flex flex-wrap gap-1.5">
                                      <NativeSelect
                                        className="min-w-28 flex-1"
                                        aria-label={t('review.reportType')}
                                        value={row.type}
                                        onChange={(e) => (setType(row, e.target.value), e.currentTarget.blur())}
                                      >
                                        {TYPES.map((type) => (
                                          <NativeSelectOption key={type} value={type}>
                                            {withKey(t, t(`types.${type}`), row.frame === named?.frame ? shownKey(type) : undefined)}
                                          </NativeSelectOption>
                                        ))}
                                      </NativeSelect>
                                      <NativeSelect
                                        className="min-w-28 flex-1"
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
                                      {causes.length > 0 && (
                                        <NativeSelect
                                          className="min-w-28 flex-1"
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
                                    </div>
                                  )}
                                  {problemsOf(row).length > 0 && (
                                    <p className="m-0 flex items-center gap-1.5 text-xs">
                                      <TriangleAlert aria-hidden className="size-3.5 shrink-0 text-warning" />
                                      <span className="min-w-0 flex-1">{describe(problemsOf(row))}</span>
                                      {problemsOf(row).includes('noServe') && (
                                        <Button variant="outline" size="sm" className="shrink-0 text-foreground" onClick={() => setType(row, 'serve')}>
                                          <PenLine aria-hidden />
                                          {t('review.makeServe')}
                                        </Button>
                                      )}
                                    </p>
                                  )}
                                </div>
                              </li>,
                              ...reportRows(about),
                            ];
                          }),
                        // A touch lands at the video's moment: only the rally on the video takes it.
                        <li key={`a${k}`} data-at={endOfRally(k)}>
                          <Tip label={withKey(t, t('review.reportAdd', { time: clock(now) }), shownKey('add'))}>
                            <Button variant="ghost" size="xs" className="w-full text-muted-foreground" disabled={k !== seen} aria-label={t('review.reportAdd', { time: clock(now) })} onClick={add}>
                              <Plus aria-hidden />
                            </Button>
                          </Tip>
                        </li>,
                        ...rallyWarning(k, 'end'),
                        ...reportsAtEnd(k),
                      ]}
                    </ol>
                  </li>
                ),
                // Between two sets.
                ...(!joins(k) && setEnds(k)
                  ? [
                      <li
                        key={`s${k}`}
                        className="flex items-center gap-2 px-1 py-0.5 text-xs font-medium text-muted-foreground before:h-px before:flex-1 before:bg-foreground/15 after:h-px after:flex-1 after:bg-foreground/15"
                      >
                        {t('review.reportScoreSet', { n: shown[k].set })}
                        {off.has(joinStart(k, joins)) && (
                          <span className="flex items-center gap-1 text-foreground">
                            <TriangleAlert aria-hidden className="size-3.5 shrink-0 text-warning" />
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
            {side && (
              <Button variant="outline" size="sm" className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full bg-card px-3 shadow-md dark:bg-card dark:hover:bg-muted" onClick={comeBack}>
                {side === 'up' ? <ChevronUp aria-hidden className="text-primary" /> : <ChevronDown aria-hidden className="text-primary" />}
                {t('rally', { n: open + 1 })}
              </Button>
            )}
          </div>
        </div>
      </div>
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
