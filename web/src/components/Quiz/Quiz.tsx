import { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, Check, Play, Shuffle } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { ErrorNote } from '@/components/ErrorNote';
import { spotsOf } from '@/components/Coach/helpers/defense';
import { canDraw3d, Scene3D } from '@/components/Watch/Scene3D';
import { sceneAt } from '@/components/Watch/helpers/sceneAt';
import { landingsAt, touchesAt } from '@/components/Watch/helpers/replay';
import { bodyOf, posesAt, SPEED_S } from '@/components/Watch/helpers/pose';
import { AFTER_S, attacksOf, distance, LEAD_S, points, READ_S, ROUND, roundOf, type Point, type Question } from '@/components/Quiz/helpers/quiz';
import { isTouch } from '@/helpers/contacts';
import { playerKey, playersAt } from '@/helpers/players';
import { listAddress, reviewPreview } from '@/lib/appServer';
import { useBall3d } from '@/lib/ball3d';
import { hostedList } from '@/lib/hostedList';
import { match, playerLabel, rallies } from '@/lib/match';
import { loadPlayersAt, positionsPending, usePlayers } from '@/lib/players';
import { hasVideoKey } from '@/lib/videoPassword';

const BEST = 'quiz-best';
// The reveal plays this much slower than the game.
const REVEAL_SPEED = 0.5;
// A tap this far behind the defenders' end line or beside the court, in metres, still counts.
const OUT_M = 2;

/** Where a question's play starts, stops for the answer, and ends after the attack, in seconds of the match. */
function spanOf(q: Question) {
  return {
    start: Math.max(q.rally.start, q.set.t - LEAD_S),
    freeze: Math.min(q.set.t + READ_S, q.attack.t - 0.15),
    end: Math.min(q.attack.t + AFTER_S, q.rally.end + 1),
  };
}

function newRound(): Question[] {
  const attacks = attacksOf(rallies, match.people);
  return roundOf(attacks, ROUND, (side, block, position) => {
    const spot = spotsOf(0, side, block).find((s) => s.position === position)?.spot;
    return spot && spot.every(Number.isFinite) ? spot : null;
  });
}

function readBest(): number {
  try {
    return Number(localStorage.getItem(BEST)) || 0;
  } catch {
    return 0;
  }
}

/** Another match of the hosted list to play the next round on, as its address; null where there is none (the app's
 * preview and a copy on the disk serve one match). */
async function otherMatch(): Promise<string | null> {
  const list = listAddress();
  if (!list || reviewPreview() || location.protocol === 'file:') {
    return null;
  }
  const found = await hostedList(list);
  const others = found?.matches.filter((m) => m.rallies > 0 && m.name !== match.name) ?? [];
  const next = others[Math.floor(Math.random() * others.length)];
  return next ? `${new URL(next.path, new URL(list, location.href)).href}#quiz` : null;
}

/** "Where would you defend?": attacks of the match on its 3D court, stopped once the set is read; the viewer, in one of the
 * defenders' back row, taps where they would stand, then sees where the system puts them and the play's end. */
