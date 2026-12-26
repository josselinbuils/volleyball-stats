import type { Due } from '@/components/Update';
import i18n from 'i18next';
import { ask } from '@/components/ask';
import type { PageChange } from '@/lib/hostedChanges';
import type { Group } from '@/lib/match';
import type { Look } from '@/lib/looks';

/** A piece of video with a player's box ([seconds, x1, y1, x2, y2] in video pixels) over it. */
export interface Clip {
  start: number;
  end: number;
  /** Where it opens, its start without. */
  at?: number;
  /** Seconds played before and after it, AROUND without. */
  around?: number;
  /** The playback rate inside it, at most, the context around played at the speed picked. */
  slow?: number;
  boxes: [number, number, number, number, number][];
}

/** A piece of a player's track, as answers refer to it: its track and a frame. */
export interface Piece {
  track: number;
  frame: number;
}

/** An identity a question offers, with pictures of their clearest moments and the pieces they come from. */
export interface Choice {
  identity: number;
  crops: string[];
  pieces: Piece[];
  /** Its pictures' places in the order shown: those least like the others first. */
  order: number[];
}

/** A doubt of the identity step: who an outlined piece of track is (`piece`), or whether two
 * identities never seen together are one player (`merge`, `other` the second one's clip); or who
 * made a doubtful touch (`touch`: its `action` at `time`, the ball outlined, why it is asked and
 * the player it is given to, `proposed`, when one is); or whether a rally window of `set` with no
 * touch left is a rally (`rally`); or what a viewer reported about a rally (`report`). */
export interface Question {
  id: string;
  kind: 'piece' | 'merge' | 'touch' | 'rally' | 'report';
  set?: number | null;
  action?: string;
  time?: number;
  reason?: 'unknown' | 'brief' | 'twice' | 'check' | 'close' | 'unsure' | 'ace';
  proposed?: number | null;
  /** An ace's question (`reason` "ace"): the frame where the ball lands, those nearest it listed first. */
  landing?: number;
  team: Group;
  identity: number | null;
  seconds: number;
  contacts: number;
  clip: Clip;
  other?: Clip;
  crops: string[];
  choices: Choice[];
  /** Viewers' reports on a rally (`report`): what each reported, the rally's touches and its winner. */
  reports?: { kind: string | null; shown: string | null; comment: string; time: number; received?: string | null; at?: number[] }[];
  /** A report's rally, by the key the answers name it by. */
  rally?: number | null;
  touches?: ReportTouch[];
  winner?: Group | null;
  /** A piece question's piece, for who it looks like (`likeliest`). */
  piece?: Piece;
}

/** A touch of a reported rally: its player as "TEAM:IDENTITY" when known. */
export interface ReportTouch {
  frame: number;
  time: number;
  type: string;
  team: Group;
  player: string | null;
  result: string | null;
}

/** The corrections made on a report: by touch (by frame) its player ("TEAM:IDENTITY", "none" for no
 * touch), action, result or, for a fault, the frame of the teammate's touch it is put on (`cause`, 0 for nobody
 * else); the rally's winner, or no play. */
export interface ReportChanges {
  /** `partner`: the second player ("TEAM:IDENTITY", "none" for no one) a fault is shared with. */
  touches: { frame: number; player?: string; type?: string; result?: string; cause?: number; partner?: string }[];
  /** Touches the rallies missed, at their frame. */
  added?: { frame: number; team: Group; type: string; result: string; player?: string; cause?: number; partner?: string }[];
  /** Rallies by their start frame: their winner, no play, their end frame, to replay, or the referee wrong. */
  rallies?: { start: number; winner?: Group; play?: false; end?: number; join?: true; redo?: boolean; wrong?: boolean }[];
  /** Rallies started at these frames: one missed, or the second of two taken for one. */
  splits?: number[];
}

/** A rally's corrections when it was last checked: those on frames `from` to `to` (excluded), to put back. */
export type Was = Partial<ReportChanges> & { from: number; to: number };

/** The body of a save from the match tab: the corrections as they stand, the rallies checked and unchecked with them, what
 * those unchecked were when last checked. */
export interface Edit {
  changes?: ReportChanges;
  checked?: number[];
  unchecked?: number[];
  was?: Record<number, Was>;
}

/** A player to name: an identity with pictures of their clearest moments, their time on court, their
 * touches, the name and jersey number given, and the roster's players who look most like them. */
