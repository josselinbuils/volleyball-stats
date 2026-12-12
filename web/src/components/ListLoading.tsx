import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Spinner } from '@/components/ui/spinner';

/** The review server's list while the app's script that shows it (app.js), then its matches (`AppList`) load, or their failure. */
export function ListLoading({ failed = false }: { failed?: boolean }) {
  const { t } = useTranslation();
  return (
    <main className="mx-auto grid w-full max-w-6xl justify-items-center px-4 pt-16 pb-16">
      {failed ? <ErrorNote text={t('error.loadFailed')} /> : <Spinner aria-label={t('matches.loading')} className="size-6 text-muted-foreground" />}
    </main>
  );
}