export function Quiz({ onLeave }: { onLeave: () => void }) {
  const { t, i18n } = useTranslation();
  const [round, setRound] = useState(newRound);
  const [n, setN] = useState(0);
  const [phase, setPhase] = useState<'intro' | 'play' | 'pick' | 'reveal' | 'done'>('intro');
  const [picked, setPicked] = useState<Point | null>(null);
  const [scores, setScores] = useState<number[]>([]);
  const [best, setBest] = useState(readBest);
  const [leaving, setLeaving] = useState<'idle' | 'busy' | 'failed'>('idle');
  const q = round[n] as Question | undefined;
  const span = q && spanOf(q);
  const [moment, setMoment] = useState(span?.start ?? 0);
  const clock = useRef(moment);
  const players = usePlayers();
  const places = useBall3d();

  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);
  useEffect(() => {
    if (span) {
      loadPlayersAt(span.start);
      loadPlayersAt(span.end);
    }
    // A question's own files, once.
  }, [q]);
  const ready = !span || players === 'none' || (!positionsPending(span.start) && !positionsPending(span.end));

  // The game's own clock: the play up to the set read, then, slower, to the attack's end.
  useEffect(() => {
    if (!span || !ready || (phase !== 'play' && phase !== 'reveal')) {
      return;
    }
    const stop = phase === 'play' ? span.freeze : span.end;
    const speed = phase === 'play' ? 1 : REVEAL_SPEED;
    let last = performance.now();
    let frame = requestAnimationFrame(function tick(now) {
      // A hidden tab's frames stop: it goes on where it was.
      clock.current = Math.min(stop, clock.current + Math.min(0.1, (now - last) / 1000) * speed);
      last = now;
      setMoment(clock.current);
      if (clock.current < stop) {
        frame = requestAnimationFrame(tick);
      } else if (phase === 'play') {
        setPhase('pick');
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [q, phase, ready]);

  const start = (k: number, questions = round) => {
    const next = questions[k];
    clock.current = next ? spanOf(next).start : 0;
    setMoment(clock.current);
    setN(k);
    setPicked(null);
    setPhase(next ? 'play' : 'done');
  };
  const answer = () => {
    if (!q || !picked) {
      return;
    }
    const got = points(distance(picked, q.advised));
    setScores((s) => [...s, got]);
    setPhase('reveal');
  };
  const total = scores.reduce((a, b) => a + b, 0);
  const next = () => {
    if (n + 1 < round.length) {
      start(n + 1);
      return;
    }
    if (total > best) {
      setBest(total);
      try {
        localStorage.setItem(BEST, String(total));
      } catch {
        // Private browsing: the record lasts for the page only.
      }
    }
    setPhase('done');
  };
  // Another round, on another match where the list gives one.
  const again = async () => {
    setLeaving('busy');
    try {
      const other = await otherMatch();
      if (other) {
        location.href = other;
        return;
      }
    } catch {
      setLeaving('failed');
      return;
    }
    setLeaving('idle');
    const fresh = newRound();
    setRound(fresh);
    setScores([]);
    start(0, fresh);
  };

  const s = q?.s ?? 1;
  const dots = typeof players === 'object' ? playersAt(players, match.fps, moment) : [];
  const poses =
    q && typeof players === 'object' ? posesAt(q.rally, moment, dots, playersAt(players, match.fps, moment - SPEED_S), playersAt(players, match.fps, moment + SPEED_S), places, match.people) : null;
  const me = q && dots.find((d) => playerKey(d.person, match.people) === playerKey(q.person, match.people));
  const firstTouch = q?.rally.contacts.find(isTouch);
  const marks = [...(picked ? [{ ...picked, color: '--foreground' }] : []), ...(q && phase === 'reveal' ? [{ ...q.advised, color: '--point' }] : [])];
  const state = q && {
    ...sceneAt({
      dots,
      poses,
      rally: q.rally,
      moment,
      touches: touchesAt(q.rally.contacts, moment),
      landings: landingsAt(q.rally.contacts, moment),
      server: firstTouch && bodyOf(firstTouch, places?.get(firstTouch.i) ?? null, dots, match.people),
      places,
      board: null,
      // Behind the defenders, the net and the attack ahead.
      camera: { eye: { x: s * 13, y: 0, h: 4.5 }, target: { x: -s * 1.5, y: 0, h: 0.8 }, fov: 50 },
      hidden: null,
      tipOf: (person) => (person === me?.person ? (phase === 'reveal' ? (playerLabel(t, q.person) ?? undefined) : t('quiz.you')) : undefined),
    }),
    marks,
  };
  const pick = (at: Point) => {
    // On the defenders' half, or just beyond it.
    if (phase === 'pick' && s * at.x > 0 && s * at.x <= 9 + OUT_M && Math.abs(at.y) <= 4.5 + OUT_M) {
      setPicked(at);
    }
  };
  const last = scores[scores.length - 1];
  const metres = q && picked ? distance(picked, q.advised) : 0;
  const max = round.length * points(0);
  // The list the quiz is opened from (its button), where there is one; the app's preview serves the match alone.
  const list = reviewPreview() ? null : listAddress();
  const shared = !!list && hasVideoKey();

  return (
    <main className="mx-auto grid w-full max-w-4xl gap-5 px-4 pt-8 pb-16 max-sm:gap-4 max-sm:pt-5">
      <div className="flex items-center justify-between gap-2">
        {list ? (
          <Button variant="ghost" size="sm" asChild>
            <a href={list}>
              <ArrowLeft aria-hidden data-icon="inline-start" />
              {t('allMatches')}
            </a>
          </Button>
        ) : (
          <Button variant="ghost" size="sm" onClick={onLeave}>
            <ArrowLeft aria-hidden data-icon="inline-start" />
            {t('quiz.back')}
          </Button>
        )}
        {round.length > 0 && phase !== 'done' && (
          <p className="m-0 text-sm text-muted-foreground tabular-nums">
            {t('quiz.question', { n: n + 1, count: round.length })} · {t('quiz.points', { count: total })}
          </p>
        )}
      </div>
      <Card>
        <CardHeader>
          <CardTitle>
            <h1 className="text-lg font-semibold">{t('quiz.title')}</h1>
          </CardTitle>
          <CardDescription>{t('quiz.intro')}</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4">
          {!canDraw3d() ? (
            <p className="m-0 text-muted-foreground">{t('quiz.no3d')}</p>
          ) : !q || !state || phase === 'done' ? (
            <div className="grid justify-items-start gap-3">
              {round.length > 0 ? (
                <>
                  <p className="m-0 text-2xl font-semibold tabular-nums">{t('quiz.score', { score: total, max })}</p>
                  <p className="m-0 text-sm text-muted-foreground tabular-nums">{t('quiz.best', { best: Math.max(best, total) })}</p>
                </>
              ) : (
                <p className="m-0 text-muted-foreground">{t('quiz.none')}</p>
              )}
              <Button busy={leaving === 'busy'} onClick={() => void again()}>
                <Shuffle aria-hidden data-icon="inline-start" />
                {t(shared ? 'quiz.other' : 'quiz.again')}
              </Button>
              {leaving === 'failed' && <ErrorNote className="text-sm" />}
            </div>
          ) : (
            <>
              <div className="relative">
                <Scene3D badge={false} state={state} onHover={() => {}} onFloor={pick} />
                <p className="pointer-events-none absolute inset-x-0 top-2 m-0 flex justify-center px-2">
                  <span className="rounded-md bg-card/90 px-2.5 py-1 text-center text-sm font-medium shadow-xs">
                    {!ready ? t('loadingPlayers') : phase === 'reveal' ? t('quiz.revealed') : phase === 'pick' ? t('quiz.pick', { position: q.position }) : t('quiz.watch', { position: q.position })}
                  </span>
                </p>
              </div>
              <div className="flex min-h-9 flex-wrap items-center justify-between gap-3">
                {phase === 'reveal' ? (
                  <>
                    <p className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                      <span className="font-semibold tabular-nums">{t('quiz.got', { count: last })}</span>
                      <span className="text-muted-foreground tabular-nums">
                        {t('quiz.metres', { metres: metres.toLocaleString(i18n.language, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) })}
                      </span>
                      <span className="flex items-center gap-1.5">
                        <span className="size-2.5 rounded-full bg-foreground" aria-hidden />
                        {t('quiz.yours')}
                      </span>
                      <span className="flex items-center gap-1.5">
                        <span className="size-2.5 rounded-full bg-[var(--point)]" aria-hidden />
                        {t('quiz.advised')}
                      </span>
                    </p>
                    <Button onClick={next}>
                      {t(n + 1 < round.length ? 'quiz.next' : 'quiz.end')}
                      <ArrowRight aria-hidden data-icon="inline-end" />
                    </Button>
                  </>
                ) : phase === 'intro' ? (
                  // The first attack waits for the viewer: it would play unseen while they read.
                  <Button className="ml-auto" disabled={!ready} onClick={() => setPhase('play')}>
                    <Play aria-hidden data-icon="inline-start" />
                    {t('quiz.play')}
                  </Button>
                ) : (
                  <Button className="ml-auto" disabled={phase !== 'pick' || !picked} onClick={answer}>
                    <Check aria-hidden data-icon="inline-start" />
                    {t('quiz.confirm')}
                  </Button>
                )}
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
