import { useState } from 'react';
import { ArrowDown, ArrowUp } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import { DrillsButton } from '@/components/Drills/Drills';
import { Card } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { goals, MEASURES, type Best, type Measure, type Played, type SeasonData, type SeasonPlayer } from '@/components/Season/helpers/season';
import { CHIP } from '@/components/Stats/helpers/insights';
import { Hint, Tip } from '@/components/Tip';
import { useFormat, type Format } from '@/lib/format';
import { rememberedSeason, rememberSeason } from '@/lib/mySeason';
import { cn } from '@/lib/utils';

const shownValue = (f: Format, measure: Measure, v: number) => (measure === 'points' || measure === 'reach' ? f.dec(v) : measure === 'timing' ? f.signed(v) : f.num(v));
const withUnit = (t: TFunction, f: Format, measure: Measure, v: number) => t(`mySeason.units.${measure}`, { v: shownValue(f, measure, v) });

// The sparkline's box and its margin, in its own units: it stretches with the tile.
const W = 100;
const H = 40;
const PAD = 6;

/** One measure over the matches: its last value, the change from the match before, a line through the matches measured
 * and, under it, the match a dot points at (the last by default). */
function Tile({ measure, values, played, best }: { measure: Measure; values: (number | null)[]; played: Played[]; best?: Best }) {
  const { t } = useTranslation();
  const f = useFormat();
  const [hover, setHover] = useState<number | null>(null);
  const known = values.flatMap((value, match) => (value === null ? [] : [{ value, match }]));
  const unit = (v: number) => withUnit(t, f, measure, v);
  const last = known[known.length - 1];
  const before = known[known.length - 2];
  const delta = before ? last.value - before.value : 0;
  const [low, high] = [Math.min(...known.map((k) => k.value)), Math.max(...known.map((k) => k.value))];
  const x = (k: number) => (known.length === 1 ? W / 2 : PAD + (k * (W - 2 * PAD)) / (known.length - 1));
  const y = (v: number) => (high === low ? H / 2 : PAD + ((high - v) * (H - 2 * PAD)) / (high - low));
  const when = (p: { match: number }) => {
    const { date, opponent } = played[p.match];
    return [date && f.day(date), opponent].filter(Boolean).join(' · ');
  };
  const readOf = (p: { value: number; match: number }) => t('mySeason.read', { value: unit(p.value), when: when(p) });
  return (
    <li className="grid content-start gap-1.5 rounded-lg border px-3 py-2.5">
      <span className="flex items-center gap-1 text-sm text-muted-foreground">
        {t(`mySeason.measures.${measure}`)}
        {measure === 'timing' && <Hint label={t('stats.about.timing')} />}
      </span>
      <span className="flex items-baseline gap-2">
        <span className="text-2xl font-semibold tabular-nums">{unit(last.value)}</span>
        {/* Neither way is better for a hit's timing. */}
        {measure !== 'timing' && Math.abs(delta) >= 0.05 && (
          <span className={cn('flex items-center text-sm font-medium tabular-nums', delta > 0 ? 'text-success' : 'text-muted-foreground')}>
            {delta > 0 ? <ArrowUp aria-hidden className="size-3.5" /> : <ArrowDown aria-hidden className="size-3.5" />}
            {shownValue(f, measure, Math.abs(delta))}
          </span>
        )}
      </span>
      {/* The line stretches with the tile; the dots, HTML on top, stay round. */}
      <div className="relative h-10" role="group" aria-label={t('mySeason.curve', { measure: t(`mySeason.measures.${measure}`) })} onMouseLeave={() => setHover(null)}>
        <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible" aria-hidden>
          {known.length > 1 && (
            <polyline
              points={known.map((p, k) => `${x(k)},${y(p.value)}`).join(' ')}
              fill="none"
              className="stroke-primary"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
              vectorEffect="non-scaling-stroke"
            />
          )}
        </svg>
        {known.map((p, k) => (
          <button
            key={p.match}
            type="button"
            aria-label={readOf(p)}
            onMouseEnter={() => setHover(k)}
            onFocus={() => setHover(k)}
            onBlur={() => setHover(null)}
            className="absolute flex size-6 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring"
            style={{ left: `${(x(k) / W) * 100}%`, top: `${(y(p.value) / H) * 100}%` }}
          >
            <span className={cn('rounded-full border-2 border-card bg-primary', k === known.length - 1 || k === hover ? 'size-3' : 'size-2')} />
          </button>
        ))}
      </div>
      <span className="truncate text-xs text-muted-foreground tabular-nums" aria-live="polite">
        {hover === null ? when(last) : readOf(known[hover])}
      </span>
      {best && <span className="text-xs text-muted-foreground tabular-nums">{t('mySeason.best', { value: unit(best.value) })}</span>}
    </li>
  );
}

