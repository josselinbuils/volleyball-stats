import { noBall } from '@/helpers/contacts';
import type { Group, Rally } from '@/lib/match';
import type { ReportChanges, Was } from '@/lib/review';
import { HOLD_S } from '@/components/Review/helpers/box';
import { LIVE_PROBLEMS } from '@/components/Review/helpers/checks';

/** Same fields with the same values, whatever their order. */
const sameFix = (a: object | undefined, b: object | undefined) => {
  const sorted = (x: object | undefined) => JSON.stringify(Object.entries(x ?? {}).sort(([k], [l]) => k.localeCompare(l)));
  return sorted(a) === sorted(b);
};
/** The keys whose entry differs between two lists, each keyed by `key`. */
const differing = <T extends object>(now: T[] = [], then: T[] = [], key: (x: T) => number) => {
  const before = new Map(then.map((x) => [key(x), x]));
  const after = new Map(now.map((x) => [key(x), x]));
  return [...new Set([...before.keys(), ...after.keys()])].filter((k) => !sameFix(before.get(k), after.get(k)));
};

/** What the corrections as they stand change from those saved: the touches, by their frame, and
 * the rallies, by their start. */
export function changedSince(changes: ReportChanges, saved: Partial<ReportChanges>): { frames: number[]; starts: number[] } {
  const splitsNow = changes.splits ?? [];
  const splitsThen = saved.splits ?? [];
  return {
    frames: [...differing(changes.touches, saved.touches, (x) => x.frame), ...differing(changes.added, saved.added, (x) => x.frame)],
    starts: [...differing(changes.rallies, saved.rallies, (x) => x.start), ...splitsNow.filter((f) => !splitsThen.includes(f)), ...splitsThen.filter((f) => !splitsNow.includes(f))],
  };
}

/** `saved`'s corrections of the rally `key`, which covers frames `from` to `to` (excluded): what it was, to put back. */
export function sliceOf(saved: Partial<ReportChanges>, key: number, from: number, to: number): Was {
  const inside = (frame: number) => frame >= from && frame < to;
  const touches = (saved.touches ?? []).filter((x) => inside(x.frame));
  const added = (saved.added ?? []).filter((x) => inside(x.frame));
  const rallies = (saved.rallies ?? []).filter((r) => r.start === key || inside(r.start));
  const splits = (saved.splits ?? []).filter((f) => f !== key && inside(f));
  return { from, to, touches, ...(added.length ? { added } : {}), ...(rallies.length ? { rallies } : {}), ...(splits.length ? { splits } : {}) };
}

/** `changes` with the rally `key` put back as it was (`sliceOf`): its frames' corrections replaced by those then. The
 * rally's own start stays as it stands (deleting a rally the review started is not an edit). */
export function restored(changes: ReportChanges, key: number, was: Was): ReportChanges {
  const outside = (frame: number) => frame < was.from || frame >= was.to;
  const added = [...(changes.added ?? []).filter((x) => outside(x.frame)), ...(was.added ?? [])].sort((a, b) => a.frame - b.frame);
  const rallies = [...(changes.rallies ?? []).filter((r) => r.start !== key && outside(r.start)), ...(was.rallies ?? [])].sort((a, b) => a.start - b.start);
  const splits = [...(changes.splits ?? []).filter((f) => f === key || outside(f)), ...(was.splits ?? [])].sort((a, b) => a - b);
  return {
    touches: [...changes.touches.filter((x) => outside(x.frame)), ...(was.touches ?? [])].sort((a, b) => a.frame - b.frame),
    ...(added.length ? { added } : {}),
    ...(rallies.length ? { rallies } : {}),
    ...(splits.length ? { splits } : {}),
  };
}

/** Each rally's score in its set (team 1, team 2) after it, counted from the rallies' winners;
 * null for one that counts for nothing (`skip`: no play, or joined to the one before). */
