import { useEffect, useRef, useState } from 'react';
import { Play, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { ClipVideo } from '@/components/Review/ClipVideo';
import { frameTime } from '@/components/Review/helpers/scrub';
import { ErrorNote } from '@/components/ErrorNote';
import { PictureAction } from '@/components/Review/PictureBar';
import { Spinner } from '@/components/ui/spinner';
import { refusal, type Explained } from '@/lib/errors';
import { match } from '@/lib/match';
import { pieceClip, review, type Clip, type Piece } from '@/lib/review';

/** An action of a picture's toolbar (`PictureBar`) opening the match's video paused on the frame the picture
 * comes from, the player outlined. None without the video. */
export function InVideo({ piece }: { piece: Piece }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  if (!match.video || !review) {
    return null;
  }
  return (
    <>
      <PictureAction label={t('review.inVideo')} onClick={() => setOpen(true)}>
        <Play aria-hidden className="fill-current" />
      </PictureAction>
      {open && <Player piece={piece} width={review.width} height={review.height} onClose={() => setOpen(false)} />}
    </>
  );
}

// The browser's own dialog, as the look-alikes' one it may open over: the last opened is on top.
function Player({ piece, width, height, onClose }: { piece: Piece; width: number; height: number; onClose: () => void }) {
  const { t } = useTranslation();
  const dialog = useRef<HTMLDialogElement>(null);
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
    dialog.current?.showModal();
    void load();
    return () => {
      mounted.current = false;
    };
  }, []);

  return (
    <dialog
      ref={dialog}
      aria-label={t('review.inVideo')}
      onClose={onClose}
      // The dialog itself clicked, not what it holds: the dark around it.
      onClick={(event) => event.target === event.currentTarget && dialog.current?.close()}
      className="m-auto max-h-[calc(100dvh-2rem)] w-[min(80rem,calc(100vw-2rem),max(20rem,calc((100dvh-12rem)*16/9)))] rounded-lg border bg-card p-0 text-card-foreground backdrop:bg-black/60"
    >
      <div className="grid grid-cols-[minmax(0,1fr)] gap-3 p-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="m-0 text-lg font-semibold">{t('review.inVideo')}</h2>
          <Button variant="ghost" size="icon-sm" aria-label={t('review.moreClose')} onClick={() => dialog.current?.close()}>
            <X aria-hidden />
          </Button>
        </div>
        {clip ? (
          <ClipVideo clip={clip} width={width} height={height} free showTime autoPlay={false} marks={[clip.at ?? clip.start]} />
        ) : failed ? (
          <ErrorNote
            className="text-sm"
            {...failed}
            action={
              <Button variant="outline" size="sm" onClick={() => void load()}>
                {t('error.retry')}
              </Button>
            }
          />
        ) : (
          <div className="grid aspect-video place-items-center rounded-lg bg-black text-white">
            <Spinner className="size-6" />
          </div>
        )}
      </div>
    </dialog>
  );
}
