import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/spinner';
import { explain } from '@/lib/errors';

/** Over a 3D view not there yet (`useScene`): it loads, or why it failed, with another try. */
export function SceneStatus({ error, retry }: { error: string | null; retry: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="absolute inset-0 grid place-items-center p-4 text-sm text-muted-foreground">
      {error === null ? (
        <p role="status" className="m-0 flex items-center gap-2">
          <Spinner />
          {t('scene3d.loading')}
        </p>
      ) : (
        // Its own clicks: not the view's, which play or pause.
        <div onClick={(e) => e.stopPropagation()} onPointerDown={(e) => e.stopPropagation()}>
          <ErrorNote
            {...explain(t, error, 'scene3d.failed')}
            action={
              <Button size="sm" variant="outline" onClick={retry}>
                {t('error.retry')}
              </Button>
            }
          />
        </div>
      )}
    </div>
  );
}
