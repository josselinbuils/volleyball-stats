import { useEffect, useState } from 'react';
import { AppMatches } from '@/components/AppMatches';
import { ListLoading } from '@/components/ListLoading';
import type { MatchList } from '@/components/Matches';

/** The review server's list once its matches are read (`listed.json`: their videos too the first time, minutes), a loader
 * meanwhile. Part of app.js, never online. */
export function AppList(list: MatchList) {
  const [listed, setListed] = useState<Pick<MatchList, 'matches' | 'first'> | 'failed' | null>(null);
  useEffect(() => {
    fetch('listed.json')
      .then(async (r) => setListed(r.ok ? ((await r.json()) as Pick<MatchList, 'matches' | 'first'>) : 'failed'))
      .catch(() => setListed('failed'));
  }, []);
  return listed && listed !== 'failed' ? <AppMatches {...list} {...listed} /> : <ListLoading failed={listed === 'failed'} />;
}
