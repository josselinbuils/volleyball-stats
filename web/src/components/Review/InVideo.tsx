import { useEffect, useRef, useState } from 'react';
import { LoaderCircle, Play, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { ClipVideo } from '@/components/Review/ClipVideo';
import { frameTime } from '@/components/Review/helpers/scrub';
import { ErrorNote } from '@/components/ErrorNote';
import { Tip } from '@/components/Tip';
import { refusal, type Explained } from '@/lib/errors';
import { match } from '@/lib/match';
import { pieceClip, review, type Clip, type Piece } from '@/lib/review';

/** A button in the corner of a picture (its parent, relative) opening the match's video paused on the frame the picture
 * comes from, the player outlined. None without the video. */
export function InVideo({ piece }: { piece: Piece }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  if (!match.video || !review) {
    return null;
  }
  return (
    <>
      <Tip label={t('review.inVideo')}>
        <button
          type="button"
          aria-label={t('review.inVideo')}
          onClick={() => setOpen(true)}
          className="absolute right-1.5 bottom-1.5 grid size-8 place-items-center rounded-md bg-black/60 text-white outline-none hover:bg-black/80 focus-visible:ring-3 focus-visible:ring-ring/50 pointer-coarse:size-10"
        >
          <Play aria-hidden className="size-4 fill-current" />
        </button>
      </Tip>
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
            <LoaderCircle aria-hidden className="size-6 animate-spin" />
          </div>
        )}
      </div>
    </dialog>
  );
}
