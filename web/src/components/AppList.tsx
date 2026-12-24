import { useCallback, useEffect, useRef, useState } from 'react';
import { AppMatches } from '@/components/AppMatches';
import { ListLoading } from '@/components/ListLoading';
import type { MatchList } from '@/components/Matches';
import { someEnded, useTasks } from '@/lib/tasks';

type Listed = Pick<MatchList, 'matches' | 'first'>;

/** The review server's list once its matches are read (`listed.json`: their videos too the first time, minutes), a loader
 * meanwhile; read again as the page is come back to and as a task ends (a match put online, an answer applied), the list
 * shown staying until then. Part of app.js, never online. */
export function AppList(list: MatchList) {
  const [listed, setListed] = useState<Listed | 'failed' | null>(null);
  // The last answer shown: the same one again changes nothing on screen.
  const shown = useRef<string | null>(null);
  // One read at a time, one more after it when asked meanwhile.
  const reading = useRef(false);
  const again = useRef(false);
  const read = useCallback(async () => {
    again.current = true;
    if (reading.current) {
      return;
    }
    reading.current = true;
    while (again.current) {
      again.current = false;
      const text = await fetch('listed.json')
        .then((r) => (r.ok ? r.text() : null))
        .catch(() => null);
      if (text === null) {
        // The list shown stays: the next read tries again.
        setListed((was) => was ?? 'failed');
      } else if (text !== shown.current) {
        shown.current = text;
        setListed(JSON.parse(text) as Listed);
      }
    }
    reading.current = false;
  }, []);
  useEffect(() => {
    void read();
    const back = () => {
      if (document.visibilityState === 'visible') {
        void read();
      }
    };
    // Another tab or window left, or back from the browser's page cache.
    const returned = (event: PageTransitionEvent) => event.persisted && back();
    document.addEventListener('visibilitychange', back);
    window.addEventListener('focus', back);
    window.addEventListener('pageshow', returned);
    return () => {
      document.removeEventListener('visibilitychange', back);
      window.removeEventListener('focus', back);
      window.removeEventListener('pageshow', returned);
    };
  }, [read]);
  const tasks = useTasks();
  const before = useRef(tasks);
  useEffect(() => {
    if (someEnded(before.current, tasks)) {
      void read();
    }
    before.current = tasks;
  }, [tasks, read]);
  if (listed === 'failed') {
    return (
      <ListLoading
        onRetry={() => {
          setListed(null);
          void read();
        }}
      />
    );
  }
  return listed ? <AppMatches {...list} {...listed} /> : <ListLoading />;
}
