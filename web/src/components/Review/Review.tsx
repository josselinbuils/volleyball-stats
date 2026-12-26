import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, CircleOff, CirclePause, HelpCircle, ListChecks, Maximize, Minimize, PenLine, Scissors, Square, Undo2, UserX, Users } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { explain, type Explained, refusedFor } from '@/lib/errors';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Behind } from '@/components/Behind';
import { ReportsNotice } from '@/components/ReportsNotice';
import { useReviewReports } from '@/lib/reports';
import { ClubBar } from '@/components/ClubBar';
import { matchTitle } from '@/components/Header/helpers/title';
import { Swatch } from '@/components/Swatch';
import { Tip } from '@/components/Tip';
import { clock, useFormat } from '@/lib/format';
import { groupName, match, rallies, teamColor, teamRing, type Group } from '@/lib/match';
import {
  readElsewhere,
  readFailure,
  type Claim,
  type Failure,
  allMarked,
  post,
  review,
  type Conflict,
  type Backup,
  type Edit,
  type FilmCounts,
  type Hosted,
  type Named,
  type Question,
  type ReportChanges,
  type Saved,
  type Suggestion,
  type Timeout,
  type TimeoutChange,
  type ToApply,
  type Was,
} from '@/lib/review';
import { Status } from '@/components/Review/Status';
import { ClipVideo } from '@/components/Review/ClipVideo';
import { Pictures } from '@/components/Review/Pictures';
import { PictureRow } from '@/components/Review/PictureRow';
import { Conflicts } from '@/components/Review/Conflicts';
import { PieceConflict } from '@/components/Review/PieceConflict';
import { RunFailure } from '@/components/Review/RunFailure';
import { ReviewIntro } from '@/components/Review/ReviewIntro';
import { Elsewhere } from '@/components/Review/Elsewhere';
import { PlayerSelect } from '@/components/Review/PlayerSelect';
import { sameName } from '@/components/Review/helpers/players';
import { useWhoFirst } from '@/components/Review/helpers/useWhoFirst';
import { Names } from '@/components/Review/Names';
import { MatchTab } from '@/components/Review/MatchTab';
import { JobProgress } from '@/components/JobProgress';
import { Tasks } from '@/components/Tasks';
import { startUpdate, UpdateProgress, type Due } from '@/components/Update';
import { firstStep, matchFinished, pageSpans, unwarnedReports } from '@/components/Review/helpers/report';
import { ACTIONS, ReviewHeader, type Action } from '@/components/Review/ReviewHeader';
import { ReviewTabs } from '@/components/Review/ReviewTabs';
import { Rules } from '@/components/Review/Rules';
import { windowTitle } from '@/lib/appServer';
import { VideoButton } from '@/components/VideoButton';
import { useFullscreen } from '@/hooks/useFullscreen';
import { useKeydown } from '@/hooks/useKeydown';
import { useAppUpdate } from '@/components/Review/hooks/useAppUpdate';
import { useLeave } from '@/components/Review/hooks/useLeave';
import { useAppDown } from '@/components/Review/hooks/useAppDown';
import { fate, forget, keepNote, keptNotes, readKept } from '@/components/Review/helpers/kept';
import { did } from '@/components/Review/helpers/did';
import { useReviewTime } from '@/components/Review/hooks/useReviewTime';
import { workedRally } from '@/components/Review/helpers/beat';
import { runGoing, useRunProgress } from '@/components/Review/hooks/useRunProgress';
import { Spinner } from '@/components/ui/spinner';
import { combined, covered, keyName, pressable, typing } from '@/lib/keys';
import { charactersOn, useShortcuts } from '@/components/Review/helpers/shortcuts';
import { Shortcuts } from '@/components/Review/Shortcuts';
import { cn } from '@/lib/utils';

/** A key's name on what it does, none where there is no keyboard. */
const KBD = 'rounded border px-1.5 font-sans text-xs text-muted-foreground max-sm:hidden pointer-coarse:hidden';
const NOTICE_MS = 4000;
/** An answer given by its key shows its button picked at least this long, the save often too fast to see it. */
const PICKED_MS = 250;

/** An answer's key while a field holds the focus, hidden: it would be typed there. */
const KEY_OFF = '[body:has(:is(input:not([type=checkbox],[type=radio]),textarea,select):focus)_&]:invisible';
const ELSEWHERE_EVERY_MS = 60_000;
type Tab = 'questions' | 'names' | 'match' | 'rules';
/** The page's rallies, by the key the review checks them by. */
const keys = rallies.map((r) => r.key ?? Math.round(r.start * match.fps));
// The tab survives the reload that applies the answers.
const HASHES: Record<Tab, string> = { names: '', questions: '#questions', match: '#match', rules: '#rules' };

/** The review: the players' names, then the identity step's doubts one at a time, answered on the
 * video and shown with the names given. */
