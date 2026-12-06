import { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowLeft, BookOpen, Flame, Hand, Shield, Star, Umbrella, type LucideIcon } from 'lucide-react';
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

function Stars({ count, className }: { count: number; className?: string }) {
  const { t } = useTranslation();
  return (
    <span role="img" aria-label={t('game.stars', { count })} className={cn('inline-flex gap-0.5', className)}>
      {[0, 1, 2].map((k) => (
        <Star key={k} aria-hidden className={cn('size-4', k < count ? 'fill-amber-400 text-amber-400' : 'text-muted-foreground/40')} />
      ))}
    </span>
  );
}

/** The themes, each with its best. */
function Levels({ best, onPick }: { best: Best; onPick: (level: Level) => void }) {
  const { t } = useTranslation();
  return (
    <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {LEVELS.map((level) => {
        const Icon = ICONS[level];
        const mine = best[level];
        return (
          <li key={level}>
            <button type="button" onClick={() => onPick(level)} className="group block h-full w-full rounded-[10px] text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
              <Card className="h-full gap-1.5 px-4 py-3.5 transition-colors group-hover:bg-muted">
                <span className="flex items-center justify-between gap-2">
                  <span className="grid size-9 place-items-center rounded-full bg-primary/10 text-primary">
                    <Icon aria-hidden className="size-5" />
                  </span>
                  <Stars count={mine?.stars ?? 0} />
                </span>
                <h2 className="text-lg leading-snug font-semibold group-hover:underline">{t(`game.level.${level}`)}</h2>
                <span className="text-sm text-muted-foreground">{t(`game.about.${level}`)}</span>
                {mine && <span className="text-sm text-muted-foreground tabular-nums">{t('game.best', { best: mine.score })}</span>}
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
  const [right, setRight] = useState(0);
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
    setRight((n) => n + (result.good ? 1 : 0));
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
      <Card className="mx-auto grid w-full max-w-md justify-items-center gap-3 px-6 py-6 text-center">
        <h2 className="text-lg font-semibold">{t(`game.level.${level}`)}</h2>
        <Stars count={earned} className="[&_svg]:size-8" />
        <p className="text-4xl font-semibold tabular-nums">{t('game.points', { count: score })}</p>
        <p className="text-muted-foreground">{record ? <span className="font-medium text-[var(--point)]">{t('game.record')}</span> : t('game.best', { best })}</p>
        <p className="text-muted-foreground">{t('game.right', { count: right, of: QUESTIONS })}</p>
        <div className="flex flex-wrap justify-center gap-2">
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
    <div className="mx-auto grid w-full max-w-4xl gap-3">
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft aria-hidden data-icon="inline-start" />
          {t('game.levels')}
        </Button>
        <span className="ml-auto text-sm text-muted-foreground tabular-nums">{t('game.question', { n: index + 1, count: list.length })}</span>
        {multiplier(streak) > 1 && (
          <span className="inline-flex items-center gap-1 rounded-full bg-orange-500/15 px-2 py-0.5 text-sm font-medium text-orange-600 dark:text-orange-400">
            <Flame aria-hidden className="size-4" />×{multiplier(streak)}
          </span>
        )}
        <span className="font-semibold tabular-nums">{t('game.points', { count: score })}</span>
      </div>
      <GameScene frame={frame} onFloor={round.kind === 'spot' && phase === 'ask' ? (at) => setPick(clamp(at)) : undefined}>
        <p className="absolute top-2 left-2 m-0 max-w-[85%] rounded-md bg-card/85 px-2 py-1 text-sm font-medium">{tt(round.question)}</p>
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
            {round.choices.map((choice, k) => (
              <Button
                key={k}
                size="lg"
                variant={phase === 'play' && k === round.right ? 'default' : 'outline'}
                className={cn(phase === 'play' && k === chosen && k !== round.right && 'border-destructive text-destructive')}
                disabled={phase !== 'ask'}
                onClick={() => answer(k)}
              >
                {tt(choice)}
              </Button>
            ))}
          </div>
        )}
        {phase === 'play' && !outcome && <p className="m-0 text-muted-foreground">{t('game.watch')}</p>}
        {outcome && (
          <div className="grid gap-2 animate-in fade-in slide-in-from-bottom-1">
            <p className="m-0 flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span className={cn('text-lg font-semibold', outcome.good ? 'text-[var(--point)]' : 'text-destructive')}>
                {outcome.good ? t(`game.good.${level}`) : t(outcome.late ? 'game.late' : 'game.bad')}
              </span>
              {outcome.metres !== undefined && <span className="text-sm text-muted-foreground">{t('game.metres', { metres: f.dec(outcome.metres) })}</span>}
              {outcome.points > 0 && <span className="font-semibold tabular-nums animate-in zoom-in-50 duration-300">+{outcome.points}</span>}
            </p>
            <p className="m-0">{tt(round.why)}</p>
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
      <div className="h-full origin-left bg-primary" style={{ transform: `scaleX(${running ? 0 : 1})`, transition: running ? `transform ${seconds}s linear` : 'none' }} />
    </div>
  );
}
