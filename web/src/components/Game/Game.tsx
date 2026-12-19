import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { ArrowLeft, BookOpen, CircleCheck, CircleX, Eye, Flame, Hand, Play as PlayIcon, Pointer, Shield, Star, Trophy, Umbrella, Volume2, VolumeX, type LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { Tip } from '@/components/Tip';
import { useFormat } from '@/lib/format';
import { canDraw3d } from '@/lib/scene3d';
import { cn } from '@/lib/utils';
import type { SceneState } from '@/scene3d/scene';
import { Confetti } from '@/components/Game/Confetti';
import { GameScene } from '@/components/Game/GameScene';
import { calm } from '@/components/Game/helpers/motion';
import { frameAt, placeAt, pointAt, STILL, type Clip } from '@/components/Game/helpers/play';
import { callPose, cheerView, pointPose, REFEREE_S, REFEREE_VIEW, replayAt, touchCounted } from '@/components/Game/helpers/referee';
import { GOOD_M, LEVELS, QUESTIONS, reached, rounds, SPRINT, type Level, type Round, type Text } from '@/components/Game/helpers/scenes';
import { LIMITS, loadBest, multiplier, PLACED_S, roundPoints, saveBest, spotPoints, stars, type Best } from '@/components/Game/helpers/score';
import { cheer, hitSound, isMuted, readySounds, setMuted, stopSounds, whistle } from '@/components/Game/helpers/sounds';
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
// The play slows down over its last seconds before the question, and quickens or slows this fast during it.
const BRAKE_S = 0.2;
const EASE_HZ = 6;

/** The quiz: a theme to pick, a match of its questions on a 3D court, the score; `children` below the themes, hidden while a game runs. */
export function Game({ children }: { children?: ReactNode }) {
  const { t } = useTranslation();
  const [level, setLevel] = useState<Level | null>(null);
  const [games, setGames] = useState(0);
  const [best, setBest] = useState<Best>(loadBest);
  useEffect(() => stopSounds, []);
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
      onBack={() => {
        stopSounds();
        setLevel(null);
      }}
    />
  ) : (
    <>
      <Levels
        best={best}
        onPick={(picked) => {
          readySounds();
          setLevel(picked);
        }}
      />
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
            pop && k < count && 'animate-in spin-in-45 zoom-in-0 duration-500',
          )}
          // `fill-mode-both` as a class would drop the star's own fill (tailwind-merge takes both for one).
          style={pop ? { animationDelay: `${300 + k * 250}ms`, animationFillMode: 'both' } : undefined}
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
                className="group grid size-full content-start gap-2 rounded-2xl border max-sm:p-3 bg-[linear-gradient(155deg,color-mix(in_srgb,var(--theme)_18%,var(--card)),var(--card)_65%)] p-4 text-left shadow-[0_4px_0_color-mix(in_srgb,var(--theme)_30%,var(--border))] transition-[transform,box-shadow] outline-none hover:-translate-y-0.5 focus-visible:ring-3 focus-visible:ring-ring/50 active:translate-y-[3px] active:shadow-[0_1px_0_color-mix(in_srgb,var(--theme)_30%,var(--border))]"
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
    if (calm()) {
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
/** A round's outcome: right or not, how far from the textbook's spot, whether the time ran out. */
type Outcome = { good: boolean; metres?: number; late: boolean };

/** The match's score, as on TV: each team's colour, the points. */
function Score({ us, them }: { us: number; them: number }) {
  const { t } = useTranslation();
  const side = (name: string, points: number, color: string, reverse = false) => (
    <span className={cn('flex items-center gap-1.5 sm:gap-2', reverse && 'flex-row-reverse')}>
      <span className="h-5 w-1.5 rounded-full" style={{ background: color }} />
      <span className="text-sm font-semibold">{name}</span>
      <span key={points} className={cn('min-w-5 text-center text-2xl leading-none font-black tabular-nums', points > 0 && 'animate-in zoom-in-150 duration-300')}>
        {points}
      </span>
    </span>
  );
  return (
    <div role="img" aria-label={t('game.score', { us, them })} className={cn('flex items-center gap-2 rounded-full px-3 py-1.5', GLASS)}>
      {side(t('game.us'), us, 'var(--team1)')}
      <span className="text-muted-foreground">–</span>
      {side(t('game.them'), them, 'var(--team2)', true)}
    </div>
  );
}

/** Turns the game's sounds off and on. */
function Mute() {
  const { t } = useTranslation();
  const [muted, set] = useState(isMuted);
  const label = t(muted ? 'unmuteVideo' : 'muteVideo');
  return (
    <Tip label={label}>
      <Button
        variant="outline"
        size="icon"
        aria-label={label}
        onClick={() => {
          readySounds();
          setMuted(!muted);
          set(!muted);
        }}
        className={cn('pointer-events-auto size-9 rounded-full', GLASS)}
      >
        {muted ? <VolumeX aria-hidden /> : <Volume2 aria-hidden />}
      </Button>
    </Tip>
  );
}

/** A match of `level`: a point per question, a deciding one at a tie, then its result. */
function Play({ level, best, onDone, onAgain, onBack }: { level: Level; best: number; onDone: (score: number, stars: number) => void; onAgain: () => void; onBack: () => void }) {
  const { t } = useTranslation();
  const tt = ([key, values]: Text) => t(`game.${key}`, values);
  const f = useFormat();
  const list = useMemo(() => rounds(level), [level]);
  const [index, setIndex] = useState(0);
  const round: Round = list[index];
  const [phase, setPhase] = useState<Phase>('watch');
  const [pick, setPick] = useState<Point | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [score, setScore] = useState(0);
  const [streak, setStreak] = useState(0);
  const [results, setResults] = useState<boolean[]>([]);
  // The last answer's point is on the board: once the ball is down.
  const [counted, setCounted] = useState(true);
  const [done, setDone] = useState(false);
  const [record, setRecord] = useState(false);
  // The play's clock and what it shows, moved at every frame: `speed` the play's, `waited` the seconds to answer gone,
  // `left` the share of them left at the last tap, `since` the seconds since the answer.
  const clock = useRef({ t: 0, last: 0, speed: 1, waited: 0, left: 0, since: 0, answered: false, again: false });
  const clip = useRef<Clip | null>(null);
  const me = useRef<{ at: Point; speed: number } | null>(null);
  const pending = useRef<Outcome | null>(null);
  const bar = useRef<HTMLDivElement>(null);
  usePhoneScreen();
  // The whole game in sight, its answers under the court included.
  const screen = useRef<HTMLDivElement>(null);
  useEffect(() => {
    screen.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, []);

  const start = (r: Round) => {
    clock.current = { t: 0, last: 0, speed: 1, waited: 0, left: 0, since: 0, answered: false, again: false };
    clip.current = r.kind === 'spot' ? r.clip(null) : r.clip;
    me.current = null;
    pending.current = null;
  };
  // The first round's clip, before the first frame.
  if (!clip.current) {
    start(round);
  }

  const pointsOf = (right: boolean, from = results) => from.filter((r) => r === right).length;
  const told = counted ? results : results.slice(0, -1);
  const [us, them] = [pointsOf(true, told), pointsOf(false, told)];
  // The match's end once `played`: its points are played and no tie is left.
  const ends = (played: boolean[]) => played.length >= QUESTIONS && pointsOf(true, played) !== pointsOf(false, played);
  const before = outcome ? results.slice(0, -1) : results;
  const last = index >= QUESTIONS - 1;
  const matchPoint = last && Math.abs(pointsOf(true, before) - pointsOf(false, before)) <= 1;
  const won = counted && ends(results) && pointsOf(true) > pointsOf(false);

  const reveal = (result: Outcome) => {
    setOutcome(result);
    setResults((r) => [...r, result.good]);
  };
  /** The point is over: whistled, on the board, cheered. */
  const count = (good: boolean, played: boolean[]) => {
    setCounted(true);
    whistle(ends(played) ? 0.9 : 0.35);
    if (good) {
      cheer(ends(played) ? 1 : 0.5);
    }
  };

  const answer = (choice: number | null) => {
    const c = clock.current;
    if (phase !== 'ask' || c.answered) {
      return;
    }
    c.answered = true;
    if (round.kind === 'spot') {
      const from =
        me.current?.at ??
        placeAt(
          clip.current!.movers.find((m) => m.key === round.me)!,
          round.hit,
        );
      const at = reached(from, pick ?? from, round.land - round.hit);
      const metres = distance(at, round.spot);
      // No tap before the hit: missed, wherever the figure stood.
      const good = !!pick && metres <= GOOD_M;
      const next = good ? streak + 1 : 0;
      clip.current = round.clip({ pick: at, from, good });
      // Told when the ball gets there.
      pending.current = { good, metres, late: !pick };
      setScore((s) => s + (pick ? roundPoints(spotPoints(metres), c.left * LIMITS.spot, LIMITS.spot, next) : 0));
      setStreak(next);
    } else {
      const good = choice === round.right;
      const next = good ? streak + 1 : 0;
      setScore((s) => s + roundPoints(good ? 100 : 0, LIMITS.choice - c.waited, LIMITS.choice, next));
      setChosen(choice);
      setStreak(next);
      reveal({ good, late: choice === null });
      count(good, [...results, good]);
    }
    setPhase('play');
  };

  const next = () => {
    // Skipped ahead of the ball's fall, the point counts all the same.
    setCounted(true);
    if (ends(results)) {
      const earned = stars(pointsOf(true));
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
    const shown = clip.current as Clip;
    const dt = c.last ? Math.min(0.1, (now - c.last) / 1000) : 0;
    c.last = now;
    const pace = round.speed ?? 1;
    const was = c.t;
    const board: SceneState['board'] = { teams: [t('game.us'), t('game.them')], score: [us, them], set: '' };
    const find = () =>
      placeAt(
        shown.movers.find((m) => m.key === (round.kind === 'spot' ? round.me : 0))!,
        c.t,
      );
    const views = [...round.cameras].reverse();
    let camera = views.find(([from]) => c.t >= from)?.[1] ?? round.cameras[0][1];
    const marks: NonNullable<SceneState['marks']> = [];
    let moved: { key: number; at: Point } | undefined;
    let tip = round.kind === 'spot' ? { key: round.me, text: t('game.you') } : undefined;
    let referee = STILL;

    if (phase === 'watch') {
      // A spot's play brakes into slow motion, a choice's stops.
      const slow = round.kind === 'spot' ? (round.hit - round.ask) / LIMITS.spot : pace;
      c.speed = round.kind === 'spot' ? slow + (1 - slow) * Math.min(1, Math.max(0, (round.ask - c.t) / BRAKE_S)) : pace;
      c.t = Math.min(round.ask, c.t + dt * c.speed);
      if (c.t >= round.ask) {
        setPhase('ask');
      }
    } else if (phase === 'ask' && round.kind === 'spot') {
      // The player's figure runs to their tap at full speed, the ball still on its way; once there, the play quickens.
      const at = me.current?.at ?? find();
      const far = pick ? distance(at, pick) : 0;
      const step = Math.min(far, SPRINT * dt);
      me.current = { at: pick && far > 0 ? { x: at.x + ((pick.x - at.x) * step) / far, y: at.y + ((pick.y - at.y) * step) / far } : at, speed: dt > 0 ? step / dt : 0 };
      moved = { key: round.me, at: me.current.at };
      const wait = (round.hit - round.ask) / (pick && far === 0 ? PLACED_S : LIMITS.spot);
      c.speed += (wait - c.speed) * Math.min(1, EASE_HZ * dt);
      c.t = Math.min(round.hit, c.t + dt * c.speed);
      if (c.t >= round.hit) {
        answer(null);
      }
    } else if (phase === 'ask') {
      c.waited += dt;
      if (c.waited >= LIMITS.choice) {
        answer(null);
      }
    } else if (round.kind === 'spot') {
      c.t = Math.min(shown.end, c.t + dt);
      const down = pointAt(shown);
      if (pending.current && c.t >= round.land) {
        reveal(pending.current);
        setCounted(false);
        pending.current = null;
      }
      if (down !== null && was < down && c.t >= down) {
        const good = shown.won === 1;
        // Told at this very frame too when the ball fell on the spot.
        count(good, results.length > index ? results : [...results, good]);
      }
      referee = pointPose(shown, c.t);
      camera = calm() ? camera : cheerView(camera, shown, c.t);
    } else {
      c.since += dt;
      const replay = replayAt(round, c.since);
      c.t = replay.t;
      referee = callPose(round.call, c.since);
      camera = c.since < REFEREE_S ? REFEREE_VIEW : views[0][1];
      if (replay.again) {
        const color = round.call.signal === 'down' || round.call.signal === 'rotate' ? '--destructive' : '--point';
        marks.push(...(round.replay.marks ?? []).map((m) => ({ ...m, color })));
        tip = round.replay.counted ? touchCounted(shown, c.t) : undefined;
      }
    }
    // The touches heard as the play passes them; not when it goes back to show one again.
    if (c.t > was) {
      for (const touch of shown.contacts.filter((k) => k.t > was && k.t <= c.t)) {
        hitSound(touch.type, round.kind === 'choice' && phase === 'play' ? round.replay.speed : pace);
      }
    }
    if (bar.current) {
      const left = round.kind === 'spot' ? (round.hit - c.t) / (round.hit - round.ask) : 1 - c.waited / LIMITS.choice;
      bar.current.style.transform = `scaleX(${Math.max(0, Math.min(1, left))})`;
    }
    if (round.kind === 'spot' && pick) {
      marks.push({ ...pick, color: '--foreground' });
    }
    if (round.kind === 'spot' && outcome) {
      marks.push({ ...round.spot, color: '--point' });
    }
    const state = frameAt(shown, c.t, { moved, speed: me.current?.speed ?? 0, wall: now / 1000, tip });
    return { ...state, camera, marks, badges: round.badges, hidden: null, referee, board };
  };

  if (done) {
    return <Results level={level} score={score} us={us} them={them} best={best} record={record} onAgain={onAgain} onBack={onBack} />;
  }

  const place = (at: Point) => {
    const c = clock.current;
    readySounds();
    if (round.kind === 'spot' && !c.answered) {
      c.left = (round.hit - c.t) / (round.hit - round.ask);
      setPick(clamp(at));
    }
  };
  const hint = phase === 'watch' ? { icon: Eye, text: t('game.watch') } : phase === 'ask' && round.kind === 'spot' ? { icon: Pointer, text: t('game.tap') } : null;
  return (
    <div ref={screen} style={themed(level)} className="game-screen mx-auto grid w-full max-w-4xl gap-3">
      <GameScene frame={frame} onFloor={round.kind === 'spot' && phase === 'ask' ? place : undefined} className="game-court aspect-[16/10] rounded-2xl border">
        {/* The slow motion's shade around the court. */}
        <div
          aria-hidden
          className={cn(
            'pointer-events-none absolute inset-0 shadow-[inset_0_0_90px_rgb(0_0_0/0.45)] transition-opacity duration-300',
            phase === 'ask' && round.kind === 'spot' ? 'opacity-100' : 'opacity-0',
          )}
        />
        <div className="pointer-events-none absolute inset-x-0 top-0 grid gap-2 p-2 sm:p-3">
          <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2">
            <Tip label={t('game.levels')}>
              <Button variant="outline" size="icon" aria-label={t('game.levels')} onClick={onBack} className={cn('pointer-events-auto size-9 rounded-full', GLASS)}>
                <ArrowLeft aria-hidden />
              </Button>
            </Tip>
            <Score us={us} them={them} />
            <span className="flex items-center justify-end gap-2">
              {multiplier(streak) > 1 && counted && (
                <span key={multiplier(streak)} className="inline-flex items-center gap-0.5 rounded-full bg-orange-500 px-2 py-1 text-sm font-bold text-white shadow-sm animate-in zoom-in-50">
                  <Flame aria-hidden className="size-4 fill-current" />×{multiplier(streak)}
                </span>
              )}
              <Mute />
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
                {won ? t('game.victory') : outcome.good ? t(`game.good.${level}`) : t(outcome.late ? 'game.late' : 'game.bad')}
              </span>
            </div>
          ) : (
            <div className={cn('mx-auto grid max-w-full justify-items-center rounded-xl px-4 py-2 text-center', GLASS, last && 'ring-2 ring-amber-400')}>
              {/* In the question's card: a badge of its own hid the ball. */}
              {last && <span className="text-sm leading-tight font-bold text-amber-700 dark:text-amber-400">{t(matchPoint ? 'game.matchPoint' : 'game.lastPoint')}</span>}
              <h2 className="m-0 text-base leading-snug font-semibold sm:text-lg">{tt(round.question)}</h2>
            </div>
          )}
        </div>
        {phase === 'ask' && (
          <div className="absolute inset-x-0 bottom-0 h-2 bg-muted/60">
            <div ref={bar} className="h-full origin-left bg-[var(--theme)]" />
          </div>
        )}
        {won && <Confetti />}
      </GameScene>
      <div className="game-panel @container grid min-h-32 content-start gap-2">
        {hint && (
          <p key={hint.text} className="m-0 flex min-h-14 items-center justify-center gap-2 text-center font-medium text-muted-foreground animate-in fade-in">
            <hint.icon aria-hidden className="size-5 shrink-0" />
            {hint.text}
          </p>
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
                  onClick={() => {
                    readySounds();
                    answer(k);
                  }}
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
              {ends(results) ? t('game.results') : t('game.next')}
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

/** A match's end: won or lost, its stars, its points counted up, a record, then to play again or back to the themes. */
function Results({
  level,
  score,
  us,
  them,
  best,
  record,
  onAgain,
  onBack,
}: {
  level: Level;
  score: number;
  us: number;
  them: number;
  best: number;
  record: boolean;
  onAgain: () => void;
  onBack: () => void;
}) {
  const { t } = useTranslation();
  const shown = useCountUp(score);
  return (
    <div style={themed(level)} className="game-screen flex overflow-y-auto p-4">
      <section className="m-auto grid w-[calc(100%-2rem)] max-w-md justify-items-center gap-3 rounded-2xl border bg-[linear-gradient(180deg,color-mix(in_srgb,var(--theme)_22%,var(--card)),var(--card)_55%)] px-6 py-8 text-center [@media(max-height:500px)]:py-4 shadow-[0_5px_0_color-mix(in_srgb,var(--theme)_30%,var(--border))]">
        {/* A phone held sideways has no height for it. */}
        <ThemeIcon level={level} className="size-16 [@media(max-height:500px)]:hidden animate-in zoom-in-50 duration-300" />
        <h2 className="m-0 text-2xl font-bold">{t(us > them ? 'game.victory' : 'game.defeat')}</h2>
        <Score us={us} them={them} />
        <Stars count={stars(us)} pop className="gap-2 [&_svg]:size-12" />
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
        <div className="mt-2 grid w-full gap-3 sm:grid-cols-2">
          <Button onClick={onAgain} className={cn(CHUNKY, THEMED)}>
            {t('game.again')}
          </Button>
          <Button variant="outline" onClick={onBack} className={cn(CHUNKY, 'border-2 bg-card [--edge:var(--border)]')}>
            {t('game.levels')}
          </Button>
        </div>
      </section>
    </div>
  );
}

/** A tap kept on the team's half, a little past its lines. */
const clamp = (at: Point): Point => ({ x: Math.min(10, Math.max(0.2, at.x)), y: Math.min(5.5, Math.max(-5.5, at.y)) });