export function Review({
  width,
  height,
  answered: before,
  pending: waiting,
  changed,
  namesPending: renamed,
  toApply,
  corrections: savedCorrections,
  checked: savedChecked,
  restorable: savedRestorable = {},
  comments: savedComments,
  picks: savedPicks,
  unsure = [],
  said = [],
  timeouts: savedTimeouts,
  questions: initial,
  players,
  roster: listed,
  conflicts,
  hosted,
  fetched,
  backup: savedBackup,
  films: savedFilms,
  filmsError,
  due: wasDue = null,
  updating = false,
  running,
}: {
  width: number;
  height: number;
  answered: number;
  pending: number;
  changed: boolean;
  namesPending: boolean;
  toApply: ToApply;
  corrections: Partial<ReportChanges>;
  comments: Record<number, string>;
  picks: number[];
  unsure?: number[];
  said?: number[];
  timeouts: Timeout[];
  checked: number[];
  restorable?: Record<string, Was>;
  questions: Question[];
  players: Named[];
  roster: [Suggestion[], Suggestion[]];
  conflicts: Conflict[];
  hosted?: Hosted | null;
  fetched?: { at: string; count: number; error: string | null } | null;
  backup?: Backup | null;
  films?: FilmCounts;
  filmsError?: string | null;
  /** Why the match waits for the app's update, null when up to date. */
  due?: Due | null;
  /** The app's update runs: the review waits for it. */
  updating?: boolean;
  /** The request whose run goes on the server, the page opened meanwhile: the review follows it. */
  running?: string;
}) {
  const { t } = useTranslation();
  const { off } = useShortcuts();
  const f = useFormat();
  const [questions, setQuestions] = useState(initial);
  const [answered, setAnswered] = useState(before);
  // What an apply would take in: answers not applied yet, answers and names changed since, each part.
  const [pending, setPending] = useState({ answers: waiting, changed, names: renamed, items: toApply ?? [] });
  const [corrections, setCorrections] = useState(savedCorrections);
  const [checked, setChecked] = useState(savedChecked);
  const [restorable, setRestorable] = useState(savedRestorable);
  // Every rally checked: only the questions that teach the next matches are left.
  const reviewed = matchFinished(keys, checked, 0);
  const [comments, setComments] = useState(savedComments);
  const [picks, setPicks] = useState(() => new Set(savedPicks));
  const [timeouts, setTimeouts] = useState(savedTimeouts);
  const [due, setDue] = useState(wasDue);
  const onSaved = (saved: Saved) => {
    if (saved.due !== undefined) {
      setDue(saved.due);
    }
    if (saved.corrections !== undefined) {
      setCorrections(saved.corrections);
    }
    if (saved.checked !== undefined) {
      setChecked(saved.checked);
    }
    if (saved.restorable !== undefined) {
      setRestorable(saved.restorable);
    }
    if (saved.answered !== undefined) {
      setAnswered(saved.answered);
    }
    if (saved.pending !== undefined) {
      setPending({ answers: saved.pending, changed: saved.changed ?? false, names: saved.namesPending ?? false, items: saved.toApply ?? [] });
    }
  };
  const films = savedFilms ?? { players: { total: 0, stale: [] }, highlights: { total: 0, stale: [] } };
  const [busy, setBusy] = useState<Action | 'update' | null>(updating ? 'update' : running ? (ACTIONS.find((a) => a === running) ?? 'apply') : null);
  const [showOther, setShowOther] = useState(false);
  // The names the cards list: the teams' panel changes them.
  const [roster, setRoster] = useState(listed);
  // A save that failed: true, or the server's reason when it refused (an undo after a restart).
  const [error, setError] = useState<boolean | (Explained & { stale?: boolean; network?: boolean })>(false);
  // Corrections a page left unsaved before the match was analysed again: said once, they name rallies that are no more.
  useEffect(() => {
    const left = readKept(match.name);
    if (left && fate(left, savedCorrections, review?.built, review?.analysis) === 'gone') {
      forget(match.name);
      setError({ text: t('review.keptGone'), detail: null, log: false });
    }
  }, []);
  const [failure, setFailure] = useState<Failure | null>(null);
  useEffect(() => {
    void readFailure().then(setFailure);
  }, []);
  const [elsewhere, setElsewhere] = useState<Claim | null>(null);
  // Another machine may send a newer copy while this page is open: a push here then finds it.
  useEffect(() => {
    const read = () => void readElsewhere().then(setElsewhere);
    read();
    const timer = setInterval(read, ELSEWHERE_EVERY_MS);
    return () => clearInterval(timer);
  }, []);
  // What the last action did, shown for NOTICE_MS.
  const [notice, setNotice] = useState<string | null>(null);
  useEffect(() => {
    if (!notice) {
      return;
    }
    const timer = window.setTimeout(() => setNotice(null), NOTICE_MS);
    return () => window.clearTimeout(timer);
  }, [notice]);
  const [given, setGiven] = useState(() => new Map(players.map((p) => [`${p.team}:${p.identity}`, { name: p.name ?? '', jersey: p.jersey === null ? '' : String(p.jersey) }])));
  // A player whose pictures are all someone else's needs no name.
  const toName = players.filter((p) => !allMarked(p));
  // The cards whose name was edited or saved since the page came: the others keep the name proposed, given by the next apply.
  const [decided, setDecided] = useState<Set<string>>(() => new Set());
  const proposals = toName.flatMap((p) => {
    const key = `${p.team}:${p.identity}`;
    return p.proposed && !decided.has(key) && !given.get(key)?.name.trim() ? [{ team: p.team, identity: p.identity, name: p.proposed.name, jersey: p.proposed.jersey ?? p.read }] : [];
  });
  const named =
    toName.filter((p) => {
      const g = given.get(`${p.team}:${p.identity}`);
      return g && (g.name.trim() || g.jersey);
    }).length + proposals.length;
  const nameOf = (team: Group, n: number) => given.get(`${team}:${n}`)?.name.trim() || proposals.find((p) => p.team === team && p.identity === n)?.name || null;
  // The players with the jersey numbers saved since the page loaded.
  const current = players.map((p) => ({ ...p, jersey: Number(given.get(`${p.team}:${p.identity}`)?.jersey) || null }));
  const clipTime = useRef(0);
  // The questions answered here, last on top, to bring back on undo.
  const [done, setDone] = useState<Question[]>([]);
  // A proposed player whose pictures are all marked as someone else is no longer offered, nor a
  // namesake of a player offered before; whether two players are one makes no sense with such a
  // player, or once both carry the same name: that question goes.
  const at = (q: Question, k: number) => ({ team: q.team, identity: q.choices[k].identity });
  // The viewers' reports are handled in the match tab.
  const open = questions.filter((q) => q.kind !== 'report' && !(q.kind === 'merge' && (q.choices.some(allMarked) || sameName(at(q, 0), at(q, 1), nameOf))));
  const question = open[0];
  const reports = unwarnedReports(questions.filter((q) => q.kind === 'report'));
  const matchDone = matchFinished(keys, checked, reports.length);
  // Opened on the first step with something left (the owner, 12 Dec), a tab's own address first; without players, no tabs.
  const [tab, setTab] = useState<Tab>(
    () =>
      (Object.keys(HASHES) as Tab[]).find((k) => HASHES[k] && HASHES[k] === location.hash) ??
      (players.length > 0 ? firstStep({ names: named < toName.length, questions: open.length > 0, match: !matchDone }) : 'names'),
  );
  // The viewers' reports this page loaded, by key: those come since are offered to show.
  const shownReports = useMemo(() => new Set(initial.filter((q) => q.kind === 'report').flatMap((q) => q.id.replace(/^report:/, '').split('+'))), [initial]);
  const reported = useReviewReports(shownReports);
  // Rallies whose corrections are not saved yet: leaving saves them first.
  const [unsaved, setUnsaved] = useState(0);
  const flush = useRef<(() => Promise<boolean>) | null>(null);
  const { mayLeave, leaving, leave } = useLeave(
    () => flush.current?.() ?? Promise.resolve(true),
    unsaved > 0,
    () => forget(match.name),
  );
  const matchTime = useRef(0);
  // The owner's time on the review, measured (`review_time.py`).
  useReviewTime(tab, () => (tab === 'match' ? { at: matchTime.current, rally: workedRally(pageSpans(rallies, match.fps), matchTime.current) } : null), busy !== null);
  const show = async (next: Tab) => {
    if (next !== tab && !(await mayLeave())) {
      return;
    }
    leaving.current = false;
    setTab(next);
    history.replaceState(null, '', HASHES[next] || location.pathname);
  };
  // A failure's words: the server's reason when it refused (the app updating, an undo after a restart).
  const why = (thrown: unknown) => {
    const refused = (thrown as { refused?: string } | null)?.refused;
    // Another window saved since: this one's corrections would replace its (review_server's `post_answer`).
    if (refused === 'stale') {
      return { text: t('review.stale'), detail: null, log: false, stale: true };
    }
    return refused ? { ...explain(t, refused), network: refused === 'network' } : true;
  };
  // A save's failure shows under the header until one goes through: whether it did.
  const attempt = async (action: () => Promise<unknown>) => {
    try {
      await action();
      setError(false);
      return true;
    } catch (thrown) {
      setError(why(thrown));
      return false;
    }
  };
  // The match tab's saves go one after the other, each with all the corrections: a later one never lands first.
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const inLine = <T,>(action: () => Promise<T>): Promise<T> => {
    const next = queue.current.then(action);
    queue.current = next.catch(() => undefined);
    return next;
  };
  // Two saves in one millisecond keep their own ids.
  const lastEdit = useRef(0);
  // A report marked handled, with the corrections as they stand; a record to confirm said wrong (`wrong`), its reading off.
  const handled = (report: Question, changes: ReportChanges, wrong = false) =>
    inLine(() =>
      attempt(async () => {
        const saved = await post('answer', wrong ? { id: report.id, choice: 'wrong' } : { id: report.id, choice: 'report', changes });
        setDone((d) => [...d, report]);
        setQuestions((qs) => qs.filter((q) => q.id !== report.id));
        onSaved(saved);
      }),
    );
  // Corrections saved from the match tab, about no question, rallies checked or unchecked with them: the reports of a rally
  // checked are handled.
  const saveEdit = (body: Edit) =>
    inLine(() =>
      attempt(async () => {
        lastEdit.current = Math.max(Date.now(), lastEdit.current + 1);
        onSaved(await post('answer', { id: `edit:${lastEdit.current}`, choice: 'report', ...body }));
        const on = new Set(body.checked ?? []);
        setQuestions((qs) => qs.filter((q) => !(q.kind === 'report' && q.rally != null && on.has(q.rally))));
      }),
    );
  // Shown at once: the editor starting again from `comments` must not lose one being saved. Kept in the browser until it is:
  // one written while a run goes is sent once it ends (`busy`).
  const saveComment = async (rally: number, text: string) => {
    keepNote(match.name, rally, text);
    setComments(({ [rally]: _, ...others }) => (text ? { ...others, [rally]: text } : others));
    if (busyNow.current !== null) {
      return true;
    }
    const saved = await attempt(() => post('comment', { rally, text }));
    // Not one written since.
    if (saved && keptNotes(match.name)[rally] === text) {
      keepNote(match.name, rally, null);
    }
    return saved;
  };
  const busyNow = useRef(busy);
  busyNow.current = busy;
  const sendNotes = () => Object.entries(keptNotes(match.name)).forEach(([rally, text]) => void saveComment(Number(rally), text));
  useEffect(() => {
    if (busy === null) {
      sendNotes();
    }
  }, [busy]);

  const [backup, setBackup] = useState(savedBackup);
  const [backingUp, setBackingUp] = useState(false);
  const backUp = async () => {
    setBackingUp(true);
    // The server answers with the copy's time or failure.
    await attempt(async () => setBackup((await post('backup')) as unknown as Backup));
    setBackingUp(false);
  };
  const setAutoBackup = (on: boolean) => attempt(async () => setBackup((await post('autoBackup', { on })) as unknown as Backup));

  const savePick = async (frame: number, picked: boolean) => {
    const put = (on: boolean) =>
      setPicks((all) => {
        const out = new Set(all);
        if (on) {
          out.add(frame);
        } else {
          out.delete(frame);
        }
        return out;
      });
    put(picked);
    if (!(await attempt(() => post('pick', { frame, picked })))) {
      // Back to what is saved.
      put(!picked);
    }
  };

  const saveTimeout = (change: TimeoutChange) =>
    attempt(async () => {
      const saved = await post('timeout', change);
      if (saved.timeouts) {
        setTimeouts(saved.timeouts);
      }
      onSaved(saved);
    });

  // An answer on a piece earlier answers give to another player, to settle.
  const [conflict, setConflict] = useState<{ names: string[]; choice: string; extra: object; at: number } | null>(null);
  // The answer being sent: its button shows a loader, and no other answer goes until it is saved.
  const [answering, setAnswering] = useState<string | null>(null);
  const sending = useRef(false);
  const answer = async (choice: string, extra: object = {}, byKey = false, at = clipTime.current) => {
    if (!question || sending.current) {
      return;
    }
    // A cut falls where the clip stands when asked (`at`), playing or paused, inside the outlined piece.
    if (choice === 'cut' && !(at > question.clip.start && at < question.clip.end)) {
      setNotice(t('review.cutWhere'));
      return;
    }
    sending.current = true;
    setAnswering(choice);
    const seen = byKey && new Promise((resolve) => setTimeout(resolve, PICKED_MS));
    try {
      // For the review's time log only (`review_time.save_event`): why a touch is asked and whether its proposal was kept.
      const proposal = question.kind === 'touch' ? { reason: question.reason, proposed: question.proposed == null ? null : `player:${question.team}:${question.proposed}` } : {};
      const saved = await post('answer', { id: question.id, choice, ...extra, ...proposal, ...(choice === 'cut' ? { at } : {}) });
      await seen;
      if (saved.cancelled) {
        return;
      }
      if (saved.conflict) {
        setConflict({ names: saved.conflict, choice, extra, at });
        return;
      }
      if (choice === 'cut') {
        setNotice(t('review.cutDone', { at: clock(at) }));
      }
      setDone((d) => [...d, question]);
      setQuestions((qs) => qs.filter((q) => q.id !== question.id));
      onSaved(saved);
      setShowOther(false);
      setError(false);
    } catch (thrown) {
      setError(why(thrown));
    } finally {
      sending.current = false;
      setAnswering(null);
    }
  };

  const {
    progress,
    setProgress,
    watch: watchRun,
    follow: followRun,
  } = useRunProgress(running, leave, (failed) => {
    setBusy(null);
    setFailure(failed);
  });
  const reload = async (path: Action, body: object = {}) => {
    setBusy(path);
    const poll = watchRun();
    try {
      // An apply gives the names proposed still shown.
      const saved = await post(path, path === 'apply' && proposals.length > 0 ? { ...body, names: proposals } : body);
      poll();
      // An answer not applied yet comes back without rebuilding anything.
      const last = done[done.length - 1];
      if (path === 'undo' && !saved.rebuilt && last?.id === saved.undone) {
        setQuestions((qs) => [last, ...qs]);
        setDone((d) => d.slice(0, -1));
        onSaved(saved);
        setBusy(null);
        leaving.current = false;
        return;
      }
      leave();
    } catch (thrown) {
      poll();
      // The request lost (the network, the browser) while the server runs it: its end is waited for, not called a failure.
      if ((thrown as { refused?: string } | null)?.refused === 'network' && (await runGoing())) {
        followRun();
        return;
      }
      leaving.current = false;
      setProgress(null);
      setBusy(null);
      // A step that failed is told whole, with its log (the server's answer names its last line only).
      const failed = refusedFor((thrown as { refused?: string } | null)?.refused) ? null : await readFailure();
      setFailure(failed);
      setError(failed ? false : why(thrown));
    }
  };

  // The run's step the owner stops: what it made is kept.
  const [stopped, setStopped] = useState<string | null>(null);
  const stop = async (step: string) => {
    setStopped(step);
    try {
      await post('stop');
    } catch (thrown) {
      setStopped(null);
      setError(why(thrown));
    }
  };

  const { update, updateError, setUpdateError, follow: followUpdate } = useAppUpdate(updating, setBusy, leave);
  const startOne = async () => {
    if (!(await mayLeave())) {
      return;
    }
    setBusy('update');
    const started = await startUpdate(t, 1, true);
    if (started === null) {
      followUpdate();
      return;
    }
    setBusy(null);
    setUpdateError(started === 'cancelled' ? null : started);
  };

  const split = async ({ team, identity }: Conflict) => {
    if (!(await mayLeave())) {
      return;
    }
    try {
      await post('separate', { team, identity });
      await reload('apply');
    } catch (thrown) {
      setError(why(thrown));
    }
  };
  const saveEnd = async (time: string) => {
    if (!(await mayLeave())) {
      return;
    }
    try {
      await post('end', { time });
      await reload('apply');
    } catch (thrown) {
      setError(why(thrown));
    }
  };

  // The answers' buttons, first to last: the keys 1, 2, 3… answer them.
  const skip = { icon: <HelpCircle aria-hidden />, label: t('review.skip'), choice: 'skip' };
  const notPlay = { icon: <CirclePause aria-hidden />, label: t('review.notPlay'), choice: 'not_play' };
  const choices: { icon: React.ReactNode; label: string; choice: string }[] = !question
    ? []
    : question.kind === 'rally'
      ? [{ icon: <Check aria-hidden />, label: t('review.isRally'), choice: 'rally' }, notPlay, skip]
      : question.kind === 'touch'
        ? [
            ...(question.proposed != null
              ? [
                  {
                    icon: <Check aria-hidden />,
                    label: t('review.touchProposed', { name: nameOf(question.team, question.proposed) ?? t('player', { n: question.proposed }) }),
                    choice: `player:${question.team}:${question.proposed}`,
                  },
                ]
              : []),
            { icon: <CircleOff aria-hidden />, label: t(question.reason === 'ace' ? 'review.aceNobody' : 'review.nobody'), choice: 'nobody' },
            notPlay,
            skip,
          ]
        : question.kind === 'piece'
          ? [{ icon: <UserX aria-hidden />, label: t('review.notPlayer'), choice: 'not_player' }, { icon: <Scissors aria-hidden />, label: t('review.cut'), choice: 'cut' }, skip]
          : [{ icon: <Check aria-hidden />, label: t('review.same'), choice: 'same' }, { icon: <Users aria-hidden />, label: t('review.different'), choice: 'different' }, skip];
  const block = useRef<HTMLDivElement>(null);
  const whoField = useRef<HTMLLabelElement>(null);
  useKeydown((event) => {
    // A dialog over the question (which copy, a confirmation) takes the keys: none answers behind it. A key held answers once.
    if (combined(event) || event.repeat || !question || busy || conflict || tab !== 'questions' || covered()) {
      return;
    }
    if (typing(event.target)) {
      return;
    }
    const picked = charactersOn() && choices[Number(keyName(event)) - 1];
    if (picked) {
      event.preventDefault();
      void answer(picked.choice, {}, true);
      return;
    }
    // A letter goes to the player field, typed there by the browser once focused; Enter goes there too, but from a button it presses.
    const field = whoField.current?.control;
    if (field && ((charactersOn() && /^\p{L}$/u.test(event.key)) || (event.key === 'Enter' && !pressable(event)))) {
      if (event.key === 'Enter') {
        event.preventDefault();
      }
      field.focus();
    }
  });
  // A button clicked for the last question keeps no focus: Enter would press it again for this one.
  const asking = question?.id;
  useEffect(() => {
    if (document.activeElement instanceof HTMLButtonElement && block.current?.contains(document.activeElement)) {
      document.activeElement.blur();
    }
  }, [asking]);

  // The question fills the screen, no card: the video as high as the screen, the question and its answers right beside it.
  const [full, toggleFull] = useFullscreen(block);
  const appAnswered = () => setError((e) => (e !== true && e && e.network ? false : e));
  // The app restarting: said by the badge, its saves sent again once it is back; gone for good, said here.
  const down = useAppDown(() => {
    appAnswered();
    void flush.current?.();
    sendNotes();
    setNotice(t('review.appBack'));
  });
  const shownError = down === 'restarting' && error !== true && error && error.network ? false : error || (down === 'gone' && { ...explain(t, 'network'), network: true });
  // The match analysed again under the page: its rallies and touches would no longer be those corrected.
  const frozen = busy === 'update' || busy === 'sets';
  const failed = shownError && (
    <ErrorNote
      {...(shownError === true ? {} : shownError)}
      action={
        shownError !== true &&
        shownError.stale && (
          <Button size="sm" variant="outline" onClick={leave}>
            {t('review.reload')}
          </Button>
        )
      }
      className="rounded-lg border border-destructive px-3 py-2 text-sm"
    />
  );
  // Who the field lists first.
  const first = useWhoFirst(question);
  // Above the video, or in full screen atop the answers.
  const who = question && (question.kind === 'piece' || question.kind === 'touch') && (
    <label ref={whoField} className={cn('grid gap-1 text-sm font-medium', !full && 'max-w-md')}>
      {t('review.whoIs')}
      {/* Not focused from the start: the answers' keys work until the field is picked. */}
      <span className="group relative block">
        <PlayerSelect
          key={question.id}
          // Both teams: the touch's team, or for an ace the side the ball lands on, is only a guess.
          players={current}
          nameOf={nameOf}
          likely={first.likely}
          chances={first.chances}
          value=""
          empty={t('review.pickPlayer')}
          label={t('review.whoIs')}
          className="w-full"
          // Escape leaves the field: the answers' keys work from there.
          onDone={() => (document.activeElement as HTMLElement | null)?.blur()}
          onChange={(who) => who && void answer(`player:${who}`)}
        />
        <kbd aria-hidden className={cn(KBD, 'pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 group-focus-within:hidden')}>
          ↵
        </kbd>
      </span>
    </label>
  );
  const note = question && <p className="text-sm text-muted-foreground">{t(question.reason === 'ace' ? 'review.aceNote' : `review.${question.kind}Note`)}</p>;
  // As tall as the column's width allows, up to a third of the screen in full screen: what tells the player.
  const crops = question && question.crops.length > 0 && <PictureRow crops={question.crops} max={full ? '45vh' : '20rem'} label={t('review.outlined')} />;
  // The answers' buttons at their labels' width, wrapping; one under the other in the column beside the video.
  const answers = question && (
    <div className="grid gap-3">
      <div className="flex flex-wrap gap-2 *:grow lg:grid lg:grid-cols-1">
        {choices.map((c, k) => (
          <AnswerButton key={c.choice} {...c} hint={off ? undefined : String(k + 1)} answering={answering} onAnswer={(choice) => void answer(choice)} />
        ))}
      </div>
      {question.kind === 'piece' && <p className="m-0 text-sm text-muted-foreground">{t('review.cutNote')}</p>}
    </div>
  );
  // A merge's two players' pictures.
  const pictures =
    question?.kind === 'merge' ? (
      <>
        {question.choices.map((c) => (
          <div key={c.identity} className="grid gap-2 rounded-lg border bg-card p-3">
            <Pictures
              crops={c.crops}
              pieces={c.pieces}
              order={c.order}
              owner={{ team: question.team, identity: c.identity }}
              players={current}
              nameOf={nameOf}
              onSaved={onSaved}
              onError={(thrown) => setError(why(thrown))}
            />
            <p className="m-0 text-sm font-medium">{nameOf(question.team, c.identity) ?? t('player', { n: c.identity })}</p>
          </div>
        ))}
      </>
    ) : (
      crops
    );
  // Over the video, under the question: the player proposed (the only answer that changes from one question to the next), then
  // the answer given, seen a moment without looking at the buttons. Not on a phone: the buttons are right under its small video.
  const shownAnswer = choices.find((c) => c.choice === answering) ?? (question?.kind === 'touch' && question.proposed != null ? choices[0] : undefined);
  const picked = shownAnswer?.choice === answering;
  const under = shownAnswer && (
    <span className={cn('inline-flex items-center gap-2 rounded-md px-2 py-0.5 max-sm:hidden', picked && 'bg-primary text-primary-foreground')}>
      {!off && <kbd className={cn(KBD, KEY_OFF, 'border-current text-current')}>{choices.indexOf(shownAnswer) + 1}</kbd>}
      {shownAnswer.label}
    </span>
  );
  // The question, atop the card and over the video: the eyes stay on it.
  const asked = question && {
    team: question.kind !== 'rally' && question.reason !== 'ace' ? question.team : undefined,
    parts: [
      question.kind === 'piece'
        ? t('review.who')
        : question.kind === 'touch'
          ? t(question.reason === 'ace' ? 'review.aceQuestion' : 'review.touchQuestion')
          : question.kind === 'rally'
            ? t('review.rallyQuestion')
            : t('review.mergeQuestion', { a: question.choices[0].identity, b: question.choices[1].identity }),
    ],
  };
  const video = question && (
    <ClipVideo
      key={`${question.id}${showOther}`}
      clip={showOther && question.other ? question.other : question.clip}
      width={width}
      height={height}
      timeRef={clipTime}
      pageKeys
      caption={asked && { ...asked, under }}
      extra={
        <>
          <Shortcuts tab="questions" />
          {document.fullscreenEnabled && (
            <VideoButton label={t(full ? 'review.exitFullScreen' : 'review.fullScreen')} onClick={toggleFull}>
              {full ? <Minimize aria-hidden /> : <Maximize aria-hidden />}
            </VideoButton>
          )}
        </>
      }
    />
  );
  // Atop the card, or in full screen atop the column beside the video.
  const header = question && (
    <CardHeader className={cn(full && 'px-0')}>
      <CardTitle className="flex items-center gap-2">
        <h2 className="flex grow items-center gap-2 text-lg font-semibold">
          {asked?.team && <Swatch color={teamColor(asked.team)} ring={teamRing(asked.team)} />}
          {asked?.parts}
        </h2>
        {/* In full screen, no page header: what is left and the undo here. */}
        {full && (
          <>
            <span className="shrink-0 text-sm font-normal text-muted-foreground tabular-nums">{t('review.questionsLeft', { count: open.length })}</span>
            <Tip label={t('review.undo')}>
              <Button
                variant="ghost"
                size="icon"
                aria-label={busy === 'undo' ? t('review.undoing') : t('review.undo')}
                busy={busy === 'undo'}
                disabled={!answered || busy !== null}
                onClick={() => void mayLeave().then((yes) => yes && void reload('undo'))}
              >
                <Undo2 aria-hidden />
              </Button>
            </Tip>
          </>
        )}
      </CardTitle>
      <CardDescription>
        {(question.kind === 'touch'
          ? [question.reason !== 'ace' && groupName(t, question.team), t(`types.${question.action}`), clock(question.time ?? 0), t(`review.touchWhy.${question.reason}`)]
          : question.kind === 'rally'
            ? [question.set && t('set', { n: question.set }), clock(question.time ?? 0), f.secs(question.seconds), t('review.rallyWhy')]
            : [groupName(t, question.team), t('review.atStake', { s: f.secs(question.seconds) }), question.contacts > 0 && t('touchesN', { count: question.contacts })]
        )
          .filter(Boolean)
          .join(' · ')}
      </CardDescription>
    </CardHeader>
  );
  // The two players' clips of a merge.
  const shows = question?.kind === 'merge' && (
    <div className="flex flex-wrap gap-2">
      {question.choices.map((c, k) => (
        <Button key={c.identity} variant={showOther === (k === 1) ? 'default' : 'outline'} size="sm" onClick={() => setShowOther(k === 1)}>
          {nameOf(question.team, c.identity) ? t('review.showNamed', { name: nameOf(question.team, c.identity) }) : t('review.show', { n: c.identity })}
        </Button>
      ))}
    </div>
  );
  // Where to go once the questions are done: the next step with something left.
  const next: Tab | null = !matchDone ? 'match' : toName.length > 0 && named < toName.length ? 'names' : null;
  const title = matchTitle(t) ?? match.name;
  useEffect(() => {
    document.title = windowTitle(`${t('review.title')} · ${title}`);
  }, [t, title]);
  return (
    <>
      <ClubBar club={match.club} />
      <Status notice={notice} restarting={down === 'restarting'} />
      <Tasks />
      <main className="mx-auto grid w-full max-w-6xl grid-cols-[minmax(0,1fr)] gap-4 px-4 pt-6 pb-16 max-sm:pt-5">
        <ReviewHeader
          title={title}
          answered={answered}
          reported={reported.elsewhere}
          hosted={hosted}
          backup={backup}
          backingUp={backingUp}
          onBackup={() => void backUp()}
          onAutoBackup={(on) => void setAutoBackup(on)}
          fetched={fetched}
          filmsError={filmsError}
          films={films}
          pending={proposals.length > 0 && !pending.names ? { ...pending, names: true, items: [...pending.items, ['names', null]] } : pending}
          busy={busy}
          run={(action, body) =>
            void mayLeave().then((yes) => {
              if (yes) {
                void reload(action, body);
              }
            })
          }
          mayLeave={mayLeave}
          due={due}
          onUpdate={() => void startOne()}
          here={
            tab === 'match'
              ? {
                  at: () => matchTime.current,
                  onEnd: (time) => void saveEnd(time),
                  sets: review?.sets ?? ['0:00'],
                  onSet: (change) =>
                    void mayLeave().then((yes) => {
                      if (yes) {
                        void reload('sets', change);
                      }
                    }),
                }
              : undefined
          }
          onFailed={(error) => {
            leaving.current = false;
            setError(explain(t, error));
          }}
        />
        {progress && (
          <div className="flex items-end gap-3 px-1">
            <JobProgress
              label={t('review.applying')}
              fraction={progress.fraction}
              step={t('review.stepOf', { n: progress.n, of: progress.of })}
              part={progress.part}
              left={progress.left}
              elapsed={progress.elapsed}
              late={progress.late}
              task="review"
              className="min-w-0 flex-1"
            >
              {t(`review.step.${progress.step}`)}
              {progress.stage && ` · ${t(`review.stage.${progress.stage}`, { defaultValue: progress.stage })}`}
            </JobProgress>
            {progress.stops && (
              <Button variant="outline" size="sm" busy={stopped === progress.step} onClick={() => void stop(progress.step)}>
                <Square aria-hidden />
                {t('app.stop')}
              </Button>
            )}
          </div>
        )}
        {update && <UpdateProgress job={update} className="px-1" />}
        {updateError && <ErrorNote {...updateError} className="px-1" />}
        {players.length > 0 && <ReviewTabs tab={tab} show={show} named={named} players={toName.length} questions={open.length} reports={reports.length} matchDone={matchDone} />}
        {/* The Match tab's sits by its bar (`MatchTimeline`), in full screen too. */}
        {tab !== 'match' && (
          <p className="px-1 text-muted-foreground">
            {t({ names: 'review.namesIntro', questions: reviewed ? 'review.introReviewed' : 'review.intro', rules: 'review.rulesIntro' }[tab])}
            {tab === 'names' && ` ${t('review.oddHint')}`}
            {tab === 'names' && <Shortcuts tab="names" />}
          </p>
        )}
        <ReviewIntro />
        <Conflicts conflicts={conflicts} width={width} height={height} players={current} nameOf={nameOf} onSplit={split} />
        {!full && failed}
        <Behind />
        <ReportsNotice count={reported.fresh} mayLeave={mayLeave} />
        {elsewhere && <Elsewhere claim={elsewhere} onKept={() => setElsewhere(null)} />}
        {failure && (
          <RunFailure
            failure={failure}
            onClose={() => {
              setFailure(null);
              void post('failure').catch(() => {});
            }}
          />
        )}
        {conflict && question && (
          <PieceConflict
            names={conflict.names}
            chosen={
              conflict.choice.startsWith('player:')
                ? nameOf(Number(conflict.choice.split(':')[1]) as Group, Number(conflict.choice.split(':')[2]))
                : nameOf(question.team, question.choices[Number(conflict.choice)]?.identity)
            }
            cutAt={conflict.at}
            onReplace={() => {
              setConflict(null);
              void answer(conflict.choice, { ...conflict.extra, replace: true });
            }}
            onCut={() => {
              setConflict(null);
              void answer('cut', {}, false, conflict.at);
            }}
            onCancel={() => setConflict(null)}
          />
        )}
        {tab === 'rules' ? (
          <Rules />
        ) : tab === 'names' ? (
          <Names
            // The names saved since the page came: Names is made again on each visit of its tab.
            players={players.map((p) => {
              const g = given.get(`${p.team}:${p.identity}`);
              return g ? { ...p, name: g.name.trim() || null, jersey: g.jersey === '' ? null : Number(g.jersey) } : p;
            })}
            roster={roster}
            onRoster={setRoster}
            staleFilms={films.players.stale}
            busy={busy !== null}
            decided={decided}
            onDecided={(key) => setDecided((d) => (d.has(key) ? d : new Set(d).add(key)))}
            onFilm={(name) => void reload('film', { name })}
            onNamed={(key, value) => setGiven((g) => new Map(g).set(key, value))}
            onSaved={(saved) => {
              appAnswered();
              onSaved(saved);
            }}
            onError={(thrown) => setError(why(thrown))}
          />
        ) : tab === 'match' ? (
          <MatchTab
            width={width}
            height={height}
            players={current}
            nameOf={nameOf}
            saved={corrections}
            checked={checked}
            comments={comments}
            onComment={saveComment}
            picks={picks}
            unsure={unsure}
            said={[...said, ...initial.filter((q) => q.kind === 'touch' && !questions.includes(q)).map((q) => Number(q.id.split(':')[1]))]}
            onPick={(frame, picked) => void savePick(frame, picked)}
            timeouts={timeouts}
            onTimeout={(change) => {
              did.fix('timeout', null);
              return saveTimeout(change);
            }}
            reports={reports}
            restorable={restorable}
            onSend={saveEdit}
            flush={flush}
            onHandled={handled}
            timeRef={matchTime}
            onUnsaved={setUnsaved}
            running={busy !== null}
            frozen={frozen}
            failed={failed}
          />
        ) : (
          <div ref={block} className={cn(full && 'fixed inset-0 z-40 flex h-screen flex-col gap-4 overflow-y-auto overscroll-contain bg-background p-4')}>
            {full && failed}
            {question ? (
              <Card className={cn(full && 'gap-4 rounded-none! border-b-0! bg-transparent py-0 shadow-none! ring-0 max-lg:shrink-0 lg:min-h-0 lg:flex-1')}>
                {!full && header}
                <CardContent
                  className={cn(
                    'grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]',
                    full &&
                      'px-0 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,var(--video-w,1fr))_minmax(22rem,min(36rem,38vw))] lg:grid-rows-[minmax(0,1fr)] lg:items-stretch lg:justify-center lg:gap-4',
                  )}
                >
                  {/* On a narrow screen out of full screen, both columns' parts in one: who, the video, the pictures, the answers. */}
                  <div className={cn('grid min-w-0 gap-3', full ? 'max-lg:mx-auto max-lg:w-full max-lg:max-w-[calc((100vh-14rem)*16/9)] lg:min-h-0 lg:grid-rows-[minmax(0,1fr)]' : 'max-lg:contents')}>
                    {full ? (
                      video
                    ) : (
                      <div className="grid min-w-0 gap-3 max-lg:order-2">
                        {video}
                        {shows}
                      </div>
                    )}
                  </div>
                  {/* Its scroll would cut the fields' focus ring: room for it, the column where it was. */}
                  <div className={cn('grid content-start gap-3', full ? 'lg:-m-1 lg:min-h-0 lg:overflow-y-auto lg:overscroll-contain lg:p-1' : 'max-lg:contents')}>
                    {full && header}
                    {full && shows}
                    {who && <div className="grid max-lg:order-1">{who}</div>}
                    {pictures && <div className="grid gap-3 max-lg:order-3">{pictures}</div>}
                    <div className="grid gap-3 max-lg:order-4">
                      {answers}
                      {note}
                    </div>
                  </div>
                </CardContent>
              </Card>
            ) : (
              <Card className={cn(full && 'my-auto')}>
                <CardContent className="py-10 text-center">
                  <p className="text-lg font-semibold">{t('review.done')}</p>
                  <p className="mt-1 text-muted-foreground">{t(pending.changed || pending.names ? 'review.doneApply' : 'review.doneNothing')}</p>
                  {next && (
                    <Button className="mt-4" onClick={() => void show(next)}>
                      {next === 'match' ? <ListChecks aria-hidden /> : <PenLine aria-hidden />}
                      {t(next === 'match' ? 'review.goMatch' : 'review.goNames')}
                    </Button>
                  )}
                </CardContent>
              </Card>
            )}
          </div>
        )}
      </main>
    </>
  );
}

/** An answer's button: while it is sent, picked out with a loader in place of its icon, every answer waiting meanwhile. */
function AnswerButton({
  icon,
  label,
  hint,
  choice,
  answering,
  onAnswer,
}: {
  icon: React.ReactNode;
  label: string;
  hint?: string;
  choice: string;
  answering: string | null;
  onAnswer: (choice: string) => void;
}) {
  const picked = answering === choice;
  return (
    <Button variant={picked ? 'default' : 'outline'} className={cn('justify-between', picked ? 'disabled:opacity-100' : 'bg-card')} disabled={answering !== null} onClick={() => onAnswer(choice)}>
      <span className="inline-flex items-center gap-2">
        {picked ? <Spinner /> : icon}
        {label}
      </span>
      {hint && <kbd className={cn(KBD, KEY_OFF, picked && 'text-current')}>{hint}</kbd>}
    </Button>
  );
}