export interface Named {
  team: Group;
  identity: number;
  seconds: number;
  contacts: number;
  crops: string[];
  pieces: Piece[];
  /** The pictures' places in the order shown: those least like the others first. */
  order: number[];
  name: string | null;
  jersey: number | null;
  /** The jersey number read on the footage. */
  read: number | null;
  suggestions: Suggestion[];
  /** Unnamed, the name proposed: the roster's player wearing the number read, else the most alike left, else "Joueur N". */
  proposed: Suggestion | null;
}

/** A player of the roster: the players named in earlier matches. */
export interface Suggestion {
  name: string;
  jersey: number | null;
  /** Their team, for a player of the club's other teams. */
  team?: string;
}

/** An answer joining two names in one player: a piece of track (its clip and pictures), or
 * pictures marked as someone else. */
export type Linking =
  | { id: string; kind: 'piece' | 'split'; clip: Clip; crops: string[]; moments: Moment[]; claim: string | null; strip: { time: number; crop: string }[] }
  | { id: string; kind: 'odd'; crops: string[]; claims: (string | null)[] };

/** A moment of a piece where another answer, or a name, puts someone: its time, who they were said
 * to be (null: someone else), and its picture. */
export interface Moment {
  time: number;
  name: string | null;
  crop: string;
}

/** A player holding two names or more after the last apply, and the answers joining them. */
export interface Conflict {
  team: Group;
  identity: number;
  names: string[];
  answers: Linking[];
  /** The question answers pinning a piece on one of the names: a picture of the piece, its time, the name. */
  pinned: { id: string; crop: string; time: number; claim: string }[];
}

/** A moment for a player's card picture: its frame, the player's box and the picture of it. */
export interface PhotoMoment {
  frame: number;
  box: number[];
  crop: string;
}

/** What an apply takes in (review.to_apply): the answers not applied yet by what they are about, with how many, then the
 * other parts changed. */
export type ToApply = ['players' | 'touches' | 'actions' | 'rallies' | 'answers' | 'jerseys' | 'timeouts' | 'end' | 'names', number | null][];

/** review.js, served by volleyball_stats.review_server. */
interface ReviewData {
  width: number;
  height: number;
  /** The end of the match given, as written. */
  matchEnd?: string | null;
  /** Each set's start, as written, the first one's "0:00". */
  sets?: string[];
  answered: number;
  /** The answers' log as this page saw it last (review_answers.seen_as): corrections sent from another are refused. */
  seen?: string;
  /** The analysis the corrections name their rallies and touches by (review_answers.analysis_stamp). */
  analysis?: string;
  /** Answers not applied yet; whether the answers (or the jersey numbers read), and the names, differ
   * from what the players were last computed from. */
  pending: number;
  changed: boolean;
  namesPending: boolean;
  toApply: ToApply;
  /** The corrections of the reports answered, not applied yet: where each report starts from. */
  corrections: Partial<ReportChanges>;
  /** The last corrections the page was built with. */
  built?: Partial<ReportChanges>;
  /** The rallies checked, by their key. */
  checked: number[];
  /** The rallies an edit unchecked, by their key: as they were when last checked. */
  restorable?: Record<string, Was>;
  /** The owner's notes on the rallies, by their key: in the review only. */
  comments: Record<number, string>;
  /** The touches the owner wants in the films, by their frame. */
  picks: number[];
  /** The touches whose player the pipeline is unsure of, by their frame: the Match tab flags them. */
  unsure?: number[];
  /** The touches whose player was answered, by their frame: never guessed again. */
  said?: number[];
  timeouts: Timeout[];
  questions: Question[];
  players: Named[];
  /** The roster's players of each team, for typing a name. */
  roster: [Suggestion[], Suggestion[]];
  /** The pieces marked as showing someone else than their identity's other pictures, by `track:frame`,
   * with the player they were said to be (`team:identity`, 'not_player', 'unknown'), if any. */
  odd: Record<string, string | null>;
  conflicts: Conflict[];
  /** Each player's (`team:identity`) card picture first, then the other moments to pick for it. */
  photos?: Record<string, PhotoMoment[]>;
  /** The cards' pictures are out of date (an apply came since): the new ones are being made. */
  photosPending?: boolean;
  /** Why the new pictures failed. */
  photosError?: string | null;
  /** The hosted pages (when the match is hosted): their last update's time (none yet since the server started), why it failed, whether a change came since. */
  hosted?: Hosted | null;
  films?: FilmCounts;
  filmsError?: string | null;
  /** Why the match waits for the app's update (review.due), null when up to date. */
  due?: Due | null;
  /** The app's update runs (learn.update): the review waits for it. */
  updating?: boolean;
  /** The request whose run goes on the server (an apply, the films...) as the page opened: the review follows it. */
  running?: string;
  /** The last fetch of the viewers' reports from the hosting: when, how many for this match, why it failed. */
  fetched?: { at: string; count: number; error: string | null } | null;
  /** The copies of the data on the hosting server (none without one): the last one's time and failure, whether the review makes them by itself. */
  backup?: Backup | null;
}