export function runningScores(rallies: { set: number; winner: Group | null; skip: boolean }[]): ([number, number] | null)[] {
  let set: number | null = null;
  let score: [number, number] = [0, 0];
  return rallies.map((r) => {
    if (r.set !== set) {
      set = r.set;
      score = [0, 0];
    }
    if (r.skip) {
      return null;
    }
    if (r.winner) {
      score = r.winner === 1 ? [score[0] + 1, score[1]] : [score[0], score[1] + 1];
    }
    return score;
  });
}

/** The rally indices at which a set's running score (`runningScores`) ends off its final score
 * the user gave (`given`, "25-21" by set), with that score. */
export function offGiven(sets: number[], scores: ([number, number] | null)[], given: (string | null)[]): Map<number, string> {
  const out = new Map<number, string>();
  for (const [n, text] of given.entries()) {
    const k = scores.findLastIndex((s, i) => s !== null && sets[i] === n + 1);
    const final = text?.match(/^(\d+)-(\d+)$/);
    if (k >= 0 && final && (scores[k]![0] !== Number(final[1]) || scores[k]![1] !== Number(final[2]))) {
      out.set(k, text!);
    }
  }
  return out;
}

/** A touch added under this long after the one before it in its rally follows it; later, it starts the next rally. */
export const NEXT_TOUCH_S = 5;

const ABOUT_END = ['auto.noWinner', 'auto.scoreOff', 'auto.boardOff', 'auto.missedPoint', 'auto.boardStill'];

/** Whether all a rally's reports are about how it ended: they then come after its touches. */
export function aboutEnd(question: { reports?: { kind?: string | null }[] }): boolean {
  return !!question.reports?.length && question.reports.every((r) => ABOUT_END.includes(r.kind ?? ''));
}

// A checked rally ends where its last action's ball lands, at most this long after the action (`web.CLOSE_S`).
export const CLOSE_S = 2.5;

/** A checked rally's end with its `last` action (`web.closed`): where its ball first lands after it (`landings`, times in
 * order), at most CLOSE_S later, at once after a playing fault; never later than `end`. Without an action, `end`. */
export function closedEnd(end: number, last: { time: number; type: string } | undefined, landings: number[]): number {
  if (!last) {
    return end;
  }
  const lands = landings.find((time) => time >= last.time) ?? Infinity;
  return Math.min(end, last.type === 'fault' ? last.time : Math.min(lands, last.time + CLOSE_S));
}

/** The first of the rallies joined together that `k` is one of; `joins` says a rally is joined to the next one. */
export function joinStart(k: number, joins: (k: number) => boolean): number {
  while (joins(k - 1)) {
    k--;
  }
  return k;
}

/** The last of the rallies joined together that `k` is one of. */
export function joinEnd(k: number, joins: (k: number) => boolean): number {
  while (joins(k)) {
    k++;
  }
  return k;
}

/** The keys (`keyOf`) of the rallies joined together that `k` is one of: checked or unchecked as one. */
export function partKeys(k: number, joins: (k: number) => boolean, keyOf: (k: number) => number): number[] {
  const first = joinStart(k, joins);
  return Array.from({ length: joinEnd(k, joins) - first + 1 }, (_, n) => keyOf(first + n));
}

/** The team a rally's `last` touch says won it, as on the page (`web.followed`): its own by a point, the other by a fault (a
 * playing fault or a ball let fall always is one); undefined in play, or without a touch. */
export function wonBy(last: { type: string; team: Group; result: string } | undefined): Group | undefined {
  if (!last || (last.result !== 'point' && last.result !== 'error' && !noBall(last))) {
    return undefined;
  }
  return last.result === 'point' && !noBall(last) ? last.team : ((3 - last.team) as Group);
}

/** `questions` without the automatic reports the editor's warnings stand for (`LIVE_PROBLEMS`): on their touch, gone once
 * fixed, and checking the rally handles them; a question left with none goes. */
export function unwarnedReports<Q extends { reports?: { kind: string | null }[] }>(questions: Q[]): Q[] {
  const live = new Set(LIVE_PROBLEMS.map((p) => `auto.${p}`));
  return questions.flatMap((q) => {
    const reports = q.reports?.filter((r) => !live.has(r.kind ?? ''));
    return reports?.length === q.reports?.length ? [q] : reports?.length ? [{ ...q, reports }] : [];
  });
}

