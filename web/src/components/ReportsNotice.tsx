import { useState } from 'react';
import { Flag, RefreshCw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';

/** In a review, the viewers' reports come on its match since the page loaded (`count`): a reload shows them. `mayLeave`
 * asks before the page goes. */
export function ReportsNotice({ count, mayLeave = async () => true }: { count: number; mayLeave?: () => Promise<boolean> }) {
  const { t } = useTranslation();
  const [going, setGoing] = useState(false);
  const show = async () => {
    if (await mayLeave()) {
      setGoing(true);
      location.reload();
    }
  };

  return (
    count > 0 && (
      <Alert>
        <Flag aria-hidden className="text-primary" />
        <AlertDescription className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="min-w-0">{t('reports.new', { count })}</span>
          <Button size="sm" variant="outline" className="ml-auto" busy={going} disabled={going} onClick={() => void show()}>
            <RefreshCw aria-hidden />
            {t('reports.show')}
          </Button>
        </AlertDescription>
      </Alert>
    )
  );
}