export type Backup = { at: string | null; error: string | null; auto: boolean };

export type Scores = Record<string, [number, number]>;

/** An update's run of one match (learn.json), scored on the answers of every match measured so far; `before`: the same
 * matches as its update found them, on the same answers, when it analysed one again. */
export type LearnRun = { time: string; commit: string; match?: string; scores: Scores; before?: Scores };

/** An update's results and the ones they replaced, on the same answers. */
export type Comparison = { before: Scores; after: Scores };

/** A training's verdict on the match `held`, which no weights had seen: of its `of` answers, those right with no model, with
 * the weights in place, with the ones kept from before and with the training without that match; `restored` when the ones
 * kept came back, `kept` when the training replaced the weights. */
export type Training = {
  time: string;
  model: 'order' | 'play' | 'gesture';
  held: string;
  of: number;
  none: number;
  new: number;
  current?: number;
  previous?: number;
  restored?: boolean;
  kept: boolean;
};

/** The seconds a match's review (`match`, its folder) was worked in each tab, a run waited on left out. */
export type ReviewTime = { match: string; by: Record<'names' | 'questions' | 'match', number> };

/** By kind, how many films the match should have and the names of those missing or out of date. */
export type FilmCounts = Record<'players' | 'highlights', { total: number; stale: string[] }>;

/** Where the hosted page stands; `copiesStale` when the video's copies were made from other rallies than the review's now. */
export type Hosted = { chosen?: boolean; at: string | null; day?: string | null; error: string | null; behind: boolean; changes?: PageChange[] | null; copiesStale?: boolean };

declare global {
  interface Window {
    REVIEW?: ReviewData;
  }
}

export const review = window.REVIEW ?? null;

// The corrections saved as this page last sent them: the next ones go with it, refused ("stale") when another window saved
// some since. What other requests answer never moves it: this page does not show the other window's.
let seen = review?.seen;
// `seen` before each answer carrying corrections, by its id: undoing it comes back to it.
const before = new Map<string | undefined, string | undefined>();

/** A timeout, in frames; its team once the owner picked it. */
export interface Timeout {
  start: number;
  end: number;
  team: Group | null;
}

/** A timeout added at a frame, or one's team, bounds or removal. */
export type TimeoutChange = { frame: number } | { start: number; end: number; team: Group | null } | { start: number; end: number; removed: true };

/** What the review server tells after a request: the answers saved, those and the names not applied
 * yet, whether the identities and the pages were rebuilt, and the answer an undo removed. */
export interface Saved {
  answered?: number;
  seen?: string;
  pending?: number;
  changed?: boolean;
  namesPending?: boolean;
  toApply?: ToApply;
  corrections?: Partial<ReportChanges>;
  checked?: number[];
  restorable?: Record<string, Was>;
  rebuilt?: boolean;
  undone?: string | null;
  /** The user declined an answer joining two players of different names: nothing saved. */
  cancelled?: boolean;
  /** The names an answer would join because earlier answers say another player of its piece: nothing saved. */
  conflict?: string[];
  /** The match's new name, after a team's: the server is restarting on it. */
  renamed?: string;
  timeouts?: Timeout[];
  /** Why the match waits for the app's update, null when up to date. */
  due?: Due | null;
  /** The player's new card picture and look after a pick, null when the pages were built again. */
  person?: { photo: string; look?: Look | null } | null;
}

// The requests to the review server under way, by kind, for the page's indicator.
const running = { saving: 0, loading: 0 };
const listeners = new Set<() => void>();

