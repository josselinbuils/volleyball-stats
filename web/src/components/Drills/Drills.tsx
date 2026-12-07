import { useEffect, useMemo, useState } from 'react';
import { ChevronRight, ChevronsUp, Dumbbell, Footprints, House, Lightbulb, Pause, Play, Timer, Users, type LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { Cause } from '@/components/Coach/helpers/coach';
import { Glyph } from '@/components/Coach/CourtMarks';
import { Button } from '@/components/ui/button';
import { Tip } from '@/components/Tip';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Ball } from '@/components/Ball';
import { CHIP, Chips } from '@/components/Chips';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Toggle } from '@/components/ui/toggle';
import { DRILLS, SKILLS, WALL, drillsOf, type At, type Diagram, type Drill, type Skill } from '@/components/Drills/helpers/drills';
import { beats, type Beat } from '@/components/Drills/helpers/motion';
import { cn } from '@/lib/utils';

// A player's dot and the feeder's square, half their size, an arrowhead's length and half width, in metres.
const DOT = 0.42;
const HEAD = 0.5;
const WING = 0.28;
// How far an arrow stays from a marker at its end.
const GAP = DOT + 0.15;

/** An arrow from `from` to `to`, kept off the markers standing at its ends (`at`). */
function Arrow({ from, to, at, ball }: { from: At; to: At; at: At[]; ball?: boolean }) {
  const far = Math.hypot(to[0] - from[0], to[1] - from[1]);
  const [dx, dy] = [(to[0] - from[0]) / far, (to[1] - from[1]) / far];
  const off = (p: At) => (at.some(([x, y]) => Math.hypot(x - p[0], y - p[1]) < 0.05) ? GAP : 0);
  const [x1, y1] = [from[0] + dx * off(from), from[1] + dy * off(from)];
  const [x2, y2] = [to[0] - dx * off(to), to[1] - dy * off(to)];
  const [bx, by] = [x2 - dx * HEAD, y2 - dy * HEAD];
  const colour = ball ? 'var(--muted-foreground)' : 'var(--foreground)';
  return (
    <g>
      <line x1={x1} y1={y1} x2={bx} y2={by} stroke={colour} strokeWidth={1.5} strokeDasharray={ball ? '4 3' : undefined} vectorEffect="non-scaling-stroke" />
      <polygon points={`${x2},${y2} ${bx - dy * WING},${by + dx * WING} ${bx + dy * WING},${by - dx * WING}`} fill={colour} />
    </g>
  );
}

// The pause between two beats and after the last, in seconds.
const BREATH = 0.25;
const HOLD = 1.2;

const lerp = (a: At, b: At, p: number): At => [a[0] + (b[0] - a[0]) * p, a[1] + (b[1] - a[1]) * p];
const ease = (p: number) => (p < 0.5 ? 2 * p * p : 1 - (-2 * p + 2) ** 2 / 2);