/** What the season suggests aiming at in the next match, each with the drills that train it. */
function Goals({ player }: { player: SeasonPlayer }) {
  const { t } = useTranslation();
  const f = useFormat();
  const found = goals(player);
  if (!found.length) {
    return null;
  }
  return (
    <div className="grid gap-2">
      <h3 className="font-semibold">{t('mySeason.goals')}</h3>
      <ul className="grid gap-2 sm:grid-cols-2">
        {found.map((g) => (
          <li key={g.measure} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2.5">
            <span className="grid min-w-0">
              <span className="font-medium">{t('mySeason.goal', { measure: t(`mySeason.measures.${g.measure}`), target: withUnit(t, f, g.measure, g.target) })}</span>
              <span className="text-sm text-muted-foreground">{t(g.back ? 'mySeason.why.back' : 'mySeason.why.next', { last: withUnit(t, f, g.measure, g.last) })}</span>
            </span>
            <DrillsButton skill={g.skill} />
          </li>
        ))}
      </ul>
    </div>
  );
}

/** One player's season, the one this browser said it is: their usual strengths, their measures match after match, then
 * goals for the next. */
export function MySeason({ season }: { season: SeasonData }) {
  const { t } = useTranslation();
  const [key, setKey] = useState(rememberedSeason);
  const player = season.players.find((p) => p.key === key);
  const name = (p: SeasonPlayer) => p.name ?? t('player', { n: p.jersey });
  const pick = (picked: string) => {
    setKey(picked);
    rememberSeason(picked);
  };
  const tiles = player ? MEASURES.filter((measure) => player.values[measure].some((v) => v !== null)) : [];
  return (
    <Card className="gap-3 px-4 py-3.5">
      <h2 className="flex flex-wrap items-center justify-between gap-2 text-lg font-semibold">
        {t('mySeason.title')}
        <Select value={player?.key ?? ''} onValueChange={pick}>
          <SelectTrigger aria-label={t('me.ask')} className="w-full text-base font-normal sm:w-56">
            <SelectValue placeholder={t('me.ask')} />
          </SelectTrigger>
          <SelectContent>
            {season.players.map((p) => (
              <SelectItem key={p.key} value={p.key}>
                {name(p)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </h2>
      {player && (
        <>
          {player.strengths.length > 0 && (
            <span className="flex flex-wrap gap-1.5">
              {player.strengths.map((s) => (
                <Tip tap key={s.key} label={t('season.strengthIn', { count: s.matches, of: player.matches })}>
                  <span tabIndex={0} className={CHIP}>
                    {t(`stats.insights.${s.key}`, { count: s.n, of: s.of })}
                  </span>
                </Tip>
              ))}
            </span>
          )}
          {tiles.length ? (
            <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
              {tiles.map((measure) => (
                <Tile key={measure} measure={measure} values={player.values[measure]} played={season.played} best={player.records[measure]} />
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground">{t('mySeason.none')}</p>
          )}
          <Goals player={player} />
        </>
      )}
    </Card>
  );
}