async function tracked<T>(kind: keyof typeof running, request: Promise<T>): Promise<T> {
  running[kind] += 1;
  listeners.forEach((listener) => listener());
  try {
    return await request;
  } finally {
    running[kind] -= 1;
    listeners.forEach((listener) => listener());
  }
}

/** What the review server is doing for the user: saving, loading, or nothing (null). */
export const serverBusy = () => (running.saving ? 'saving' : running.loading ? 'loading' : null);

/** Calls `listener` whenever `serverBusy` may have changed; returns the unsubscribe. */
export function onServerBusy(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** The cards' pictures as they now are: the moments to pick, whether they are still out of date, why the new ones
 * failed, and each person's picture on the match page, by their key. */
export type Photos = Pick<ReviewData, 'photos' | 'photosPending' | 'photosError'> & { people: Record<string, string | null> };

export async function readPhotos(): Promise<Photos> {
  const response = await fetch('photos');
  if (!response.ok) {
    throw new Error(`photos:${response.status}`);
  }
  return (await response.json()) as Photos;
}

/** What stopped the server's last run, until dismissed: null without one, or without a server. */
export async function readFailure(): Promise<Failure | null> {
  try {
    const failure = (await (await fetch('failure')).json()) as Partial<Failure>;
    return failure.step && failure.error ? { step: failure.step, error: failure.error } : null;
  } catch {
    return null;
  }
}

export type Failure = { step: string; error: string };

/** What a copy of the match holds of the review: its rallies checked, the answers and corrections the other copy lacks,
 * the names it alone has. */
export type CopySide = { checked: number; changes: number; names: string[] };

/** The server's newer copy: the machine that sent it and when (`theirs`), when this machine's own last changed (`mine`),
 * what each holds that the other lacks (`differs`, once the server's is read), whether this machine changed the match
 * since its last copy. */
export type Claim = { machine: string; theirs: string | null; mine: string | null; differs?: { mine: CopySide; theirs: CopySide }; changed: boolean };

/** The match changed here and on another machine since this one's copy: null otherwise, or without a server. */
export async function readElsewhere(): Promise<Claim | null> {
  try {
    return (await (await fetch('sync')).json()) as Claim | null;
  } catch {
    return null;
  }
}

/** The commits the code lacks from its remote: how many (0 when up to date or unknown) and what they change, newest first. */
export type Late = { behind: number; changes: string[] };

export async function readBehind(): Promise<Late> {
  try {
    const found = (await (await fetch('/git')).json()) as Partial<Late> | null;
    return { behind: found?.behind ?? 0, changes: found?.changes ?? [] };
  } catch {
    return { behind: 0, changes: [] };
  }
}

/** The requests that may make films: made for the viewers, in the language the page is shown in. */
const FILMING: readonly string[] = ['films', 'film', 'highlights', 'host', 'hostAll'];

/** Sends an answer, a name, pictures marked as someone else, a team's name and colour, an undo or
 * the apply request to the review server. */
export async function post(
  path:
    | 'answer'
    | 'comment'
    | 'pick'
    | 'backup'
    | 'autoBackup'
    | 'timeout'
    | 'name'
    | 'odd'
    | 'undo'
    | 'apply'
    | 'sets'
    | 'host'
    | 'hostAll'
    | 'reports'
    | 'films'
    | 'film'
    | 'highlights'
    | 'cut'
    | 'separate'
    | 'end'
    | 'forget'
    | 'more'
    | 'repin'
    | 'team'
    | 'photo'
    | 'look'
    | 'failure'
    | 'stop'
    | 'sync/take'
    | 'sync/keep',
  body: object = {},
): Promise<Saved> {
  const corrects = path === 'answer' && 'changes' in body;
  const text = JSON.stringify(corrects && seen ? { ...body, seen } : FILMING.includes(path) ? { ...body, lang: i18n.language } : body);
  // An answer or a name sent as the page goes (a reload, the window closed) still lands: `keepalive` takes up to 64 kB.
  const keepalive = ['answer', 'comment', 'name'].includes(path) && text.length < 60_000;
  // No answer at all (the server stopped): said so.
  const response = await tracked('saving', fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: text, keepalive })).catch((error: unknown) => {
    throw Object.assign(error instanceof Error ? error : new Error(String(error)), { refused: 'network' });
  });
  // An answer joining two players of different names: saved only once the user confirms.
  // Else a refusal (the app updating): its reason below.
  const merging = response.status === 409 && ((await response.clone().json()) as { merges?: string[][]; conflict?: string[] });
  if (merging && (merging.merges || merging.conflict)) {
    const { merges = [], conflict } = merging;
    if (conflict) {
      return { conflict };
    }
    const list = new Intl.ListFormat(i18n.language, { type: 'conjunction' });
    if (await ask({ title: i18n.t('review.mergeTitle'), text: i18n.t('review.mergeWarn', { names: merges.map((m) => list.format(m)).join(' ; ') }), confirm: i18n.t('app.save') })) {
      return post(path, { ...body, force: true });
    }
    return { cancelled: true };
  }
  if (!response.ok) {
    // A refusal's reason (`explain`), when the server gives one.
    const said = (await response.json().catch(() => null)) as { error?: string } | null;
    throw Object.assign(new Error(`${path}: ${response.status}`), { refused: said?.error });
  }
  const saved = (await response.json()) as Saved;
  if (corrects) {
    before.set((body as { id?: string }).id, seen);
    seen = saved.seen ?? seen;
  } else if (path === 'undo' && saved.undone && saved.seen && before.get(saved.undone) === saved.seen) {
    // Not when another window saved some meanwhile: this page does not show them.
    seen = saved.seen;
  }
  return saved;
}