/** The report questions without the automatic reports on the rallies of `joined`, by their key:
 * those read the rallies as last applied, and the next apply reads them joined. One about a player
 * (`auto.sameJersey`) stays, as does a viewer's. */
export function liveReports<Q extends { rally?: number | null; reports?: { kind: string | null }[] }>(questions: Q[], joined: Set<number>): Q[] {
  return questions.flatMap((q) => {
    if (q.rally == null || !joined.has(q.rally)) {
      return [q];
    }
    const reports = q.reports?.filter((r) => !r.kind?.startsWith('auto.') || r.kind === 'auto.sameJersey');
    return reports?.length ? [{ ...q, reports }] : [];
  });
}

/** Under this long after an attack, the other team's touch is a block (on the three matches: blocks 0.02-0.54 s
 * after it, median 0.2 s; digs 0.1-1.7 s, median 0.8 s). */
export const BLOCK_S = 0.4;

/** Who serves next for `team` after `serves`, its set's serves so far in order with their player: the team's last
 * server when it served the last rally too (it kept the serve), else the one who served after that server earlier in
 * the set (the rotation: on the first ASPOM match, 82 of 82 and 41 of 43); undefined when none says. */
export function nextServer(serves: { team: Group; player: string }[], team: Group): string | undefined {
  const mine = serves.filter((s) => s.team === team).map((s) => s.player);
  const server = mine.at(-1);
  if (server === undefined || serves.at(-1)!.team === team) {
    return server;
  }
  const turns = mine.filter((p, k) => k === 0 || p !== mine[k - 1]);
  const k = turns.lastIndexOf(server, -2);
  return k < 0 ? undefined : turns[k + 1];
}

/** Who serves again once a rally is checked: the player of `serve`, its first touch, when `keeps` (its team won it, or it is
 * to replay) and `next`, the next rally's first touch, is the same team's serve by someone else; else undefined. On the seven
 * matches run again (25 Dec), 32 servers put right, 2 made wrong. */
export function keptServer(serve: Served | undefined, keeps: boolean, next: Served | undefined): string | undefined {
  const again = keeps && serve?.type === 'serve' && next?.type === 'serve' && next.team === serve.team && next.player !== serve.player;
  return (again && serve.player) || undefined;
}
type Served = { type: string; team: Group; player: string };

/** The touch most likely added `apart` seconds after `before` (none: the rally's first, a serve by `server`): a
 * serve's reception, a free ball's or an attack's dig by the other team, a block just after an attack; a reception's or
 * a dig's set, a set's attack by the same team; after a block, a dig on the blockers' side. After a point, the losing
 * team's touch: the ball fell on their side. */
export function nextTouch(before: { type: string; team: Group; result?: string } | undefined, server: Group, apart = Infinity): { type: string; team: Group } {
  if (!before) {
    return { type: 'serve', team: server };
  }
  const other = (3 - before.team) as Group;
  switch (before.result === 'point' && !['serve', 'attack', 'relance'].includes(before.type) ? 'point' : before.type) {
    case 'point':
      return { type: 'dig', team: other };
    case 'serve':
      return { type: 'pass', team: other };
    case 'attack':
      return { type: apart < BLOCK_S ? 'block' : 'dig', team: other };
    case 'relance':
      return { type: 'dig', team: other };
    case 'pass':
    case 'dig':
      return { type: 'set', team: before.team };
    case 'set':
      return { type: 'attack', team: before.team };
    default:
      return { type: 'dig', team: before.team };
  }
}

/** `nearest`, the players nearest the ball where a touch of `type` is added, those of the touches `before` and `after` it
 * in its rally last: no one plays the ball twice in a row, a block aside (`benchmarks/attribution/added.py`). */
export function notTwice(nearest: string[], type: string, before?: { type: string; player?: string }, after?: { player?: string }): string[] {
  const again = new Set([before?.type === 'block' ? undefined : before?.player, type === 'block' ? undefined : after?.player]);
  return [...nearest.filter((player) => !again.has(player)), ...nearest.filter((player) => again.has(player))];
}

