import { useEffect, useState } from 'react';
import { TrendingUp } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import type { MatchList } from '@/components/Matches';
import { seasonTeams } from '@/components/Season/helpers/season';
import { listAddress, reviewPreview } from '@/lib/appServer';
import { rememberSeason, seasonKey } from '@/lib/mySeason';
import { hasVideoKey } from '@/lib/videoPassword';

/** Where the list of `team`'s season is from this match page: the app's (the review's preview), else, behind the videos'
 * password as the season, the hosted list's; null elsewhere and when the team has no season there. */
async function seasonOf(team: string): Promise<string | null> {
  if (reviewPreview()) {
    const listed = await fetch('/matches.json').then((r) => (r.ok ? (r.json() as Promise<MatchList['matches']>) : null));
    return listed && seasonTeams(listed).includes(team) ? '/matches/' : null;
  }
  const list = listAddress();
  if (!list || !hasVideoKey() || location.protocol === 'file:') {
    return null;
  }
  // The list's own script: `window.MATCHES = {...};` (matches.py).
  const text = await fetch(`${list}matches.js`, { cache: 'no-store' }).then((r) => (r.ok ? r.text() : null));
  const found = text && (JSON.parse(text.replace(/^window\.MATCHES = /, '').replace(/;\s*$/, '')) as MatchList);
  return found && seasonTeams(found.matches, found.club?.teams).includes(team) ? list : null;
}

/** A link to `player`'s season, on their `team`'s, when the list holds one for it: busy while that is checked. */
export function SeasonLink({ player, team }: { player: string; team: string | null | undefined }) {
  const { t } = useTranslation();
  const [list, setList] = useState<string | null | undefined>(() => (team && (reviewPreview() || hasVideoKey()) ? undefined : null));
  useEffect(() => {
    if (!team || list === null) {
      return;
    }
    let current = true;
    seasonOf(team)
      .catch(() => null)
      .then((found) => current && setList(found));
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- checked once per team
  }, [team]);
  if (list === null || !team) {
    return null;
  }
  const key = seasonKey(player);
  return list === undefined ? (
    <Button variant="outline" className="bg-card" busy disabled>
      <TrendingUp aria-hidden />
      {t('mySeason.title')}
    </Button>
  ) : (
    <Button variant="outline" className="bg-card" asChild>
      <a href={`${list}?team=${encodeURIComponent(team)}#saison`} onClick={() => key && rememberSeason(key)}>
        <TrendingUp aria-hidden />
        {t('mySeason.title')}
      </a>
    </Button>
  );
}
