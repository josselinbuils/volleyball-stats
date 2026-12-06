import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { explain } from '@/lib/errors';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import type { Failure } from '@/lib/review';

export function RunFailure({ failure: { step, error }, onClose }: { failure: Failure; onClose: () => void }) {
  const { t } = useTranslation();

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent showCloseButton={false} container={document.fullscreenElement}>
        <DialogHeader>
          <DialogTitle>{t('review.failed', { step: t(`review.step.${step}`).replace(/( \(.*\))?…$/, '') })}</DialogTitle>
        </DialogHeader>
        <ErrorNote className="text-sm" {...explain(t, error)} />
        <Button onClick={onClose}>{t('review.failedClose')}</Button>
      </DialogContent>
    </Dialog>
  );
}
