import { useEffect, useRef, useState } from 'react';
import { RefreshCw, TriangleAlert } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/spinner';
import { call } from '@/lib/app';
import { explain, type Explained } from '@/lib/errors';
import { restarted } from '@/lib/openMatch';
import { reloadWhenFree } from '@/lib/reload';
import { readBehind, type Late } from '@/lib/review';
import { useShownHere, useTasks } from '@/lib/tasks';

const EVERY_MS = 10 * 60_000;
// The changes the notice names, at most: then how many more.
const CHANGES = 5;

/** In the review: a notice while the code lacks commits of its remote, asked again now and then for the other machine's
 * pushes, with what they change and the update: the code and its dependencies brought up to date, then the server restarted on them. The
 * automatic update (app.auto_update) shows instead while it runs, the page reloaded once it ended. */
export function Behind() {
  const { t } = useTranslation();
  const [{ behind, changes }, setLate] = useState<Late>({ behind: 0, changes: [] });
  const [updating, setUpdating] = useState(false);
  const [error, setError] = useState<Explained | null>(null);
  const auto = useTasks().some((task) => task.kind === 'code' && task.running);
  useShownHere(auto ? 'code' : null);
  const wasAuto = useRef(false);
  useEffect(() => {
    if (wasAuto.current && !auto) {
      reloadWhenFree();
    }
    wasAuto.current = auto;
  }, [auto]);
  useEffect(() => {
    const read = () => void readBehind().then(setLate);
    read();
    const timer = setInterval(read, EVERY_MS);
    return () => clearInterval(timer);
  }, []);
  const update = async () => {
    setUpdating(true);
    setError(null);
    const r = await call('update', {});
    if (!r.ok) {
      setError(explain(t, r.error, 'review.updateFailed'));
      setUpdating(false);
      return;
    }
    try {
      await restarted();
    } catch {
      // Not back after minutes.
      setError(explain(t, null, 'review.updateFailed'));
      setUpdating(false);
    }
  };

  if (auto) {
    return (
      <Alert>
        <Spinner />
        <AlertDescription>{t('review.autoUpdating')}</AlertDescription>
      </Alert>
    );
  }
  return (
    behind > 0 && (
      <Alert variant="warning">
        <TriangleAlert aria-hidden />
        <AlertDescription className="grid gap-2">
          <span>{t('review.behind', { count: behind })}</span>
          {changes.length > 0 && (
            <ul className="grid list-disc gap-0.5 pl-4">
              {changes.slice(0, CHANGES).map((change) => (
                <li key={change} className="first-letter:uppercase">
                  {change}
                </li>
              ))}
              {behind > CHANGES && <li className="list-none">+{behind - CHANGES}</li>}
            </ul>
          )}
          <Button size="sm" variant="outline" className="w-fit bg-card" busy={updating} onClick={() => void update()}>
            <RefreshCw aria-hidden />
            {updating ? t('review.updating') : t('review.update')}
          </Button>
          {error && <ErrorNote {...error} />}
        </AlertDescription>
      </Alert>
    )
  );
}
