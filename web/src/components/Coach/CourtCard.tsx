import type { ReactNode } from 'react';
import { Play } from 'lucide-react';
import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';
import { Tip } from '@/components/Tip';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { contacts, match, playerLabel, type Contact } from '@/lib/match';
import { usePlayer } from '@/lib/player';
import { contactClips } from '@/lib/playlist';
import { cn } from '@/lib/utils';

// The player select's value for nobody.
const NOBODY = 'nobody';

/** `found` with each player's label, by it. */
export const byLabel = <P extends { key: string; person: number }>(t: TFunction, found: P[]): (P & { label: string })[] =>
  found.map((p) => ({ ...p, label: playerLabel(t, p.person) ?? p.key })).sort((a, b) => a.label.localeCompare(b.label));

/** The player whose places show on the courts, or nobody. */
export function PlayerSelect({ players, value, onChange }: { players: { key: string; label: string }[]; value: string | null; onChange: (key: string | null) => void }) {
  const { t } = useTranslation();
  return (
    <Select value={value ?? NOBODY} onValueChange={(v) => onChange(v === NOBODY ? null : v)}>
      <SelectTrigger aria-label={t('coach.placement.pick')} className="w-full bg-card sm:w-56">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={NOBODY}>{t('coach.placement.nobody')}</SelectItem>
        {players.map((p) => (
          <SelectItem key={p.key} value={p.key}>
            {p.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** A court under its `title`, replaying the touches of `off` (the picked player 1 m or more off their spot) under `playing`. */
export function CourtCard({ title, titleClass, off, playing, children }: { title: ReactNode; titleClass?: string; off: Contact[]; playing: (t: TFunction) => string; children: ReactNode }) {
  const { t } = useTranslation();
  const { play } = usePlayer();
  const body = (
    <>
      <span className={cn('flex items-start justify-between gap-2', titleClass)}>
        {title}
        {off.length > 0 && <Play aria-hidden className="mt-1 size-3.5 shrink-0 text-muted-foreground" />}
      </span>
      {children}
    </>
  );
  const box = 'flex size-full flex-col gap-1.5 rounded-lg border bg-card px-2.5 py-2 text-left';
  return (
    <li>
      {off.length ? (
        <Tip label={t('watchN', { count: off.length })}>
          <button
            type="button"
            onClick={() =>
              play(
                playing,
                contactClips(
                  off.toSorted((a, b) => a.t - b.t),
                  match.duration,
                  contacts,
                ).map(({ player: _, name: __, ...clip }) => clip),
              )
            }
            className={cn(box, 'transition-colors outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50')}
          >
            {body}
          </button>
        </Tip>
      ) : (
        <div className={box}>{body}</div>
      )}
    </li>
  );
}
