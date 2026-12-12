import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { folderTeams } from '@/components/helpers/listed';
import { useFormat } from '@/lib/format';
import type { Training } from '@/lib/review';
import { cn } from '@/lib/utils';

/** The learned models, as their trainings run. */
export const MODELS = ['order', 'play', 'gesture'] as const;
// The weights a training tells apart, the oldest first.
const WEIGHTS = ['none', 'previous', 'current', 'new'] as const;
const TONES = { kept: 'text-emerald-700 dark:text-emerald-400', restored: 'text-destructive', refused: 'text-muted-foreground' };

/** Trainings' verdicts, a row each: the model, the match no weights had seen and what became of the training, then the
 * share of that match's answers right with each weights; `known`: the teams as the list writes them. */
export function Trainings({ rows, known }: { rows: Training[]; known?: string[] }) {
  const { t, i18n } = useTranslation();
  const f = useFormat();
  // A decimal: two weights are often less than a point apart.
  const share = useMemo(() => new Intl.NumberFormat(i18n.language, { style: 'percent', minimumFractionDigits: 1, maximumFractionDigits: 1 }), [i18n.language]);
  return (
    <ul className="m-0 grid list-none gap-3 p-0">
      {rows.map((row, k) => {
        const [one, two] = folderTeams(row.held, known);
        const day = row.held.match(/^\d{4}-\d{2}-\d{2}/)?.[0];
        const outcome = row.kept ? 'kept' : row.restored ? 'restored' : 'refused';
        return (
          <li key={k} className="grid gap-2 border-t pt-3 first:border-t-0 first:pt-0">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span className="font-medium">{t(`progress.model.${row.model}`)}</span>
              <span className="text-sm text-muted-foreground">{[two ? t('matchTitle', { one, two }) : one, day && f.day(day)].filter(Boolean).join(' · ')}</span>
              <span className={cn('ml-auto text-sm font-medium', TONES[outcome])}>{t(`progress.outcome.${outcome}`)}</span>
            </div>
            <div className="flex flex-wrap gap-x-6 gap-y-2">
              {WEIGHTS.map((name) => {
                const right = row[name];
                return (
                  right != null && (
                    <div key={name} className="flex items-baseline gap-2">
                      <span className="text-xl font-semibold tabular-nums">{share.format(right / row.of)}</span>
                      <span className="text-sm text-muted-foreground">{t(`progress.weights.${name}`)}</span>
                    </div>
                  )
                );
              })}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
