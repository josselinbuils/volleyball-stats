import { useTranslation } from 'react-i18next';
import { Play, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Swatch } from '@/components/Swatch';
import { clock } from '@/lib/format';
import { cn } from '@/lib/utils';
import { GROUPS, groupName, match, teamColor, teamRing } from '@/lib/match';
import type { Timeout, TimeoutChange } from '@/lib/review';
import { Tip } from '@/components/Tip';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { Spinner } from '@/components/ui/spinner';

/** A timeout among the rallies: its team to pick, its bounds to move to the video's moment, removed if it is none; one
 * line once its team is known, the video elsewhere. */
export function TimeoutRow({
  timeout,
  current,
  now,
  saving,
  onPlay,
  onChange,
}: {
  timeout: Timeout;
  /** The video is in it. */
  current: boolean;
  /** The video's moment, in seconds. */
  now: number;
  /** The editor's action running (`useRunning`): the button whose `key` it is shows a loader, every one waits. */
  saving: string | null;
  onPlay: (time: number) => void;
  /** `key`: `timeout:START:WHAT`, the button's. */
  onChange: (key: string, change: TimeoutChange) => void;
}) {
  const { t } = useTranslation();
  const { start, end, team } = timeout;
  const key = (what: string | number) => `timeout:${start}:${what}`;
  const on = (what: string | number) => ({ busy: saving === key(what), disabled: saving !== null });
  const time = start / match.fps;
  const endTime = end / match.fps;
  const frame = Math.round(now * match.fps);
  const whole = current || !team;
  return (
    <li
      data-key={`o${start}`}
      data-at={start / match.fps}
      className={cn('grid grid-cols-[minmax(0,1fr)] gap-1.5 rounded-xl p-1.5', current ? 'bg-card shadow-md ring-1 ring-foreground/10' : 'bg-card/70')}
    >
      <div className="flex items-center gap-1.5">
        <Tip label={t('review.reportPlay')}>
          <button
            type="button"
            aria-label={`${t('review.reportPlay')} ${clock(time)}`}
            onClick={() => onPlay(time)}
            className="flex shrink-0 items-center gap-1.5 rounded-md px-1.5 py-1 text-sm tabular-nums outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <Play aria-hidden className="size-3.5 fill-current" />
            {clock(time)} – {clock(endTime)}
          </button>
        </Tip>
        <span className="flex min-w-0 flex-1 items-center gap-1.5 text-sm font-medium">
          <span className="truncate">{t('review.timeout')}</span>
          {!whole && <Swatch color={teamColor(team!)} ring={teamRing(team!)} />}
        </span>
        <Tip label={t('review.timeoutRemove')}>
          <Button variant="ghost" size="icon-sm" aria-label={t('review.timeoutRemove')} {...on('remove')} onClick={() => onChange(key('remove'), { start, end, removed: true })}>
            <X aria-hidden />
          </Button>
        </Tip>
      </div>
      {whole && (
        <>
          <ToggleGroup
            type="single"
            variant="outline"
            size="sm"
            spacing={1.5}
            aria-label={t('review.timeout')}
            className="w-full flex-wrap"
            value={team ? String(team) : ''}
            disabled={saving !== null}
            // A click on the team picked takes it back.
            onValueChange={(picked) => onChange(key(picked || team!), { start, end, team: GROUPS.find((g) => String(g) === picked) ?? null })}
          >
            {GROUPS.map((g) => (
              <ToggleGroupItem key={g} value={String(g)} className="flex-1 bg-card data-[state=on]:border-muted-foreground data-[state=on]:bg-secondary">
                {on(g).busy ? <Spinner /> : <Swatch color={teamColor(g)} ring={teamRing(g)} />}
                {groupName(t, g)}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
          <div className="flex flex-wrap gap-1.5">
            <Button
              variant="outline"
              size="sm"
              className="flex-1 bg-card"
              busy={on('start').busy}
              disabled={frame >= end || saving !== null}
              onClick={() => onChange(key('start'), { start: frame, end, team })}
            >
              {t('review.timeoutStart', { time: clock(now) })}
            </Button>
            <Button
              variant="outline"
              size="sm"
              className="flex-1 bg-card"
              busy={on('end').busy}
              disabled={frame <= start || saving !== null}
              onClick={() => onChange(key('end'), { start, end: frame, team })}
            >
              {t('review.timeoutEnd', { time: clock(now) })}
            </Button>
          </div>
        </>
      )}
    </li>
  );
}
