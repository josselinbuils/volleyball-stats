import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { ArrowLeft, BookOpen, CircleCheck, CircleX, Eye, Flame, Hand, Play as PlayIcon, Pointer, Shield, Star, Trophy, Umbrella, type LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Tip } from '@/components/Tip';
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

// A game's button, raised on its darker edge, pressed in when tapped.
const CHUNKY =
  'h-12 rounded-xl text-base font-semibold whitespace-normal shadow-[0_4px_0_var(--edge)] transition-[transform,box-shadow,background-color] active:not-disabled:translate-y-[3px] active:not-disabled:shadow-[0_1px_0_var(--edge)]';
// In the theme's colour.
const THEMED = 'border-transparent bg-[var(--theme)] text-white [--edge:color-mix(in_srgb,var(--theme)_55%,black)] hover:bg-[color-mix(in_srgb,var(--theme)_88%,black)]';
// A glass chip over the court.
const GLASS = 'bg-background/85 shadow-sm backdrop-blur';

/** A theme's icon, white on its colour. */
function ThemeIcon({ level, className }: { level: Level; className?: string }) {
  const Icon = ICONS[level];
  return (
    <span className={cn('grid size-12 shrink-0 place-items-center rounded-xl bg-[var(--theme)] text-white shadow-[0_3px_0_color-mix(in_srgb,var(--theme)_55%,black)]', className)}>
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

/** The quiz: a theme to pick, its questions on a 3D court, the score; `children` below the themes, hidden while a game runs. */
export function Game({ children }: { children?: ReactNode }) {
  const { t } = useTranslation();
  const [level, setLevel] = useState<Level | null>(null);
  const [games, setGames] = useState(0);
  const [best, setBest] = useState<Best>(loadBest);
  if (!canDraw3d()) {
    return (
      <>
        <p className="px-1 text-muted-foreground">{t('game.no3d')}</p>
        {children}
      </>
    );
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
    <>
      <Levels best={best} onPick={setLevel} />
      {children}
    </>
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
          className={cn(
            'size-4',
            k < count ? 'fill-amber-400 text-amber-400 drop-shadow-[0_1px_0_rgb(180_83_9/0.5)]' : 'text-muted-foreground/30',
            pop && k < count && 'animate-in spin-in-45 zoom-in-0 fill-mode-both duration-500',
          )}
          style={pop ? { animationDelay: `${300 + k * 250}ms` } : undefined}
        />
      ))}
    </span>
  );
}

