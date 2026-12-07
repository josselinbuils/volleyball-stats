import { useEffect, useState } from 'react';
import { Flag, FolderOpen, RefreshCw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { ErrorNote } from '@/components/ErrorNote';
import { explain, type Explained } from '@/lib/errors';
import { openMatch } from '@/lib/openMatch';
import { reportsTitle, useReports } from '@/lib/reports';

/** In a review, the viewers' reports left to handle (`useReports`): the other matches' to open, this one's come since the
 * page loaded (`shown`, the keys of those it shows) to show. `mayLeave` asks before the page goes. */
export function ReportsNotice({ shown, mayLeave = async () => true }: { shown: Set<string>; mayLeave?: () => Promise<boolean> }) {
  const { t } = useTranslation();
  const found = useReports();
  // The match open here, its new reports shown by a reload.
  const [current, setCurrent] = useState<string | null>(null);
  const [going, setGoing] = useState<string | null>(null);
  const [error, setError] = useState<Explained | null>(null);
  useEffect(() => {
    void fetch('/current')
      .then((r) => r.json() as Promise<{ name: string | null }>)
      .then((r) => setCurrent(r.name))
      .catch(() => undefined);
  }, []);
  const listed = (current === null ? [] : (found ?? [])).map((m) => (m.name === current ? { ...m, keys: m.keys.filter((k) => !shown.has(k)) } : m)).filter((m) => m.keys.length);
  const go = async (name: string) => {
    if (!(await mayLeave())) {
      return;
    }
    setGoing(name);
    setError(null);
    if (name === current) {
      location.reload();
      return;
    }
    try {
      await openMatch(name);
    } catch (e) {
      setError(explain(t, (e as Error).message, 'matches.openFailed'));
      setGoing(null);
    }
  };

  return (
    listed.length > 0 && (
      <Alert>
        <Flag aria-hidden className="text-primary" />
        <AlertDescription className="grid gap-2">
          {listed.map((m) => (
            <div key={m.name} className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className="min-w-0">
                {t(m.name === current ? 'reports.new' : 'reports.count', { count: m.keys.length })}
                {m.name !== current && <span className="text-muted-foreground">{` · ${reportsTitle(t, m)}`}</span>}
              </span>
              <Button size="sm" variant="outline" className="ml-auto" busy={going === m.name} disabled={going !== null} onClick={() => void go(m.name)}>
                {m.name === current ? <RefreshCw aria-hidden /> : <FolderOpen aria-hidden />}
                {t(m.name === current ? 'reports.show' : 'reports.open')}
              </Button>
            </div>
          ))}
          {error && <ErrorNote {...error} />}
        </AlertDescription>
      </Alert>
    )
  );
}