/** `frame`, else the next one no touch holds: the answers name a touch by its frame. */
export function freeFrame(taken: number[], frame: number): number {
  const held = new Set(taken);
  let free = frame;
  while (held.has(free)) {
    free += 1;
  }
  return free;
}

/** A report's video starts this long before the reported moment, and a touch's replay before the touch. */
export const REPORT_LEAD_S = 2;

/** Whether `touch` comes too long after `at` for a key to change it: out of sight, the next rally's serve named before its rally. */
export const isFar = (touch: { time: number }, at: number) => touch.time - at > REPORT_LEAD_S;

/** Where the Match tab's video opens: REPORT_LEAD_S before the first of `rallies` not `checked` (keys), else the first report, else the first rally. */
export function openingTime(rallies: Pick<Rally, 'key' | 'start'>[], checked: number[], reports: { reports?: { time: number }[] }[], fps: number): number {
  const done = new Set(checked);
  const rally = rallies.find((r) => !done.has(r.key ?? Math.round(r.start * fps)));
  return Math.max(0, (rally?.start ?? reports[0]?.reports?.[0]?.time ?? rallies[0]?.start ?? 0) - REPORT_LEAD_S);
}

/** The next of `touches` (by time) when first in its rally and the rally before is over at `time`, as the automatic zoom's serve view: nothing else to name by then. */
export function comingFirstTouch<T extends { time: number; rally: number }>(touches: T[], rallies: Pick<Rally, 'end'>[], time: number, lead: number): T | undefined {
  const next = touches.findIndex((touch) => touch.time - lead > time);
  const touch = touches[next];
  if (!touch || touches[next - 1]?.rally === touch.rally) {
    return undefined;
  }
  const before = rallies[touch.rally - 1];
  return before && time < before.end + HOLD_S ? undefined : touch;
}

/** The touch (of their `times`, sorted) a key plays again from `at`: the last one begun (`lead` before it counts), or the one
 * before `last`, the touch the press just before played, until the video comes to it: pressed twice, two touches back. */
export function replayed(times: number[], at: number, lead: number, last?: number): number | undefined {
  const again = last !== undefined && at < last && at >= last - REPORT_LEAD_S - lead;
  return times.findLast((time) => (again ? time < last : time <= at + lead));
}

/** A touch counts in its rally from this long before its start, as on the page (actions.LEAD_S). */
export const LEAD_S = 0.33;

/** The index of the rally `time` falls in (from LEAD_S before it), else of the last one started
 * before it (just ended), else of the first: as the server places an added touch. */
export function rallyAt(rallies: Pick<Rally, 'start' | 'end'>[], time: number): number {
  const inside = rallies.findIndex((r) => r.start - LEAD_S <= time && time <= r.end);
  if (inside >= 0) {
    return inside;
  }
  const before = rallies.findLastIndex((r) => r.start <= time);
  return Math.max(0, before);
}

/** The timeouts listed after rally `k`, by the last rally started before each; -1: before the first rally. */
export function timeoutsAfter<T extends { start: number }>(rallies: Pick<Rally, 'start'>[], timeouts: T[], k: number, fps: number): T[] {
  return timeouts.filter((o) => rallies.findLastIndex((r) => r.start <= o.start / fps) === k);
}

/** `rallies` each starting at a serve `added` before it, as the server files them: the touches added
 * after such a serve are that rally's; each lasting to the last touch added to it. */
export function withAdded<R extends Pick<Rally, 'start' | 'end'>>(rallies: R[], added: { time: number; type: string }[]): R[] {
  const out = rallies.map((r) => ({ ...r }));
  for (const a of added) {
    const k = a.type === 'serve' ? rallyOf(out, a.time, 'serve') : -1;
    if (out[k]) {
      out[k].start = Math.min(out[k].start, a.time);
    }
  }
  for (const a of added) {
    const r = out[rallyOf(out, a.time, a.type)];
    if (r) {
      r.end = Math.max(r.end, a.time);
    }
  }
  return out;
}

