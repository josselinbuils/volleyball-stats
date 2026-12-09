import { Fragment, useEffect } from 'react';
import { cn } from '@/lib/utils';
import { useTranslation } from 'react-i18next';
import { Card } from '@/components/ui/card';
import { CountButton } from '@/components/CountButton';
import { Settings } from '@/components/Settings';
import { clock, ofName, useFormat } from '@/lib/format';
import { GROUPS, groupName, hasTeams, match, rallies as allRallies, teamColor, teamRing, type Group } from '@/lib/match';
import { isTouch } from '@/helpers/contacts';
import { useSet } from '@/lib/sets';
import { matchTitle, tabTitle } from '@/components/Header/helpers/title';
import { pointSplit, setScores, setsWon } from '@/components/Header/helpers/score';
import { StickyBar } from '@/components/Header/StickyBar';
import { Swatch } from '@/components/Swatch';
import { TeamLegend } from '@/components/Header/TeamLegend';
import { Hint } from '@/components/Tip';
import { listAddress, reviewPreview, windowTitle } from '@/lib/appServer';
import { BackLink } from '@/components/BackLink';
import { lasted } from '@/helpers/lasted';

export function Header() {
  const { t } = useTranslation();
  const f = useFormat();
  const { set, rallies, contacts } = useSet();

  const tab = tabTitle(t, f);
  const list = listAddress();
  useEffect(() => {
    document.title = windowTitle(tab);
  }, [tab]);

  // A set lasts from its first serve to its last ball.
  const span = set === null ? match.length : rallies.length ? (rallies[rallies.length - 1].real?.[1] ?? rallies[rallies.length - 1].end) - (rallies[0].real?.[0] ?? rallies[0].start) : 0;
  const inPlay = rallies.reduce((sum, r) => sum + lasted(r), 0);
  const touches = contacts.filter(isTouch).length;
  const scores = setScores(allRallies, match.scores);
  const shown = set === null ? scores : scores.filter((s) => s.set === set);
  const score = set === null ? setsWon(scores) : shown[0]?.score;
  // The sets whose score is estimated, named unless all are.
  const guessed = shown.filter((s) => !s.final);
  const estimated = guessed.length ? t('scoreEstimated') + (guessed.length < shown.length ? ` (${guessed.map((s) => t('set', { n: s.set })).join(', ')})` : '') : undefined;
  const team = (g: Group) => (
    <span className="flex min-w-0 items-center gap-2 sm:max-w-56">
      <Swatch color={teamColor(g)} ring={teamRing(g)} />
      <span className="truncate">{groupName(t, g)}</span>
    </span>
  );
  const splits = GROUPS.map((g) => pointSplit(rallies, g));
  const split = (g: Group, how: 'direct' | 'faults') => (
    <CountButton
      title={(tr) => tr(how === 'direct' ? 'pointsDirectTitle' : 'pointsFaultsTitle', { team: groupName(tr, g), ofTeam: ofName(groupName(tr, g)) })}
      picked={splits[g - 1][how]}
      className="h-7 text-sm"
    />
  );
  const stats = [
    { label: t(set === null ? 'duration' : 'setDuration'), value: clock(span) },
    { label: t('ralliesStat'), value: f.num(rallies.length) },
    {
      label: t('inPlay'),
      value: clock(inPlay),
      more: span ? t(set === null ? 'ofVideo' : 'ofSet', { p: f.pct(inPlay / span) }) : undefined,
    },
    {
      label: t('contactsStat'),
      value: f.num(touches),
      more: rallies.length ? t('perRally', { n: f.dec(touches / rallies.length) }) : undefined,
    },
  ];

  return (
    <>
      <header className="grid gap-6 px-1">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            {/* In the app, the page is the review's preview; hosted, one of the list's. */}
            {reviewPreview() ? <BackLink href="/review" label={t('backToReview')} className="mb-3 flex w-fit" /> : list && <BackLink href={list} label={t('allMatches')} className="mb-3 flex w-fit" />}
            <p className="text-sm font-medium text-muted-foreground">
              {t('report')}
              {match.date && (
                <>
                  {' · '}
                  <time dateTime={match.date}>{f.date(match.date)}</time>
                </>
              )}
            </p>
            <h1 className="mt-0.5 text-2xl font-semibold tracking-tight [overflow-wrap:anywhere] sm:text-3xl">{matchTitle(t) ?? match.name}</h1>
          </div>
          {/* On the club's band when there is one. */}
          {!match.club && <Settings />}
        </div>
        <div className="-mt-3 grid gap-2.5">
          <p className="text-muted-foreground">{t(hasTeams ? 'intro' : 'introSides')}</p>
          {hasTeams && <TeamLegend />}
        </div>
      </header>
      <StickyBar />
      {/* A scoreboard, a row per team, as wide as it needs; the match's other figures take the rest beside it, or stand under it when narrower. */}
      <div className="px-1">
        <Card className="gap-3 px-4 py-3.5 shadow-xs lg:flex-row lg:items-center lg:gap-6">
          {hasTeams && score && (
            <div className="grid min-w-0 gap-3 lg:shrink-0">
              <table className="w-full tabular-nums lg:w-auto">
                <thead>
                  <tr className="text-xs text-muted-foreground *:px-1.5 *:pb-1 *:font-normal *:whitespace-nowrap">
                    <th scope="col" className="pr-6! pl-0! text-left text-sm">
                      {t(set === null ? 'matchScore' : 'setScore')}
                      {estimated && (
                        <>
                          {` · ${estimated}`}
                          <Hint label={t('scoreHint')} className="ml-1.5 align-[-2px]" />
                        </>
                      )}
                    </th>
                    <th scope="col">{set === null && t('setsHead')}</th>
                    {set === null &&
                      shown.map((s) => (
                        <th key={s.set} scope="col" aria-label={t('set', { n: s.set })}>
                          {s.set}
                        </th>
                      ))}
                    <th scope="col" className="pl-6 max-sm:hidden">
                      {t('pointsDirectHead')}
                    </th>
                    <th scope="col" className="max-sm:hidden">
                      {t('pointsFaultsHead')}
                      <Hint label={t('pointsSplitHint')} className="ml-1.5 align-[-2px]" />
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {GROUPS.map((g, k) => (
                    <tr key={g} className="*:px-1.5 *:py-0.5 *:text-center">
                      <th scope="row" className={cn('pr-6! pl-0! text-left! text-base max-sm:w-full max-sm:max-w-0', score[k] > score[1 - k] ? 'font-semibold' : 'font-normal')}>
                        {team(g)}
                      </th>
                      <td className={cn('text-2xl font-semibold sm:text-3xl', score[k] < score[1 - k] && 'text-muted-foreground')}>{f.num(score[k])}</td>
                      {set === null &&
                        shown.map((s) => (
                          <td key={s.set} className={cn('min-w-9 text-base', s.score[k] > s.score[1 - k] ? 'font-semibold' : 'text-muted-foreground')}>
                            {f.num(s.score[k])}
                          </td>
                        ))}
                      <td className="pl-6! max-sm:hidden">{split(g, 'direct')}</td>
                      <td className="max-sm:hidden">{split(g, 'faults')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {/* A phone has no room for them in the rows. */}
              <div className="grid grid-cols-[minmax(0,1fr)_auto_auto] items-center gap-x-3 gap-y-1 border-t pt-3 text-sm sm:hidden">
                <span className="self-end">
                  <Hint label={t('pointsSplitHint')} />
                </span>
                <span className="text-center text-xs text-muted-foreground">{t('pointsDirectHead')}</span>
                <span className="text-center text-xs text-muted-foreground">{t('pointsFaultsHead')}</span>
                {GROUPS.map((g) => (
                  <Fragment key={g}>
                    {team(g)}
                    <span className="justify-self-center">{split(g, 'direct')}</span>
                    <span className="justify-self-center">{split(g, 'faults')}</span>
                  </Fragment>
                ))}
              </div>
            </div>
          )}
          {/* In one row where they have the room. */}
          <div className={cn('@container min-w-0 lg:flex-1', hasTeams && score && 'border-t pt-3 lg:flex lg:items-center lg:self-stretch lg:border-t-0 lg:border-l lg:pt-0 lg:pl-6')}>
            <dl className="grid w-full grid-cols-2 gap-x-6 gap-y-2 @md:grid-cols-4">
              {stats.map(({ label, value, more }) => (
                <div key={label} className="min-w-0">
                  <dt className="text-xs text-muted-foreground">{label}</dt>
                  <dd className="text-lg font-semibold tabular-nums">{value}</dd>
                  {more && <dd className="text-xs text-muted-foreground">{more}</dd>}
                </div>
              ))}
            </dl>
          </div>
        </Card>
      </div>
    </>
  );
}
