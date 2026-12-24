import { useEffect, useRef, useState } from 'react';
import { Play } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, focusSelf } from '@/components/ui/dialog';
import { ClipVideo } from '@/components/Review/ClipVideo';
import { frameTime } from '@/components/Review/helpers/scrub';
import { ErrorNote } from '@/components/ErrorNote';
import { PictureAction } from '@/components/Review/PictureBar';
import { Spinner } from '@/components/ui/spinner';
import { useFullscreenElement } from '@/hooks/useFullscreenElement';
import { refusal, type Explained } from '@/lib/errors';
import { match } from '@/lib/match';
import { pieceClip, review, type Clip, type Piece } from '@/lib/review';

/** An action of a picture's toolbar (`PictureBar`) opening the match's video paused on the frame the picture
 * comes from, the player outlined. None without the video. */
export function InVideo({ piece }: { piece: Piece }) {
  const { t } = useTranslation();
  const full = useFullscreenElement();
  if (!match.video || !review) {
    return null;
  }
  return (
    <Dialog>
      <DialogTrigger asChild>
        <PictureAction label={t('review.inVideo')}>
          <Play aria-hidden className="fill-current" />
        </PictureAction>
      </DialogTrigger>
      <DialogContent
        container={full}
        aria-describedby={undefined}
        // Space plays the video, not its close button.
        onOpenAutoFocus={focusSelf}
        className="max-h-[calc(100dvh-2rem)] w-[min(80rem,calc(100vw-2rem),max(20rem,calc((100dvh-12rem)*16/9)))] grid-cols-[minmax(0,1fr)] gap-3 overflow-y-auto p-3 sm:max-w-none"
      >
        <DialogHeader>
          <DialogTitle className="text-lg font-semibold">{t('review.inVideo')}</DialogTitle>
        </DialogHeader>
        <Player piece={piece} width={review.width} height={review.height} />
      </DialogContent>
    </Dialog>
  );
}

function Player({ piece, width, height }: { piece: Piece; width: number; height: number }) {
  const { t } = useTranslation();
  const [clip, setClip] = useState<Clip | null>(null);
  const [failed, setFailed] = useState<Explained | null>(null);
  const mounted = useRef(false);
  const load = async () => {
    setFailed(null);
    try {
      const found = await pieceClip(piece);
      if (mounted.current) {
        setClip({ ...found, at: frameTime(piece.frame, match.fps) });
      }
    } catch (error) {
      if (mounted.current) {
        setFailed(refusal(t, error));
      }
    }
  };
  useEffect(() => {
    mounted.current = true;
    void load();
    return () => {
      mounted.current = false;
    };
  }, []);

  if (clip) {
    return <ClipVideo clip={clip} width={width} height={height} free showTime autoPlay={false} marks={[clip.at ?? clip.start]} />;
  }
  if (failed) {
    return (
      <ErrorNote
        className="text-sm"
        {...failed}
        action={
          <Button variant="outline" size="sm" onClick={() => void load()}>
            {t('error.retry')}
          </Button>
        }
      />
    );
  }
  return (
    <div className="grid aspect-video place-items-center rounded-lg bg-black text-white">
      <Spinner className="size-6" />
    </div>
  );
}
