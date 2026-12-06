import { useTranslation } from 'react-i18next';
import { Tip } from '@/components/Tip';
import { cn } from '@/lib/utils';
import { clock } from '@/lib/format';
import { GOLD } from '@/components/Stats/helpers/cardPicture';
import type { Stats } from '@/components/Stats/helpers/stats';

export const GOLD_CSS = `linear-gradient(135deg, ${GOLD.map(([at, c]) => `${c} ${at * 100}%`).join(', ')})`;

/** The MVP badge, why on hover, focus or tap. `seconds` is the player's time on the court. */
export function Mvp({ stats, seconds, className }: { stats: Stats; seconds: number; className?: string }) {
  const { t } = useTranslation();
  const points = stats.points.length;
  const faults = stats.faults.length;
  return (
    <Tip label={t('players.cards.mvpWhy', { points, faults, balance: points - faults, time: clock(seconds) })} tap>
      <button
        type="button"
        data-mvp
        className={cn('shrink-0 rounded-full px-2 py-0.5 text-xs font-black tracking-wider text-[#3a2a00] shadow-sm outline-none focus-visible:ring-3 focus-visible:ring-current/50', className)}
        style={{ background: GOLD_CSS }}
      >
        {t('players.cards.mvp')}
      </button>
    </Tip>
  );
}
