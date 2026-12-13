import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Play, TriangleAlert } from 'lucide-react';
import { Swatch } from '@/components/Swatch';
import { Tip } from '@/components/Tip';
import { cn } from '@/lib/utils';
import { teamColor, teamRing, type Group } from '@/lib/match';

/** A rally checked, folded or open: light green, opaque for what scrolls under an open one's header. */
export const CHECKED_BG = 'bg-[color-mix(in_srgb,var(--success-fill)_8%,var(--card))]';
/** A rally's light border, for it to stand out on the list's grey. */
export const rallyRing = (checked: boolean) => cn('ring-1', checked ? 'ring-success-fill/35' : 'ring-foreground/10');

/** A rally of the touches' list the video is not in: its header (`children`), and under it an action per touch, a click
 * plays it. `at`: when the list's rail reaches it. */
export function FoldedRally({
  k,
  at,
  checked,
  touches,
  onPlay,
  children,
}: {
  k: number;
  at: number;
  checked: boolean;
  /** `about`: who and when, its tip; `warned`: something looks wrong in it. */
  touches: { frame: number; time: number; team: Group; type: string; result: string; about: string; warned: boolean }[];
  onPlay: (time: number) => void;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <li data-rally={k} className={cn('rounded-xl p-1', rallyRing(checked), checked ? CHECKED_BG : 'bg-card/70')}>
      <div data-key={`r${k}`} data-at={at}>
        {children}
      </div>
      {touches.length > 0 && (
        <div className="flex flex-wrap gap-1.5 px-2 pt-0.5 pb-1.5">
          {touches.map((touch) => (
            <Tip key={touch.frame} label={touch.about}>
              <button
                type="button"
                onClick={() => onPlay(touch.time)}
                className="group/pill flex h-6 items-center gap-1.5 rounded-full bg-foreground/6 px-2 text-xs outline-none hover:bg-card hover:ring-1 hover:ring-foreground/40 focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <Swatch color={teamColor(touch.team)} ring={teamRing(touch.team)} className="group-hover/pill:hidden" />
                <Play aria-hidden className="hidden size-2.5 shrink-0 fill-current group-hover/pill:block" />
                {t(`types.${touch.type}`)}
                {touch.result !== 'play' && <span className="text-muted-foreground">{t(`results.${touch.result}`)}</span>}
                {touch.warned && <TriangleAlert aria-hidden className="size-3 shrink-0 text-warning" />}
              </button>
            </Tip>
          ))}
        </div>
      )}
    </li>
  );
}
