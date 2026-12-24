import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { Spinner } from '@/components/ui/spinner';

/** The review server's list while the app's script that shows it (app.js), then its matches (`AppList`) load, or with `onRetry` their failure. */
export function ListLoading({ onRetry }: { onRetry?: () => void }) {
  const { t } = useTranslation();
  return (
    <main className="mx-auto grid w-full max-w-6xl justify-items-center px-4 pt-16 pb-16">
      {onRetry ? (
        <ErrorNote
          text={t('error.loadFailed')}
          action={
            <Button size="sm" variant="outline" onClick={onRetry}>
              {t('error.retry')}
            </Button>
          }
        />
      ) : (
        <Spinner aria-label={t('matches.loading')} className="size-6 text-muted-foreground" />
      )}
    </main>
  );
}
