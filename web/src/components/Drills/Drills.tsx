import { useEffect, useMemo, useState } from 'react';
import { ChevronRight, Dumbbell, Lightbulb, Pause, Play, Users } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { Cause } from '@/components/Coach/helpers/coach';
import { Glyph } from '@/components/Coach/CourtMarks';
import { Button } from '@/components/ui/button';
import { Tip } from '@/components/Tip';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { DRILLS, SKILLS, drillsOf, type At, type Diagram, type Drill } from '@/components/Drills/helpers/drills';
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

/** The whole court seen from the side, the trained side on the left, one unit a metre; `playing`, the drill played: the
 * balls flying their paths and the players running theirs, a beat after another (`beats`). */
export function DrillCourt({ diagram: d, playing = false }: { diagram: Diagram; playing?: boolean }) {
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
      <rect x={-9} y={-4.5} width={18} height={9} className="fill-court" />
      <rect x={-9} y={-4.5} width={18} height={9} className="court-line" />
      {[-3, 3].map((x) => (
        <line key={x} x1={x} x2={x} y1={-4.5} y2={4.5} className="court-line" />
      ))}
      {d.zones?.map(([x, y, w, h], k) => (
        <rect key={k} x={x} y={y} width={w} height={h} rx={0.3} fill="var(--primary)" opacity={0.22} />
      ))}
      <line x1={0} x2={0} y1={-5} y2={5} stroke="var(--muted-foreground)" strokeWidth={3} strokeLinecap="round" vectorEffect="non-scaling-stroke" />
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
        <circle key={k} cx={x} cy={y} r={0.3 + 0.18 * Math.sin(Math.PI * (now?.p ?? 0))} fill="#fbbf24" stroke="#78350f" strokeWidth={1.2} vectorEffect="non-scaling-stroke" />
      ))}
    </svg>
  );
}

/** What the diagrams draw. */
function Legend() {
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
    </div>
  );
}

const STILL = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

function DrillItem({ drill }: { drill: Drill }) {
  const { t } = useTranslation();
  const text = (part: string) => t(`drills.items.${drill.id}.${part}`);
  const moves = useMemo(() => beats(drill.diagram).length > 0, [drill.diagram]);
  // Played while a mouse is over the card (unless motion is reduced), or from its button, a tap on a touch screen.
  const [over, setOver] = useState(false);
  const [on, setOn] = useState(false);
  const playing = moves && (on || over);
  return (
    <li
      className="grid content-start gap-2.5 rounded-xl border bg-card p-3 shadow-xs"
      onPointerEnter={(e) => e.pointerType === 'mouse' && !STILL && setOver(true)}
      onPointerLeave={() => setOver(false)}
    >
      <span className="flex items-start justify-between gap-2">
        <b className="font-semibold">{text('name')}</b>
        <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
          <Users aria-hidden className="size-3" />
          {t('drills.players', { count: drill.players })}
        </span>
      </span>
      <div className="relative overflow-hidden rounded-md">
        <DrillCourt diagram={drill.diagram} playing={playing} />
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
      <p className="m-0 text-sm leading-relaxed">{text('how')}</p>
      <p className="m-0 flex gap-2 rounded-md bg-primary/8 px-2.5 py-2 text-sm leading-relaxed">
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
            <DialogDescription>{t('drills.caption')}</DialogDescription>
          </DialogHeader>
          <Legend />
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

/** Every drill, picked by the skill to work on: all of them grouped by skill, or one skill's. */
export function DrillList() {
  const { t } = useTranslation();
  const [skill, setSkill] = useState<Cause | 'all'>('all');
  const shown = skill === 'all' ? SKILLS : [skill];
  return (
    <section className="grid gap-3">
      <h2 className="text-lg font-semibold">{t('drills.title')}</h2>
      <ToggleGroup type="single" variant="outline" value={skill} onValueChange={(v) => v && setSkill(v as Cause | 'all')} aria-label={t('drills.filter')} className="w-full flex-wrap">
        {(['all', ...SKILLS] as const).map((v) => (
          <ToggleGroupItem
            key={v}
            value={v}
            className="h-9 rounded-full bg-card px-4 text-[15px] max-sm:h-8 max-sm:px-3 max-sm:text-sm data-[state=on]:bg-primary data-[state=on]:text-primary-foreground"
          >
            {v === 'all' ? t('drills.all', { count: DRILLS.length }) : t(`drills.short.${v}`)}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <Legend />
      {shown.map((s) => (
        <section key={s} className="grid gap-2">
          {skill === 'all' && <h3 className="font-semibold">{t(`drills.skills.${s}`)}</h3>}
          <ul className="m-0 grid list-none gap-3 p-0 sm:grid-cols-2 lg:grid-cols-3">
            {drillsOf(s).map((d) => (
              <DrillItem key={d.id} drill={d} />
            ))}
          </ul>
        </section>
      ))}
    </section>
  );
}
