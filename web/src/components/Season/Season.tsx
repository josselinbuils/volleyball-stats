import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Swatch } from '@/components/Swatch';
import type { ListedMatch } from '@/components/Matches';
import { MySeason } from '@/components/Season/MySeason';
import { loadMatch } from '@/components/Season/helpers/loadMatch';
import { buildSeason, matchesOf, seasonTeams, type SeasonData } from '@/components/Season/helpers/season';
import { Badge } from '@/components/ui/badge';
import { Spinner } from '@/components/ui/spinner';
import { useFormat } from '@/lib/format';
import { cn } from '@/lib/utils';

/** The team's results, oldest first. */
function Form({ season }: { season: SeasonData }) {
  const { t } = useTranslation();
  const f = useFormat();
  const wins = season.played.filter((p) => p.won > p.lost).length;
  const losses = season.played.filter((p) => p.won < p.lost).length;
  return (
    <Card className="gap-3 px-4 py-3.5">
      <h2 className="flex items-center gap-2 text-lg font-semibold">
        {season.colour && <Swatch color={season.colour} ring="var(--border)" />}
        <span className="min-w-0 truncate">{season.team}</span>
        <span className="ml-auto shrink-0 text-sm font-medium text-muted-foreground">
          {t('season.wins', { count: wins })} · {t('season.losses', { count: losses })}
        </span>
      </h2>
      <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {season.played.map((p) => {
          const result = p.won > p.lost ? 'win' : p.won < p.lost ? 'loss' : 'draw';
          const rows = [
            { name: season.team, colour: p.colours[0], sets: p.won, points: p.scores.map(([us]) => us), other: p.scores.map(([, them]) => them) },
            { name: p.opponent ?? p.path, colour: p.colours[1], sets: p.lost, points: p.scores.map(([, them]) => them), other: p.scores.map(([us]) => us) },
          ];
          return (
            <li key={p.path} className="rounded-lg border px-3 py-2.5">
              <table className="w-full tabular-nums">
                <caption className="pb-1.5">
                  <span className="flex items-center justify-between gap-2 text-sm">
                    <span className="text-muted-foreground">{p.date && f.date(p.date)}</span>
                    <Badge variant={result === 'win' ? 'default' : 'secondary'}>{t(`season.${result}`)}</Badge>
                  </span>
                </caption>
                <tbody>
                  {rows.map((row) => {
                    const won = row.sets > rows.find((r) => r !== row)!.sets;
                    return (
                      <tr key={row.name}>
                        <th scope="row" className={cn('w-full max-w-0 py-0.5 text-left', won ? 'font-semibold' : 'font-normal')}>
                          <span className="flex min-w-0 items-center gap-2">
                            {row.colour && <Swatch color={row.colour} ring="var(--border)" />}
                            <span className="truncate">{row.name}</span>
                          </span>
                        </th>
                        <td className={cn('w-8 px-1 text-center text-lg font-semibold', !won && 'text-muted-foreground')}>{row.sets}</td>
                        {row.points.map((n, k) => (
                          <td key={k} className={cn('w-9 px-1 text-center', n > row.other[k] ? 'font-semibold' : 'text-muted-foreground')}>
                            {n}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

/** A team over its matches: the viewer's own season, then its results. */
export function Season({ matches, club }: { matches: ListedMatch[]; club?: string[] | null }) {
  const { t } = useTranslation();
  const teams = useMemo(() => seasonTeams(matches, club), [matches, club]);
  // A player's link from their match page names their team.
  const [team, setTeam] = useState(() => teams.find((name) => name === new URLSearchParams(location.search).get('team')) ?? teams[0]);
  const [season, setSeason] = useState<SeasonData | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    const played = matchesOf(matches, team);
    setSeason(null);
    setFailed(false);
    Promise.all(played.map(loadMatch))
      .then((data) => {
        if (current) {
          setSeason(
            buildSeason(
              team,
              played.map((match, k) => ({ match, data: data[k] })),
            ),
          );
        }
      })
      .catch(() => {
        if (current) {
          setFailed(true);
        }
      });
    return () => {
      current = false;
    };
  }, [matches, team, attempt]);

  return (
    <div className="grid gap-3">
      {teams.length > 1 && (
        <Select value={team} onValueChange={setTeam}>
          <SelectTrigger aria-label={t('season.pickTeam')} className="w-full sm:w-64">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {teams.map((name) => (
              <SelectItem key={name} value={name}>
                {name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
      {failed ? (
        <ErrorNote
          text={t('error.loadFailed')}
          className="px-1"
          action={
            <Button variant="outline" size="sm" onClick={() => setAttempt((n) => n + 1)}>
              {t('error.retry')}
            </Button>
          }
        />
      ) : season ? (
        <>
          <MySeason season={season} />
          <Form season={season} />
        </>
      ) : (
        <p role="status" className="flex items-center gap-2 px-1 text-muted-foreground">
          <Spinner />
          {t('season.loading')}
        </p>
      )}
    </div>
  );
}
