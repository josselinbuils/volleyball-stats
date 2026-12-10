import { useTranslation } from 'react-i18next';
import { playerLabel, playerMark, teamColor, teamRing, type Group } from '@/lib/match';
import { cn } from '@/lib/utils';

/** A player's mark in their team's colour, and their name. */
export function Who({ person, g, className }: { person: number; g: Group; className?: string }) {
  const { t } = useTranslation();
  return (
    <span className={cn('flex min-h-8 items-center gap-2', className)}>
      <span
        aria-hidden
        className="inline-grid size-6 shrink-0 place-items-center rounded-full text-xs font-semibold"
        style={{ background: teamColor(g), color: `var(--team${g}-text)`, boxShadow: `inset 0 0 0 1.5px ${teamRing(g)}` }}
      >
        {playerMark(person)}
      </span>
      <span className="break-words">{playerLabel(t, person)}</span>
    </span>
  );
}
