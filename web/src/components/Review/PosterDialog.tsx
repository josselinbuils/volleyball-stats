import { useState } from 'react';
import { Download } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Skeleton } from '@/components/ui/skeleton';
import { match } from '@/lib/match';
import { cn } from '@/lib/utils';

/** The match's picture for the social networks (poster.py, drawn from its page as it stands), and its download. */
export function PosterDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  // Drawn again at each opening: an apply changes it.
  const [src] = useState(() => `social.jpg?v=${Date.now()}`);
  const [state, setState] = useState<'loading' | 'shown' | 'failed'>('loading');
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t('review.poster')}</DialogTitle>
        </DialogHeader>
        <div className="relative aspect-[4/5] w-full">
          {state === 'loading' && <Skeleton className="absolute inset-0" />}
          {state === 'failed' ? (
            <ErrorNote text={t('error.loadFailed')} />
          ) : (
            <img src={src} alt="" onLoad={() => setState('shown')} onError={() => setState('failed')} className={cn('size-full rounded-md', state !== 'shown' && 'invisible')} />
          )}
        </div>
        <Button asChild={state === 'shown'} disabled={state !== 'shown'} className="justify-self-start">
          {state === 'shown' ? (
            <a href={src} download={`${match.name}.jpg`}>
              <Download aria-hidden />
              {t('review.posterDownload')}
            </a>
          ) : (
            <>
              <Download aria-hidden />
              {t('review.posterDownload')}
            </>
          )}
        </Button>
      </DialogContent>
    </Dialog>
  );
}