/** A rally as it stands with the corrections, for the bars: `n` its number in the editor's list. */
export type Span = { key: number; n: number; start: number; end: number; set: number; winner: Group | null; redo: boolean; wrongCall: boolean };

/** The page's rallies as spans, before the editor gives them with the corrections. */
export function pageSpans(rallies: Pick<Rally, 'key' | 'start' | 'end' | 'set' | 'winner' | 'redo' | 'wrongCall'>[], fps: number): Span[] {
  return rallies.map((r, k) => ({ key: r.key ?? Math.round(r.start * fps), n: k + 1, start: r.start, end: r.end, set: r.set, winner: r.winner, redo: !!r.redo, wrongCall: !!r.wrongCall }));
}

/** A rally as the editor lists it: the page's (`origin` its index), or one started by the review
 * (`added`), named by its start frame. */
export type Piece = Pick<Rally, 'start' | 'end' | 'set' | 'winner' | 'redo' | 'wrongCall'> & { key: number; origin: number | null; added: boolean };

/** `rallies` with a rally starting at each of `splits` (frames), as the server splits them: one
 * inside a rally ends it just before, the new one its second part with its winner (the first part,
 * keeping the rally's key, stays to replay or the referee's error if it was); one between two
 * is a rally the pipeline missed, in the set of the one before (else after). */
export function withSplits(rallies: Pick<Rally, 'start' | 'end' | 'set' | 'winner' | 'redo' | 'wrongCall' | 'key'>[], splits: number[], fps: number): Piece[] {
  const out: Piece[] = rallies.map((r, k) => ({
    start: r.start,
    end: r.end,
    set: r.set,
    winner: r.winner,
    redo: r.redo,
    wrongCall: r.wrongCall,
    key: r.key ?? Math.round(r.start * fps),
    origin: k,
    added: false,
  }));
  for (const key of [...new Set(splits)].sort((a, b) => a - b)) {
    const time = key / fps;
    const k = out.findIndex((r) => r.start <= time && time <= r.end);
    if (k < 0) {
      const at = out.filter((r) => r.start < time).length;
      out.splice(at, 0, { start: time, end: time, set: (out[at - 1] ?? out[at])?.set ?? 1, winner: null, key, origin: null, added: true });
    } else if (out[k].start < time) {
      out.splice(k, 1, { ...out[k], end: time - 1 / fps, winner: null }, { ...out[k], start: time, key, added: true, redo: undefined, wrongCall: undefined });
    }
  }
  return out;
}

/** The frame "End the rally at `at`" starts a new rally at, for the rally's touches after it (`times`): the first one's,
 * so that it falls in the new rally; undefined without one. */
export function splitAfter(times: number[], at: number, fps: number): number | undefined {
  const next = Math.min(...times.filter((t) => t > at));
  return Number.isFinite(next) ? Math.floor(next * fps + 1e-6) : undefined;
}

/** Whether a rally starting, or no longer starting, at frame `f` changes the rally before it: not when that one ends by its
 * own end (`end`, a frame) before `f` and no touch kept (`kept`: the frames of its touches and of the rally starting at `f`)
 * lies from `f` on, `lead` frames before it included. Taking back the empty rally an end started leaves a rally checked so. */
export function cutChanges(f: number, end: number | undefined, kept: number[], lead: number): boolean {
  return end === undefined || end >= f || kept.some((frame) => frame >= f - lead);
}

/** The index in `pieces` of a page touch at `time` of the page's rally `origin`: the last part of
 * that rally started by then. */
export function pieceOf(pieces: Piece[], origin: number, time: number): number {
  const mine = pieces.flatMap((p, k) => (p.origin === origin ? [k] : []));
  return mine.findLast((k) => pieces[k].start <= time) ?? mine[0] ?? -1;
}

/** The index of the rally a touch of `type` added at `time` belongs to, as the server files it: the
 * one it falls in; else a serve the next one's (the rally missed it), another touch `rallyAt`'s. */
export function rallyOf(rallies: Pick<Rally, 'start' | 'end'>[], time: number, type: string): number {
  const inside = rallies.findIndex((r) => r.start - LEAD_S <= time && time <= r.end);
  const next = rallies.findIndex((r) => r.start > time);
  return inside < 0 && type === 'serve' && next >= 0 ? next : rallyAt(rallies, time);
}