/** Whether the match was analysed again since the page came: its corrections name rallies and touches that are no more. */
export async function analysedAgain(): Promise<boolean> {
  try {
    const text = await (await fetch('review.js', { cache: 'no-store' })).text();
    const now = JSON.parse(text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1)) as ReviewData;
    return now.analysis !== review?.analysis;
  } catch {
    return false;
  }
}

/** A piece of track looking like a player, with its picture. */
export interface Found extends Piece {
  crop: string;
}

/** The pieces looking most like identity `identity` of `team`, not confirmed nor rejected yet. */
export async function lookAlikes(team: Group, identity: number): Promise<Found[]> {
  const response = await tracked('loading', fetch(`more?team=${team}&identity=${identity}`));
  if (!response.ok) {
    throw new Error(`more: ${response.status}`);
  }
  return (await response.json()) as Found[];
}

/** The piece of track holding `piece`, as a clip: its player's outline all along. */
export async function pieceClip(piece: Piece): Promise<Clip> {
  const response = await tracked('loading', fetch(`piece?track=${piece.track}&frame=${piece.frame}`));
  if (!response.ok) {
    throw new Error(`piece: ${response.status}`);
  }
  return (await response.json()) as Clip;
}

/** The named players ("TEAM:IDENTITY") nearest the ball at `frame`, nearest first: who likely made a touch of `type`
 * added there. */
export async function nearestPlayers(frame: number, type: string): Promise<string[]> {
  const response = await tracked('loading', fetch(`nearest?f=${frame}&type=${type}`));
  if (!response.ok) {
    throw new Error(`nearest: ${response.status}`);
  }
  return (await response.json()) as string[];
}

/** For each of a card's pieces (`pieceKey`), the other players ("TEAM:IDENTITY") with their chance to be in it, likeliest
 * first; every player for no card (`identity` null: a question's piece). */
export async function likeliest(owner: { team: Group; identity: number | null }, pieces: Piece[]): Promise<Record<string, [string, number][]>> {
  const card = owner.identity === null ? '' : `&identity=${owner.identity}`;
  const response = await fetch(`likely?team=${owner.team}${card}&p=${pieces.map(pieceKey).join(',')}`);
  if (!response.ok) {
    throw new Error(`likely: ${response.status}`);
  }
  return (await response.json()) as Record<string, [string, number][]>;
}

/** A piece's key in `odd`. */
export const pieceKey = (p: Piece) => `${p.track}:${p.frame}`;

/** Pieces marked as someone else, with the player (`team:identity`) they were said to be, kept up
 * to date by every picture strip. */
export const marked = new Map(Object.entries(review?.odd ?? {}));

/** How many of `pieces` are marked as someone else without saying who. */
export const unsaidOf = (pieces: Piece[], marks: Map<string, string | null> = marked) => pieces.filter((piece) => marks.get(pieceKey(piece)) === null).length;

/** Whether every picture of a player is marked as someone else: no one left to propose. */
export const allMarked = (p: { pieces: Piece[] }) => p.pieces.length > 0 && p.pieces.every((piece) => marked.has(pieceKey(piece)));