/** Seconds since `on` turned true, a frame at a time; 0 while off. */
function useClock(on: boolean) {
  const [time, setTime] = useState(0);
  useEffect(() => {
    if (!on) {
      setTime(0);
      return;
    }
    const start = performance.now();
    let frame = requestAnimationFrame(function tick(now) {
      setTime((now - start) / 1000);
      frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [on]);
  return time;
}

/** Where the drill stands at `time` (looping): the beat playing, how far through it (eased), or the hold after the last. */
function moment(all: Beat[], time: number) {
  const loop = all.reduce((sum, b) => sum + b.seconds + BREATH, 0) + HOLD;
  let left = time % loop;
  for (let k = 0; k < all.length; k++) {
    if (left < all[k].seconds) {
      return { beat: k, p: ease(left / all[k].seconds) };
    }
    left -= all[k].seconds;
    if (left < BREATH) {
      return { beat: k, p: 1 };
    }
    left -= BREATH;
  }
  return { beat: all.length, p: 1 };
}

// A home drill's room drawn this many times bigger than the court: its few metres fill the same card.
const ROOM = 3;
const scaled = (d: Diagram): Diagram => {
  const by = ([x, y]: At): At => [x * ROOM, y * ROOM];
  const path = ([a, b]: [At, At]): [At, At] => [by(a), by(b)];
  return {
    players: d.players.map(by),
    feeders: d.feeders?.map(by),
    balls: d.balls?.map(path),
    runs: d.runs?.map(path),
    zones: d.zones?.map(([x, y, w, h]) => [x * ROOM, y * ROOM, w * ROOM, h * ROOM]),
  };
};

/** The whole court seen from the side, the trained side on the left, one unit a metre, or for a `home` drill a room, its
 * wall on the left; `playing`, the drill played: the balls flying their paths and the players running theirs, a beat after
 * another (`beats`). */
export function DrillCourt({ diagram, home = false, playing = false }: { diagram: Diagram; home?: boolean; playing?: boolean }) {
  const d = useMemo(() => (home ? scaled(diagram) : diagram), [diagram, home]);
  const at = [...d.players, ...(d.feeders ?? [])];
  const all = useMemo(() => beats(d), [d]);
  const time = useClock(playing && all.length > 0);
  const now = playing && all.length ? moment(all, time) : null;
  const runs = d.runs ?? [];
  const beatOf = (kind: 'balls' | 'runs', k: number) => all.findIndex((b) => b[kind].includes(k));
  // Each run's runner once it has started, unless a later run of the same player has.
  const runners = now
    ? runs.flatMap(([from, to], r) => {
        const beat = beatOf('runs', r);
        const later = runs.some(([other], o) => o !== r && other[0] === from[0] && other[1] === from[1] && beatOf('runs', o) > beat && beatOf('runs', o) <= now.beat);
        return beat > now.beat || later ? [] : [{ from, at: beat === now.beat ? lerp(from, to, now.p) : to }];
      })
    : [];
  const flying = now && now.beat < all.length && now.p < 1 ? all[now.beat].balls.map((b) => lerp(d.balls![b][0], d.balls![b][1], now.p)) : [];
  const left = (p: At) => runners.some(({ from }) => from[0] === p[0] && from[1] === p[1]);
  return (
    <svg aria-hidden viewBox="-10.5 -5 21 10" className="block h-auto w-full">
      {home ? (
        <>
          <rect x={WALL * ROOM} y={-5} width={21} height={10} className="fill-court" />
          <rect x={-10.5} y={-5} width={10.5 + WALL * ROOM} height={10} fill="var(--muted-foreground)" opacity={0.45} />
        </>
      ) : (
        <>
          <rect x={-9} y={-4.5} width={18} height={9} className="fill-court" />
          <rect x={-9} y={-4.5} width={18} height={9} className="court-line" />
          {[-3, 3].map((x) => (
            <line key={x} x1={x} x2={x} y1={-4.5} y2={4.5} className="court-line" />
          ))}
        </>
      )}
      {d.zones?.map(([x, y, w, h], k) => (
        <rect key={k} x={x} y={y} width={w} height={h} rx={0.3} fill="var(--primary)" opacity={0.22} />
      ))}
      {!home && <line x1={0} x2={0} y1={-5} y2={5} stroke="var(--muted-foreground)" strokeWidth={3} strokeLinecap="round" vectorEffect="non-scaling-stroke" />}
      <g opacity={now ? 0.45 : 1} className="transition-opacity">
        {d.runs?.map(([from, to], k) => (
          <Arrow key={k} from={from} to={to} at={at} />
        ))}
        {d.balls?.map(([from, to], k) => (
          <Arrow key={k} from={from} to={to} at={at} ball />
        ))}
      </g>
      {d.players.map(([x, y], k) => (
        <circle key={k} cx={x} cy={y} r={DOT} fill="var(--primary)" stroke="var(--background)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" opacity={left([x, y]) ? 0.3 : 1} />
      ))}
      {d.feeders?.map(([x, y], k) => (
        <rect key={k} x={x - DOT} y={y - DOT} width={2 * DOT} height={2 * DOT} rx={0.1} fill="var(--foreground)" stroke="var(--background)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
      ))}
      {runners.map(({ at: [x, y] }, k) => (
        <circle key={k} cx={x} cy={y} r={DOT} fill="var(--primary)" stroke="var(--background)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
      ))}
      {/* The ball grows at the top of its flight. */}
      {flying.map(([x, y], k) => (
        <Ball key={k} x={x} y={y} r={0.34 + 0.2 * Math.sin(Math.PI * (now?.p ?? 0))} />
      ))}
    </svg>
  );
}

/** What the diagrams draw; `wall`, a home drill's too. */
function Legend({ wall }: { wall?: boolean }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      <Glyph label={t('drills.legend.player')}>
        <circle r={0.9} fill="var(--primary)" />
      </Glyph>
      <Glyph label={t('drills.legend.feeder')}>
        <rect x={-0.8} y={-0.8} width={1.6} height={1.6} fill="var(--foreground)" />
      </Glyph>
      <Glyph label={t('drills.legend.ball')}>
        <line x1={-1} x2={1} y1={0} y2={0} stroke="var(--muted-foreground)" strokeWidth={0.5} strokeDasharray="0.5 0.35" />
      </Glyph>
      <Glyph label={t('drills.legend.run')}>
        <line x1={-1} x2={1} y1={0} y2={0} stroke="var(--foreground)" strokeWidth={0.5} />
      </Glyph>
      <Glyph label={t('drills.legend.zone')}>
        <rect x={-0.9} y={-0.9} width={1.8} height={1.8} rx={0.3} fill="var(--primary)" opacity={0.35} />
      </Glyph>
      {wall && (
        <Glyph label={t('drills.legend.wall')}>
          <rect x={-0.9} y={-0.9} width={1.8} height={1.8} fill="var(--muted-foreground)" opacity={0.45} />
        </Glyph>
      )}
    </div>
  );
}

// A fitness drill's picture in place of a diagram, as big.
const FITNESS: Record<string, LucideIcon> = { fitnessBalance: Footprints, fitnessLanding: ChevronsUp, fitnessShoulder: Dumbbell, fitnessPlank: Timer };

const STILL = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

/** A fitness drill's picture: its icon on the court's colour, as big as a diagram, level with the cards beside it (none on a
 * phone's one column). */
function FitnessPicture({ icon: Icon }: { icon: LucideIcon }) {
  return (
    <div aria-hidden className="grid aspect-[21/10] place-items-center max-sm:hidden rounded-md bg-court text-muted-foreground">
      <Icon className="size-12" strokeWidth={1.5} />
    </div>
  );
}

/** A drill's card; `themed`, its chip naming its skill (in a list of drills from several, all done alone at home). */
function DrillItem({ drill, themed }: { drill: Drill; themed?: boolean }) {
  const { t } = useTranslation();
  const text = (part: string) => t(`drills.items.${drill.id}.${part}`);
  const moves = useMemo(() => !!drill.diagram && beats(drill.diagram).length > 0, [drill.diagram]);
  // Played while a mouse is over the card (unless motion is reduced), or from its button, a tap on a touch screen.
  const [over, setOver] = useState(false);
  const [on, setOn] = useState(false);
  const playing = moves && (on || over);
  return (
    <li className="flex flex-col gap-2.5 rounded-xl border bg-card p-3 shadow-xs" onPointerEnter={(e) => e.pointerType === 'mouse' && !STILL && setOver(true)} onPointerLeave={() => setOver(false)}>
      <span className="flex items-start justify-between gap-2">
        <b className="font-semibold">{text('name')}</b>
        <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
          {themed ? null : drill.home ? <House aria-hidden className="size-3" /> : <Users aria-hidden className="size-3" />}
          {themed ? t(`drills.skills.${drill.skill}`) : drill.home ? t('drills.home') : t('drills.players', { count: drill.players })}
        </span>
      </span>
      {drill.diagram ? (
        <div className="relative overflow-hidden rounded-md">
          <DrillCourt diagram={drill.diagram} home={drill.home} playing={playing} />
          {moves && (
            <Tip label={t(playing ? 'drills.stop' : 'drills.play')}>
              <Button
                variant="outline"
                size="icon"
                aria-label={t(playing ? 'drills.stop' : 'drills.play')}
                aria-pressed={playing}
                onClick={() => {
                  setOn(!playing);
                  setOver(false);
                }}
                className="absolute right-1.5 bottom-1.5 size-8 rounded-full bg-background/85 shadow-sm backdrop-blur"
              >
                {playing ? <Pause aria-hidden /> : <Play aria-hidden className="translate-x-px" />}
              </Button>
            </Tip>
          )}
        </div>
      ) : (
        <FitnessPicture icon={FITNESS[drill.id] ?? Dumbbell} />
      )}
      <p className="m-0 text-sm leading-relaxed">{text('how')}</p>
      {/* At the card's foot, level with the cards beside it. */}
      <p className="m-0 mt-auto flex gap-2 rounded-md bg-primary/8 px-2.5 py-2 text-sm leading-relaxed">
        <Lightbulb aria-hidden className="mt-0.5 size-4 shrink-0 text-primary" />
        <span>
          <span className="font-semibold">{t('drills.key')}</span> {text('key')}
        </span>
      </p>
    </li>
  );
}

/** A button opening `skill`'s drills; `row`, a card's last row, full width under a line. */
export function DrillsButton({ skill, className, row }: { skill: Cause; className?: string; row?: boolean }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const drills = drillsOf(skill);
  if (!drills.length) {
    return null;
  }
  return (
    <>
      {row ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className={cn(
            'flex w-full items-center gap-2.5 border-t px-2.5 py-2 text-left text-sm font-medium text-muted-foreground transition-colors outline-none hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset',
            className,
          )}
        >
          <span aria-hidden className="inline-grid w-6 shrink-0 place-items-center">
            <Dumbbell className="size-4" />
          </span>
          <span className="flex-1">{t('drills.open')}</span>
          <ChevronRight aria-hidden className="size-3.5 shrink-0" />
        </button>
      ) : (
        <Button variant="outline" size="sm" className={cn('bg-card', className)} onClick={() => setOpen(true)}>
          <Dumbbell aria-hidden data-icon="inline-start" />
          {t('drills.open')}
        </Button>
      )}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent container={document.fullscreenElement} className="max-h-[90dvh] grid-rows-[auto_auto_minmax(0,1fr)] sm:max-w-xl">
          <DialogHeader>
            <DialogTitle>{t(`drills.skills.${skill}`)}</DialogTitle>
            <DialogDescription>{t(drills.some((d) => d.home) ? 'drills.captionHome' : 'drills.caption')}</DialogDescription>
          </DialogHeader>
          <Legend wall={drills.some((d) => d.home)} />
          <ul className="-mx-1 grid gap-3 overflow-y-auto px-1 pb-1">
            {drills.map((d) => (
              <DrillItem key={d.id} drill={d} />
            ))}
          </ul>
        </DialogContent>
      </Dialog>
    </>
  );
}

/** Every drill, picked by the skill to work on (all of them grouped by skill, or one skill's), how many the viewer are and
 * whether they are at home. */
// The counts to pick: 1 to one fewer than the biggest drill needs (that many or more is any count).
const COUNTS = ['all', ...Array.from({ length: Math.max(...DRILLS.map((d) => d.players)) - 1 }, (_, k) => String(k + 1))];

export function DrillList() {
  const { t } = useTranslation();
  const [skill, setSkill] = useState<Skill | 'all'>('all');
  // How many the viewer are: the drills needing no more ('all' for any).
  const [count, setCount] = useState<string>('all');
  const [home, setHome] = useState(false);
  const fits = (d: Drill) => (!home || !!d.home) && (count === 'all' || d.players <= Number(count));
  const of = (s: Skill) => drillsOf(s).filter(fits);
  // Grouped under the skills' titles, unless one is picked or home drills only are shown (one or two each): one list then.
  const grouped = skill === 'all' && !home;
  const shown = (
    grouped ? SKILLS.map((s): [Skill | null, Drill[]] => [s, of(s)]) : [[null, DRILLS.filter((d) => (skill === 'all' || d.skill === skill) && fits(d))] as [Skill | null, Drill[]]]
  ).filter(([, list]) => list.length);
  return (
    <section className="grid gap-3">
      <h2 className="text-lg font-semibold">{t('drills.title')}</h2>
      <Chips
        small
        label={t('drills.filter')}
        value={skill}
        onChange={setSkill}
        options={[
          { value: 'all' as const, label: t('drills.all', { count: DRILLS.filter(fits).length }) },
          // A skill with nothing to show leaves, unless picked.
          ...SKILLS.filter((v) => v === skill || of(v).length).map((v) => ({ value: v, label: t(`drills.skills.${v}`) })),
        ]}
      />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
          <Users aria-hidden className="size-4" />
          <span className="max-sm:sr-only">{t('drills.count')}</span>
        </span>
        <Select value={count} onValueChange={setCount}>
          <SelectTrigger aria-label={t('drills.count')} className="h-8 rounded-full bg-card">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {COUNTS.map((v) => (
              <SelectItem key={v} value={v}>
                {v === 'all' ? t('drills.anyCount') : v === '1' ? t('drills.alone') : v}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Toggle variant="outline" pressed={home} onPressedChange={setHome} className={cn(CHIP, 'h-8 px-3 text-sm')}>
          <House aria-hidden />
          {t('drills.atHome')}
        </Toggle>
        <div className="w-full sm:ml-auto sm:w-auto">
          <Legend wall={shown.some(([, list]) => list.some((d) => d.home && d.diagram))} />
        </div>
      </div>
      {shown.length ? (
        shown.map(([s, list]) => (
          <section key={s ?? 'one'} className="grid gap-3 not-first-of-type:mt-3">
            {s && (
              <h3 className="m-0 flex items-center gap-2 text-lg font-semibold">
                {t(`drills.skills.${s}`)}
                <span className="rounded-full bg-muted px-2 text-xs leading-5 font-medium text-muted-foreground tabular-nums">{list.length}</span>
                <span aria-hidden className="h-px flex-1 bg-border" />
              </h3>
            )}
            <ul className="m-0 grid list-none gap-3 p-0 sm:grid-cols-2 lg:grid-cols-3">
              {list.map((d) => (
                <DrillItem key={d.id} drill={d} themed={home && skill === 'all'} />
              ))}
            </ul>
          </section>
        ))
      ) : (
        <p className="text-muted-foreground">{home ? t('drills.noneHome') : t('drills.none', { count: Number(count) })}</p>
      )}
    </section>
  );
}
