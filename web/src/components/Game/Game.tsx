import { useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { ArrowLeft, BookOpen, CircleCheck, CircleX, Flame, Hand, Shield, Star, Trophy, Umbrella, type LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { useFormat } from '@/lib/format';
import { canDraw3d } from '@/lib/scene3d';
import { cn } from '@/lib/utils';
import type { SceneState } from '@/scene3d/scene';
import { GameScene } from '@/components/Game/GameScene';
import { frameAt, placeAt, type Clip } from '@/components/Game/helpers/play';
import { GOOD_M, LEVELS, QUESTIONS, rounds, type Level, type Round, type Text } from '@/components/Game/helpers/scenes';
import { LIMITS, loadBest, multiplier, roundPoints, saveBest, spotPoints, stars, type Best } from '@/components/Game/helpers/score';
import { distance, type Point } from '@/components/Game/helpers/spots';

const ICONS: Record<Level, LucideIcon> = { defence: Shield, reception: Hand, cover: Umbrella, rules: BookOpen };
// Each theme's colour, its touch's on the match page.
const COLORS: Record<Level, string> = { defence: 'var(--dig)', reception: 'var(--pass)', cover: 'var(--block)', rules: 'var(--serve)' };
const themed = (level: Level) => ({ '--theme': COLORS[level] }) as CSSProperties;

/** A theme's icon on its colour's tint. */
function ThemeIcon({ level, className }: { level: Level; className?: string }) {
  const Icon = ICONS[level];
  return (
    <span className={cn('grid size-12 shrink-0 place-items-center rounded-xl bg-[color-mix(in_srgb,var(--theme)_14%,transparent)] text-[var(--theme)]', className)}>
      <Icon aria-hidden className="size-1/2" />
    </span>
  );
}

/** A best score with its trophy. */
function Best({ score, label, className }: { score: number | string; label: string; className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-1 rounded-full bg-amber-400/15 px-2 py-0.5 text-xs font-semibold text-amber-700 tabular-nums dark:text-amber-300', className)}>
      <Trophy aria-hidden className="size-3.5" />
      <span className="sr-only">{label}</span>
      <span aria-hidden>{score}</span>
    </span>
  );
}
// How fast the player's figure runs to their tap while the play waits, in metres a second.
const RUN = 6;

/** The quiz: a theme to pick, its questions on a 3D court, the score. */
export function Game() {
  const { t } = useTranslation();
  const [level, setLevel] = useState<Level | null>(null);
  const [games, setGames] = useState(0);
  const [best, setBest] = useState<Best>(loadBest);
  if (!canDraw3d()) {
    return <p className="px-1 text-muted-foreground">{t('game.no3d')}</p>;
  }
  return level ? (
    <Play
      key={games}
      level={level}
      best={best[level]?.score ?? 0}
      onDone={(score, earned) => setBest(saveBest(level, score, earned))}
      onAgain={() => setGames((n) => n + 1)}
      onBack={() => setLevel(null)}
    />
  ) : (
    <Levels best={best} onPick={setLevel} />
  );
}

function Stars({ count, className, pop }: { count: number; className?: string; pop?: boolean }) {
  const { t } = useTranslation();
  return (
    <span role="img" aria-label={t('game.stars', { count })} className={cn('inline-flex gap-0.5', className)}>
      {[0, 1, 2].map((k) => (
        <Star
          key={k}
          aria-hidden
          className={cn('size-4', k < count ? 'fill-amber-400 text-amber-400' : 'text-muted-foreground/30', pop && k < count && 'animate-in zoom-in-0 fill-mode-both duration-500')}
          style={pop ? { animationDelay: `${300 + k * 250}ms` } : undefined}
        />
      ))}
    </span>
  );
}

/** The themes, each with its stars and best. */
function Levels({ best, onPick }: { best: Best; onPick: (level: Level) => void }) {
  const { t } = useTranslation();
  return (
    <ol className="m-0 grid list-none gap-3 p-0 sm:grid-cols-2">
      {LEVELS.map((level) => {
        const mine = best[level];
        return (
          <li key={level} style={themed(level)}>
            <button type="button" onClick={() => onPick(level)} className="group block h-full w-full rounded-xl text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
              <Card className="h-full flex-row items-center gap-4 px-4 transition-colors group-hover:bg-muted">
                <ThemeIcon level={level} />
                <span className="grid min-w-0 flex-1 gap-0.5">
                  <span className="text-base leading-snug font-semibold">{t(`game.level.${level}`)}</span>
                  <span className="text-sm text-muted-foreground">{t(`game.about.${level}`)}</span>
                </span>
                <span className="grid shrink-0 justify-items-end gap-1.5">
                  <Stars count={mine?.stars ?? 0} />
                  {mine && <Best score={mine.score} label={t('game.best', { best: mine.score })} />}
                </span>
              </Card>
            </button>
          </li>
        );
      })}
    </ol>
  );
}

type Phase = 'watch' | 'ask' | 'play';
/** A round's outcome: right or not, its points, how far from the textbook's spot, whether the time ran out. */
type Outcome = { good: boolean; points: number; metres?: number; late: boolean };

/** A game of `level`: its questions one by one, then its score. */
function Play({ level, best, onDone, onAgain, onBack }: { level: Level; best: number; onDone: (score: number, stars: number) => void; onAgain: () => void; onBack: () => void }) {
  const { t } = useTranslation();
  const tt = ([key, values]: Text) => t(`game.${key}`, values);
  const f = useFormat();
  const list = useMemo(() => rounds(level), [level]);
  const [index, setIndex] = useState(0);
  const round: Round | undefined = list[index];
  const [phase, setPhase] = useState<Phase>('watch');
  const [pick, setPick] = useState<Point | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [score, setScore] = useState(0);
  const [streak, setStreak] = useState(0);
  const [results, setResults] = useState<boolean[]>([]);
  const right = results.filter(Boolean).length;
  const [done, setDone] = useState(false);
  const [record, setRecord] = useState(false);
  // The play's clock and what it shows, moved at every frame.
  const clock = useRef({ t: 0, last: 0, asked: 0 });
  const clip = useRef<Clip | null>(null);
  const me = useRef<{ at: Point; speed: number } | null>(null);
  const pending = useRef<Outcome | null>(null);

  const start = (r: Round) => {
    clock.current = { t: 0, last: 0, asked: 0 };
    clip.current = r.kind === 'spot' ? r.clip(null) : r.clip;
    me.current = null;
    pending.current = null;
  };
  // The first round's clip, before the first frame.
  if (!clip.current && round) {
    start(round);
  }

  const reveal = (result: Outcome) => {
    setOutcome(result);
    setScore((s) => s + result.points);
    setResults((r) => [...r, result.good]);
  };

  const answer = (choice: number | null) => {
    if (!round || phase !== 'ask') {
      return;
    }
    const limit = round.kind === 'spot' ? LIMITS.spot : LIMITS.choice;
    const left = limit - (performance.now() - clock.current.asked) / 1000;
    const late = left <= 0;
    let result: Outcome;
    if (round.kind === 'spot') {
      const from =
        me.current?.at ??
        placeAt(
          clip.current!.movers.find((m) => m.key === round.me)!,
          round.ask,
        );
      const at = pick ?? from;
      const metres = distance(at, round.spot);
      // No tap before the time ran out: missed, wherever the figure stood.
      const good = !!pick && metres <= GOOD_M;
      const next = good ? streak + 1 : 0;
      result = { good, metres, late, points: pick ? roundPoints(spotPoints(metres), left, limit, next) : 0 };
      clip.current = round.clip({ pick: at, from, good });
      setPick(at);
      // Told when the ball gets there.
      pending.current = result;
      setStreak(next);
    } else {
      const good = choice === round.right;
      const next = good ? streak + 1 : 0;
      result = { good, late, points: roundPoints(good ? 100 : 0, left, limit, next) };
      setChosen(choice);
      setStreak(next);
      reveal(result);
    }
    setPhase('play');
  };

  // Out of time: the answer as it stands.
  const answerRef = useRef(answer);
  answerRef.current = answer;
  useEffect(() => {
    if (phase !== 'ask' || !round) {
      return;
    }
    const timer = setTimeout(() => answerRef.current(null), (round.kind === 'spot' ? LIMITS.spot : LIMITS.choice) * 1000);
    return () => clearTimeout(timer);
  }, [phase, round]);

  const next = () => {
    if (index + 1 >= list.length) {
      const earned = stars(right);
      setRecord(score > best);
      onDone(score, earned);
      setDone(true);
      return;
    }
    start(list[index + 1]);
    setIndex(index + 1);
    setPhase('watch');
    setPick(null);
    setChosen(null);
    setOutcome(null);
  };

  const frame = useRef<(now: number) => Omit<SceneState, 'colors'>>(() => ({ players: [], ball: null, trail: [], rings: [], landings: [], board: null }));
  frame.current = (now: number) => {
    const c = clock.current;
    const shown = clip.current;
    if (!round || !shown) {
      return { players: [], ball: null, trail: [], rings: [], landings: [], board: null };
    }
    const dt = c.last ? Math.min(0.1, (now - c.last) / 1000) : 0;
    c.last = now;
    if (phase === 'watch') {
      c.t = Math.min(round.ask, c.t + dt * (round.speed ?? 1));
      if (c.t >= round.ask) {
        c.asked = now;
        setPhase('ask');
      }
    } else if (phase === 'play') {
      c.t = Math.min(shown.end, c.t + dt * (round.speed ?? 1));
      if (pending.current && round.kind === 'spot' && c.t >= round.land) {
        reveal(pending.current);
        pending.current = null;
      }
    }
    let moved: { key: number; at: Point } | undefined;
    if (round.kind === 'spot' && phase === 'ask') {
      // The player's figure runs to their tap while the play waits.
      me.current ??= {
        at: placeAt(
          shown.movers.find((m) => m.key === round.me)!,
          round.ask,
        ),
        speed: 0,
      };
      const at = me.current.at;
      const to = pick ?? at;
      const far = distance(at, to);
      const step = Math.min(far, RUN * dt);
      me.current = { at: far > 0 ? { x: at.x + ((to.x - at.x) * step) / far, y: at.y + ((to.y - at.y) * step) / far } : at, speed: dt > 0 ? step / dt : 0 };
      moved = { key: round.me, at: me.current.at };
    }
    const state = frameAt(shown, c.t, {
      moved,
      speed: me.current?.speed ?? 0,
      wall: now / 1000,
      tip: round.kind === 'spot' ? { key: round.me, text: t('game.you') } : undefined,
    });
    const camera = [...round.cameras].reverse().find(([from]) => c.t >= from)?.[1] ?? round.cameras[0][1];
    const marks: SceneState['marks'] = [];
    if (round.kind === 'spot' && pick) {
      marks.push({ ...pick, color: '--foreground' });
    }
    if (round.kind === 'spot' && outcome) {
      marks.push({ ...round.spot, color: '--point' });
    }
    return { ...state, camera, marks, badges: round.badges, hidden: null };
  };

  if (done) {
    const earned = stars(right);
    return (
      <Card style={themed(level)} className="mx-auto grid w-full max-w-md justify-items-center gap-3 px-6 py-8 text-center">
        <ThemeIcon level={level} />
        <h2 className="m-0 text-lg font-semibold">{t(`game.level.${level}`)}</h2>
        <Stars count={earned} pop className="gap-2 [&_svg]:size-10" />
        <p className="m-0 text-4xl font-bold tabular-nums">{t('game.points', { count: score })}</p>
        {record ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-400/15 px-3 py-1 font-semibold text-amber-700 animate-in zoom-in-50 dark:text-amber-300">
            <Trophy aria-hidden className="size-4" />
            {t('game.record')}
          </span>
        ) : (
          best > 0 && <Best score={best} label={t('game.best', { best })} className="px-3 py-1 text-sm" />
        )}
        <p className="m-0 text-muted-foreground">{t('game.right', { count: right, of: QUESTIONS })}</p>
        <div className="mt-2 flex flex-wrap justify-center gap-2">
          <Button onClick={onAgain}>{t('game.again')}</Button>
          <Button variant="outline" onClick={onBack}>
            {t('game.levels')}
          </Button>
        </div>
      </Card>
    );
  }
  if (!round) {
    return null;
  }

  const limit = round.kind === 'spot' ? LIMITS.spot : LIMITS.choice;
  return (
    <div style={themed(level)} className="mx-auto grid w-full max-w-4xl gap-3">
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft aria-hidden data-icon="inline-start" />
          {t('game.levels')}
        </Button>
        {multiplier(streak) > 1 && (
          <span
            key={multiplier(streak)}
            className="ml-auto inline-flex items-center gap-1 rounded-full bg-orange-500/15 px-2 py-0.5 text-sm font-semibold text-orange-600 animate-in zoom-in-50 dark:text-orange-400"
          >
            <Flame aria-hidden className="size-4" />×{multiplier(streak)}
          </span>
        )}
        <span className={cn('rounded-full bg-muted px-3 py-0.5 font-semibold tabular-nums', multiplier(streak) <= 1 && 'ml-auto')}>{t('game.points', { count: score })}</span>
      </div>
      <ol aria-label={t('game.question', { n: index + 1, count: list.length })} className="m-0 grid list-none grid-flow-col gap-1 p-0">
        {list.map((_, k) => (
          <li
            key={k}
            className={cn('h-1.5 rounded-full transition-colors', k < results.length ? (results[k] ? 'bg-[var(--point)]' : 'bg-destructive') : k === index ? 'bg-[var(--theme)]' : 'bg-muted')}
          />
        ))}
      </ol>
      <h2 className="m-0 text-lg leading-snug font-semibold">{tt(round.question)}</h2>
      <GameScene frame={frame} onFloor={round.kind === 'spot' && phase === 'ask' ? (at) => setPick(clamp(at)) : undefined}>
        {phase === 'ask' && <TimeBar key={index} seconds={limit} />}
      </GameScene>
      <div className="grid min-h-24 content-start gap-2">
        {phase === 'watch' && <p className="m-0 text-muted-foreground">{t('game.watch')}</p>}
        {phase === 'ask' && round.kind === 'spot' && (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="m-0 text-muted-foreground">{t('game.tap')}</p>
            <Button disabled={!pick} onClick={() => answer(null)}>
              {t('game.confirm')}
            </Button>
          </div>
        )}
        {round.kind === 'choice' && phase !== 'watch' && (
          <div className="grid grid-cols-2 gap-2">
            {round.choices.map((choice, k) => {
              const shown = phase === 'play';
              const isRight = shown && k === round.right;
              const isWrong = shown && k === chosen && k !== round.right;
              return (
                <Button
                  key={k}
                  size="lg"
                  variant="outline"
                  className={cn(
                    shown && 'disabled:opacity-100',
                    isRight && 'border-[var(--point)] bg-[color-mix(in_srgb,var(--point)_12%,transparent)] text-[var(--point)]',
                    isWrong && 'border-destructive bg-destructive/10 text-destructive',
                    shown && !isRight && !isWrong && 'disabled:opacity-50',
                  )}
                  disabled={phase !== 'ask'}
                  onClick={() => answer(k)}
                >
                  {isRight && <CircleCheck aria-hidden data-icon="inline-start" />}
                  {isWrong && <CircleX aria-hidden data-icon="inline-start" />}
                  {tt(choice)}
                </Button>
              );
            })}
          </div>
        )}
        {phase === 'play' && !outcome && <p className="m-0 text-muted-foreground">{t('game.watch')}</p>}
        {outcome && (
          <div className="grid gap-2 animate-in fade-in slide-in-from-bottom-1">
            <div
              className={cn(
                'grid gap-1 rounded-lg border px-4 py-3',
                outcome.good ? 'border-[color-mix(in_srgb,var(--point)_35%,transparent)] bg-[color-mix(in_srgb,var(--point)_8%,transparent)]' : 'border-destructive/35 bg-destructive/8',
              )}
            >
              <p className="m-0 flex flex-wrap items-center gap-x-2 gap-y-1">
                {outcome.good ? <CircleCheck aria-hidden className="size-5 text-[var(--point)]" /> : <CircleX aria-hidden className="size-5 text-destructive" />}
                <span className={cn('text-lg font-semibold', outcome.good ? 'text-[var(--point)]' : 'text-destructive')}>
                  {outcome.good ? t(`game.good.${level}`) : t(outcome.late ? 'game.late' : 'game.bad')}
                </span>
                {outcome.metres !== undefined && <span className="text-sm text-muted-foreground">{t('game.metres', { metres: f.dec(outcome.metres) })}</span>}
                {outcome.points > 0 && <span className="ml-auto text-lg font-bold tabular-nums animate-in zoom-in-50 duration-300">+{outcome.points}</span>}
              </p>
              <p className="m-0">{tt(round.why)}</p>
            </div>
            <div className="flex justify-end">
              <Button onClick={next}>{index + 1 >= list.length ? t('game.results') : t('game.next')}</Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

/** A tap kept on the team's half, a little past its lines. */
const clamp = (at: Point): Point => ({ x: Math.min(10, Math.max(0.2, at.x)), y: Math.min(5.5, Math.max(-5.5, at.y)) });

/** The time left to answer, a bar emptying over `seconds`. */
function TimeBar({ seconds }: { seconds: number }) {
  const [running, setRunning] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => setRunning(true));
    return () => cancelAnimationFrame(id);
  }, []);
  return (
    <div className="absolute inset-x-0 bottom-0 h-1.5 bg-muted/60">
      <div className="h-full origin-left bg-[var(--theme)]" style={{ transform: `scaleX(${running ? 0 : 1})`, transition: running ? `transform ${seconds}s linear` : 'none' }} />
    </div>
  );
}
