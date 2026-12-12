import { UserRound } from 'lucide-react';
import { useTranslation } from 'react-i18next';

/** A team's player cards side by side, and a card's box. */
export const SQUAD_GRID = 'grid grid-cols-[repeat(auto-fill,minmax(8rem,1fr))] gap-3';
export const SQUAD_CARD = 'grid content-start overflow-hidden rounded-lg border bg-card';

/** A player's picture at `src`, a figure without one. */
export function Face({ src, alt = '' }: { src: string | null; alt?: string }) {
  return src ? (
    <img src={src} alt={alt} loading="lazy" className="aspect-[3/4] w-full bg-muted object-cover object-top" />
  ) : (
    <span className="grid aspect-[3/4] w-full place-items-center bg-muted text-muted-foreground">
      <UserRound aria-hidden className="size-1/3" strokeWidth={1.25} />
    </span>
  );
}

/** What a player's card holds, in the app's "Équipes" and online: their picture, name, jersey number and the club's other
 * teams they play in. */
export function SquadCard({ src, name, jersey, also }: { src: string | null; name: string; jersey: number | null; also: string[] }) {
  const { t } = useTranslation();
  return (
    <>
      <Face src={src} />
      <span className="grid gap-0.5 p-2.5">
        <span className="flex items-baseline gap-2">
          <span className="min-w-0 flex-1 font-medium [overflow-wrap:anywhere]">{name}</span>
          {jersey !== null && <span className="text-sm text-muted-foreground tabular-nums">#{jersey}</span>}
        </span>
        {also.length > 0 && <span className="text-sm text-muted-foreground">{t('squads.also', { teams: also.join(', ') })}</span>}
      </span>
    </>
  );
}