/** A serve added over this long before the next rally starts a rally of its own (six matches: the serves added to the
 * next rally lie at most 1.9 s before it, all but one; those of a rally started in a gap 13.7 s or more, all but one). */
export const OWN_RALLY_S = 8;

/** Whether a serve added at `time` is a rally the pipeline missed: in no rally, the next one over OWN_RALLY_S later. */
export function startsRally(rallies: Pick<Rally, 'start' | 'end'>[], time: number): boolean {
  const next = rallies.find((r) => r.start > time);
  return !rallies.some((r) => r.start - LEAD_S <= time && time <= r.end) && (!next || next.start - time > OWN_RALLY_S);
}

/** The rally (its key) a touch gone since `then` was in there (a serve before its rally, in that one), if it is still
 * among `keys`: none when it went with its rally (one the review started, deleted with its serve). */
export function goneFrom(then: { start: number; end: number; key: number }[], type: string | undefined, time: number, keys: number[]): number | undefined {
  const key = then[type ? rallyOf(then, time, type) : rallyAt(then, time)]?.key;
  return key !== undefined && keys.includes(key) ? key : undefined;
}

/** The touches added (their frames) that go with a rally the review started (at `key`), deleted: all of its touches when
 * none was the page's, else the serve it came with. */
export function goneWith(touches: { frame: number; added: boolean }[], key: number): number[] {
  return touches.every((row) => row.added) ? touches.map((row) => row.frame) : touches.filter((row) => row.added && row.frame === key).map((row) => row.frame);
}

/** Where the Match tab's video stood when last left, as `stored` keeps it with the number of rallies checked then: null
 * once that number differs from `checked` (rallies checked on another machine), but on a page `reloaded` (an undo, an apply). */
export function keptPlace(stored: string | null, checked: number, reloaded: boolean): number | null {
  try {
    const kept = JSON.parse(stored ?? 'null') as { at?: unknown; checked?: unknown } | null;
    return kept && typeof kept.at === 'number' && Number.isFinite(kept.at) && (reloaded || kept.checked === checked) ? kept.at : null;
  } catch {
    return null;
  }
}

/** Whether the match tab has nothing left: every rally of `keys` is checked, no report open. */
export function matchFinished(keys: number[], checked: number[], reports: number): boolean {
  const done = new Set(checked);
  return reports === 0 && keys.length > 0 && keys.every((key) => done.has(key));
}

/** The step a review opens on: the first with something `left` to do, in their order, the names when none has. */
export function firstStep(left: { names: boolean; questions: boolean; match: boolean }): 'names' | 'questions' | 'match' {
  return left.names ? 'names' : left.questions ? 'questions' : left.match ? 'match' : 'names';
}

type Touch = ReportChanges['touches'][number];
type AddedTouch = NonNullable<ReportChanges['added']>[number];

/** `saved` with the touches it added that the page already holds as its own (a server's start builds the page with every
 * answer, those not applied too) taken as corrections of those: what they say beyond the page's, unless a correction of
 * that touch is saved already. Else the editor lists each twice. `page` the page's touches by frame, as the editor reads them. */
export function settled(saved: Partial<ReportChanges>, page: Map<number, Omit<Touch, 'frame'>>): Partial<ReportChanges> {
  const kept: AddedTouch[] = [];
  const touches = [...(saved.touches ?? [])];
  const fixed = new Set(touches.map((t) => t.frame));
  for (const a of saved.added ?? []) {
    const own = page.get(a.frame);
    if (!own) {
      kept.push(a);
      continue;
    }
    const { frame, team: _, ...said } = a;
    const fix = Object.fromEntries(Object.entries(said).filter(([k, v]) => v !== undefined && v !== own[k as keyof typeof own]));
    if (!fixed.has(frame) && Object.keys(fix).length) {
      touches.push({ frame, ...fix });
    }
  }
  return { ...saved, touches, ...(saved.added ? { added: kept } : {}) };
}