/** The themes, each a tile with its stars and best, under the stars won of all. */
function Levels({ best, onPick }: { best: Best; onPick: (level: Level) => void }) {
  const { t } = useTranslation();
  const won = LEVELS.reduce((n, level) => n + (best[level]?.stars ?? 0), 0);
  return (
    <section className="grid gap-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{t('game.title')}</h2>
        <span
          role="img"
          aria-label={t('game.won', { count: won, of: LEVELS.length * 3 })}
          className="inline-flex items-center gap-1 rounded-full bg-amber-400/15 px-3 py-1 text-sm font-semibold text-amber-700 tabular-nums dark:text-amber-300"
        >
          <Star aria-hidden className="size-4 fill-amber-400 text-amber-400" />
          {won}/{LEVELS.length * 3}
        </span>
      </div>
      <ol className="m-0 grid list-none grid-cols-2 gap-3 p-0 lg:grid-cols-4">
        {LEVELS.map((level) => {
          const mine = best[level];
          return (
            <li key={level} style={themed(level)}>
              <button
                type="button"
                onClick={() => onPick(level)}
                className="group grid h-full w-full content-start gap-2 rounded-2xl border max-sm:p-3 bg-[linear-gradient(155deg,color-mix(in_srgb,var(--theme)_18%,var(--card)),var(--card)_65%)] p-4 text-left shadow-[0_4px_0_color-mix(in_srgb,var(--theme)_30%,var(--border))] transition-[transform,box-shadow] outline-none hover:-translate-y-0.5 focus-visible:ring-3 focus-visible:ring-ring/50 active:translate-y-[3px] active:shadow-[0_1px_0_color-mix(in_srgb,var(--theme)_30%,var(--border))]"
              >
                <span className="flex items-start justify-between gap-2">
                  <ThemeIcon level={level} className="max-sm:size-10" />
                  <Stars count={mine?.stars ?? 0} className="sm:[&_svg]:size-5" />
                </span>
                <span className="text-base leading-snug font-bold sm:text-lg">{t(`game.level.${level}`)}</span>
                <span className="text-sm text-muted-foreground">{t(`game.about.${level}`)}</span>
                <span className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-1">
                  {mine ? <Best score={mine.score} label={t('game.best', { best: mine.score })} /> : <span />}
                  <span className="inline-flex items-center gap-1 rounded-full bg-[var(--theme)] px-3 py-1 text-sm font-semibold text-white transition-transform group-hover:scale-105">
                    <PlayIcon aria-hidden className="size-3.5 fill-current" />
                    {t('game.play')}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

/** `to`, counted up from 0 in `ms` (at once when motion is reduced). */
function useCountUp(to: number, ms = 900): number {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setShown(to);
      return;
    }
    let id = 0;
    const from = performance.now();
    const step = (now: number) => {
      const k = Math.min(1, (now - from) / ms);
      setShown(Math.round(to * (1 - (1 - k) ** 3)));
      if (k < 1) {
        id = requestAnimationFrame(step);
      }
    };
    id = requestAnimationFrame(step);
    return () => cancelAnimationFrame(id);
  }, [to, ms]);
  return shown;
}

/** On a phone, the page under the game's full screen (`game-screen`) kept from scrolling. */
function usePhoneScreen() {
  useEffect(() => {
    if (!matchMedia('(max-width: 639px), (max-height: 500px)').matches) {
      return;
    }
    const root = document.documentElement;
    const was = root.style.overflow;
    root.style.overflow = 'hidden';
    return () => {
      root.style.overflow = was;
    };
  }, []);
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
  usePhoneScreen();
  // The whole game in sight, its answers under the court included.
  const screen = useRef<HTMLDivElement>(null);
  useEffect(() => {
    screen.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, []);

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
    return <Results level={level} score={score} right={right} best={best} record={record} onAgain={onAgain} onBack={onBack} />;
  }
  if (!round) {
    return null;
  }

  const limit = round.kind === 'spot' ? LIMITS.spot : LIMITS.choice;
  const hint = phase === 'watch' || (phase === 'play' && !outcome) ? { icon: Eye, text: t('game.watch') } : phase === 'ask' && round.kind === 'spot' ? { icon: Pointer, text: t('game.tap') } : null;
  return (
    <div ref={screen} style={themed(level)} className="game-screen mx-auto grid w-full max-w-4xl gap-3">
      <GameScene frame={frame} onFloor={round.kind === 'spot' && phase === 'ask' ? (at) => setPick(clamp(at)) : undefined} className="game-court aspect-[16/10] rounded-2xl border">
        <div className="pointer-events-none absolute inset-x-0 top-0 grid gap-2 p-2 sm:p-3">
          <div className="flex items-center gap-2">
            <Tip label={t('game.levels')}>
              <Button variant="outline" size="icon" aria-label={t('game.levels')} onClick={onBack} className={cn('pointer-events-auto size-9 rounded-full', GLASS)}>
                <ArrowLeft aria-hidden />
              </Button>
            </Tip>
            <ol
              aria-label={t('game.question', { n: index + 1, count: list.length })}
              className={cn('m-0 flex min-w-0 flex-1 list-none items-center gap-1 rounded-full px-2.5 py-2 sm:flex-none', GLASS)}
            >
              {list.map((_, k) => (
                <li
                  key={k}
                  className={cn(
                    'size-2.5 rounded-full transition-all sm:size-3',
                    k < results.length ? (results[k] ? 'bg-[var(--point)]' : 'bg-destructive') : k === index ? 'scale-125 bg-[var(--theme)]' : 'bg-muted-foreground/25',
                  )}
                />
              ))}
            </ol>
            <span className="ml-auto flex items-center gap-1.5">
              {multiplier(streak) > 1 && (
                <span key={multiplier(streak)} className="inline-flex items-center gap-0.5 rounded-full bg-orange-500 px-2 py-1 text-sm font-bold text-white shadow-sm animate-in zoom-in-50">
                  <Flame aria-hidden className="size-4 fill-current" />×{multiplier(streak)}
                </span>
              )}
              <span key={score} className={cn('rounded-full px-3 py-1 font-bold tabular-nums', GLASS, score > 0 && 'animate-in zoom-in-90')}>
                {t('game.points', { count: score })}
              </span>
            </span>
          </div>
          {outcome ? (
            <div
              role="status"
              className={cn(
                'mx-auto flex max-w-full items-center gap-2 rounded-xl border-2 px-4 py-2 shadow-md backdrop-blur animate-in zoom-in-75 fade-in duration-300',
                outcome.good
                  ? 'border-[var(--point)] bg-[color-mix(in_srgb,var(--background)_85%,var(--point))]'
                  : 'border-destructive bg-[color-mix(in_srgb,var(--background)_85%,var(--destructive))]',
              )}
            >
              {outcome.good ? <CircleCheck aria-hidden className="size-6 shrink-0 text-[var(--point)]" /> : <CircleX aria-hidden className="size-6 shrink-0 text-destructive" />}
              <span className={cn('text-lg font-bold', outcome.good ? 'text-[var(--point)]' : 'text-destructive')}>
                {outcome.good ? t(`game.good.${level}`) : t(outcome.late ? 'game.late' : 'game.bad')}
              </span>
              {outcome.points > 0 && <span className="text-xl font-black tabular-nums">+{outcome.points}</span>}
            </div>
          ) : (
            <h2 className={cn('m-0 mx-auto max-w-full rounded-xl px-4 py-2 text-center text-base leading-snug font-semibold sm:text-lg', GLASS)}>{tt(round.question)}</h2>
          )}
        </div>
        {hint && (
          <p className={cn('pointer-events-none absolute inset-x-0 bottom-4 m-0 flex justify-center px-2')}>
            <span key={hint.text} className={cn('inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-medium animate-in fade-in', GLASS)}>
              <hint.icon aria-hidden className="size-4" />
              {hint.text}
            </span>
          </p>
        )}
        {phase === 'ask' && <TimeBar key={index} seconds={limit} />}
      </GameScene>
      <div className="game-panel @container grid min-h-28 content-start gap-2">
        {phase === 'ask' && round.kind === 'spot' && (
          <Button disabled={!pick} onClick={() => answer(null)} className={cn(CHUNKY, THEMED, 'w-full @lg:ml-auto @lg:w-56')}>
            {t('game.confirm')}
          </Button>
        )}
        {round.kind === 'choice' && phase !== 'watch' && (
          <div className="grid grid-cols-2 gap-3">
            {round.choices.map((choice, k) => {
              const shown = phase === 'play';
              const isRight = shown && k === round.right;
              const isWrong = shown && k === chosen && k !== round.right;
              return (
                <Button
                  key={k}
                  variant="outline"
                  className={cn(
                    CHUNKY,
                    'h-auto min-h-14 border-2 bg-card px-3 py-2 [--edge:var(--border)] hover:border-[var(--theme)]',
                    shown && 'disabled:opacity-100',
                    isRight && 'border-[var(--point)] bg-[color-mix(in_srgb,var(--point)_12%,var(--card))] text-[var(--point)] [--edge:var(--point)]',
                    isWrong && 'border-destructive bg-[color-mix(in_srgb,var(--destructive)_10%,var(--card))] text-destructive [--edge:var(--destructive)] shake',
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
        {outcome && (
          <div className="grid gap-3 animate-in fade-in slide-in-from-bottom-1 @lg:grid-cols-[1fr_auto] @lg:items-center">
            <p className="m-0">
              {tt(round.why)}
              {outcome.metres !== undefined && <span className="text-muted-foreground"> · {t('game.metres', { metres: f.dec(outcome.metres) })}</span>}
            </p>
            <Button onClick={next} className={cn(CHUNKY, THEMED, 'w-full @lg:w-44')}>
              {index + 1 >= list.length ? t('game.results') : t('game.next')}
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

/** A game's end: its stars, its points counted up, a record, then to play again or back to the themes. */
function Results({ level, score, right, best, record, onAgain, onBack }: { level: Level; score: number; right: number; best: number; record: boolean; onAgain: () => void; onBack: () => void }) {
  const { t } = useTranslation();
  const shown = useCountUp(score);
  return (
    <div style={themed(level)} className="game-screen grid place-items-center overflow-y-auto p-4">
      <Card className="grid w-full max-w-md justify-items-center gap-3 overflow-hidden rounded-2xl border bg-[linear-gradient(180deg,color-mix(in_srgb,var(--theme)_22%,var(--card)),var(--card)_55%)] px-6 py-8 text-center shadow-[0_5px_0_color-mix(in_srgb,var(--theme)_30%,var(--border))]">
        <ThemeIcon level={level} className="size-16 animate-in zoom-in-50 duration-300" />
        <h2 className="m-0 text-xl font-bold">{t(`game.level.${level}`)}</h2>
        <Stars count={stars(right)} pop className="gap-2 [&_svg]:size-12" />
        <p className="m-0 text-5xl font-black tabular-nums">
          <span aria-hidden>{t('game.points', { count: shown })}</span>
          <span className="sr-only">{t('game.points', { count: score })}</span>
        </p>
        {record ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-400 px-3 py-1 font-bold text-amber-950 shadow-[0_3px_0_rgb(180_83_9)] animate-in zoom-in-50 fill-mode-both delay-1000 duration-300">
            <Trophy aria-hidden className="size-4" />
            {t('game.record')}
          </span>
        ) : (
          best > 0 && <Best score={best} label={t('game.best', { best })} className="px-3 py-1 text-sm" />
        )}
        <p className="m-0 text-muted-foreground">{t('game.right', { count: right, of: QUESTIONS })}</p>
        <div className="mt-2 grid w-full gap-3 sm:grid-cols-2">
          <Button onClick={onAgain} className={cn(CHUNKY, THEMED)}>
            {t('game.again')}
          </Button>
          <Button variant="outline" onClick={onBack} className={cn(CHUNKY, 'border-2 bg-card [--edge:var(--border)]')}>
            {t('game.levels')}
          </Button>
        </div>
      </Card>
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
    <div className="absolute inset-x-0 bottom-0 h-2 bg-muted/60">
      <div className="h-full origin-left bg-[var(--theme)]" style={{ transform: `scaleX(${running ? 0 : 1})`, transition: running ? `transform ${seconds}s linear` : 'none' }} />
    </div>
  );
}
