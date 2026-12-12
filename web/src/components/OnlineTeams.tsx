import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Chips } from '@/components/Chips';
import { ErrorNote } from '@/components/ErrorNote';
import { SQUAD_CARD, SQUAD_GRID, SquadCard } from '@/components/SquadCard';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';

/** The site's folder of the club's teams (matches.write_teams), which the videos' password guards. */
const FOLDER = 'teams/video/';

/** A team of its teams.json: its players, each picture a file of the folder. */
type OnlineTeam = { name: string; players: { name: string; jersey: number | null; also: string[]; picture: string | null }[] };

/** On the online list, for a viewer holding the videos' password: the club's teams and their players as the app's
 * "Équipes" has them, changed there only. `onRefused`: the server turned the key down. */
export function OnlineTeams({ onRefused }: { onRefused: () => void }) {
  const { t } = useTranslation();
  // Null while they load, 'failed' unread.
  const [teams, setTeams] = useState<OnlineTeam[] | 'failed' | null>(null);
  const [picked, setPicked] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let current = true;
    setTeams(null);
    fetch(`${FOLDER}teams.json`, { cache: 'no-cache' })
      .then(async (found) => {
        // Without the right key the server sends back to the page asking it.
        if (found.redirected && found.url.includes('video=denied')) {
          onRefused();
        } else if (current) {
          setTeams(found.ok ? ((await found.json()) as { teams: OnlineTeam[] }).teams : 'failed');
        }
      })
      .catch(() => current && setTeams('failed'));
    return () => {
      current = false;
    };
  }, [attempt]);

  if (teams === null) {
    return (
      <div role="status" aria-label={t('squads.loading')} className={SQUAD_GRID}>
        {Array.from({ length: 6 }, (_, k) => (
          <Skeleton key={k} className="aspect-[3/5] rounded-lg" />
        ))}
      </div>
    );
  }
  if (teams === 'failed') {
    return (
      <ErrorNote
        text={t('error.loadFailed')}
        className="px-1"
        action={
          <Button variant="outline" size="sm" onClick={() => setAttempt((n) => n + 1)}>
            {t('error.retry')}
          </Button>
        }
      />
    );
  }
  const team = teams.find((x) => x.name === picked) ?? teams[0];
  return (
    <div className="grid gap-4">
      {teams.length > 1 && <Chips label={t('squads.pick')} value={team.name} onChange={setPicked} options={teams.map((x) => ({ value: x.name, label: x.name }))} />}
      <ul className={SQUAD_GRID}>
        {team?.players.map((p) => (
          <li key={p.name} className={SQUAD_CARD}>
            <SquadCard src={p.picture && FOLDER + p.picture} name={p.name} jersey={p.jersey} also={p.also} />
          </li>
        ))}
      </ul>
    </div>
  );
}
