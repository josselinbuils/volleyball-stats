import { useTranslation } from 'react-i18next';
import { useDuration } from '@/components/JobProgress';
import { useFolderLabel } from '@/components/Progress/hooks/useFolderLabel';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import type { ReviewTime } from '@/lib/review';
import { cn } from '@/lib/utils';

// The review's tabs worked in, with their names' keys.
const TABS = [
  ['names', 'review.tabNames'],
  ['questions', 'review.tabQuestions'],
  ['match', 'review.tabMatch'],
] as const;

/** The time each match's review took, a row each: in each tab, then in all, on a phone under the match; `known`: the teams
 * as the list writes them. */
export function ReviewTimes({ rows, known }: { rows: ReviewTime[]; known?: string[] }) {
  const { t } = useTranslation();
  const duration = useDuration();
  const label = useFolderLabel(known);
  // Short in a column: "< 1 min".
  const said = (seconds: number) => (seconds >= 60 ? duration(seconds) : seconds ? `< ${t('review.minutes', { count: 1 })}` : '–');
  const row = 'hover:bg-transparent max-sm:grid max-sm:grid-cols-4';
  const cell = 'text-right max-sm:px-1';
  return (
    <Table className="tabular-nums">
      <TableHeader>
        <TableRow className={row}>
          <TableHead className="pl-0 max-sm:hidden">
            <span className="sr-only">{t('matches.title')}</span>
          </TableHead>
          {TABS.map(([tab, name]) => (
            <TableHead key={tab} className={cn(cell, 'font-normal text-muted-foreground max-sm:content-center')}>
              {t(name)}
            </TableHead>
          ))}
          <TableHead className={cn(cell, 'pr-0 max-sm:content-center max-sm:pr-0')}>{t('progress.total')}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((match) => (
          <TableRow key={match.match} className={row}>
            <TableCell className="min-w-28 pl-0 whitespace-normal max-sm:col-span-4 max-sm:pb-0">{label(match.match)}</TableCell>
            {TABS.map(([tab]) => (
              <TableCell key={tab} className={cn(cell, 'text-muted-foreground')}>
                {said(match.by[tab])}
              </TableCell>
            ))}
            <TableCell className={cn(cell, 'pr-0 font-semibold max-sm:pr-0')}>{said(TABS.reduce((sum, [tab]) => sum + match.by[tab], 0))}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
