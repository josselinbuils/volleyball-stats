import { useState } from 'react';
import { ChevronRight, Dumbbell } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { Cause } from '@/components/Coach/helpers/coach';
import { Glyph } from '@/components/Coach/CourtMarks';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { DRILLS, SKILLS, drillsOf, type At, type Diagram, type Drill } from '@/components/Drills/helpers/drills';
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

/** The whole court seen from the side, the trained side on the left, one unit a metre. */
export function DrillCourt({ diagram: d }: { diagram: Diagram }) {
  const at = [...d.players, ...(d.feeders ?? [])];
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
      {d.runs?.map(([from, to], k) => (
        <Arrow key={k} from={from} to={to} at={at} />
      ))}
      {d.balls?.map(([from, to], k) => (
        <Arrow key={k} from={from} to={to} at={at} ball />
      ))}
      {d.players.map(([x, y], k) => (
        <circle key={k} cx={x} cy={y} r={DOT} fill="var(--primary)" stroke="var(--background)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
      ))}
      {d.feeders?.map(([x, y], k) => (
        <rect key={k} x={x - DOT} y={y - DOT} width={2 * DOT} height={2 * DOT} rx={0.1} fill="var(--foreground)" stroke="var(--background)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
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

function DrillItem({ drill }: { drill: Drill }) {
  const { t } = useTranslation();
  const text = (part: string) => t(`drills.items.${drill.id}.${part}`);
  return (
    <li className="grid content-start gap-2 rounded-lg border bg-card px-3 py-2.5">
      <span className="flex items-baseline justify-between gap-2">
        <b className="font-semibold">{text('name')}</b>
        <span className="shrink-0 text-xs text-muted-foreground">{t('drills.players', { count: drill.players })}</span>
      </span>
      <DrillCourt diagram={drill.diagram} />
      <p className="m-0">{text('how')}</p>
      <p className="m-0 text-muted-foreground">
        <span className="font-medium text-foreground">{t('drills.key')}</span> {text('key')}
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
