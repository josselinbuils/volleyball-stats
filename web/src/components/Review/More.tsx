import { useRef, useState } from 'react';
import { Images, LoaderCircle, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { ErrorNote } from '@/components/ErrorNote';
import { useRunning } from '@/hooks/useRunning';
import { refusal, type Explained } from '@/lib/errors';
import { ofName } from '@/lib/format';
import { cn } from '@/lib/utils';
import { lookAlikes, pieceKey, post, type Found, type Named, type Saved } from '@/lib/review';
import { InVideo } from '@/components/Review/InVideo';
import { PictureBar } from '@/components/Review/PictureBar';
import { Tip } from '@/components/Tip';

/** A button opening the pieces that look most like `player` (`label` naming them), a batch at a
 * time: those left unmarked are confirmed as them, the marked ones as someone else, then the next
 * batch comes. `onSaved` gets what the server tells after saving. A failure is said in the dialog, a failed search with a retry. */
export function More({ player, label, onSaved }: { player: Named; label: string; onSaved: (saved: Saved) => void }) {
  const { t } = useTranslation();
  const dialog = useRef<HTMLDialogElement>(null);
  const [pieces, setPieces] = useState<Found[] | null>(null);
  const [odd, setOdd] = useState<Set<string>>(new Set());
  const [failed, setFailed] = useState<(Explained & { search: boolean }) | null>(null);

  const load = async () => {
    setPieces(null);
    setOdd(new Set());
    setFailed(null);
    try {
      setPieces(await lookAlikes(player.team, player.identity));
    } catch (error) {
      setFailed({ ...refusal(t, error), search: true });
    }
  };
  const [sending, run] = useRunning();
  const confirm = async () => {
    if (!pieces?.length) {
      return;
    }
    const ref = ({ track, frame }: Found) => ({ track, frame });
    setFailed(null);
    try {
      const saved = await post('more', {
        team: player.team,
        identity: player.identity,
        yes: pieces.filter((p) => !odd.has(pieceKey(p))).map(ref),
        no: pieces.filter((p) => odd.has(pieceKey(p))).map(ref),
      });
      if (saved.cancelled) {
        return;
      }
      onSaved(saved);
      void load();
    } catch (error) {
      setFailed({ ...refusal(t, error), search: false });
    }
  };
  const toggle = (p: Found) => {
    const next = new Set(odd);
    if (!next.delete(pieceKey(p))) {
      next.add(pieceKey(p));
    }
    setOdd(next);
  };

  return (
    <>
      <Button
        variant="outline"
        size="sm"
        className="justify-self-start bg-card"
        onClick={() => {
          dialog.current?.showModal();
          void load();
        }}
      >
        <Images aria-hidden />
        {t('review.lookAlikes', { name: label, ofName: ofName(label) })}
      </Button>
      <dialog
        ref={dialog}
        aria-label={t('review.lookAlikes', { name: label, ofName: ofName(label) })}
        className="m-auto max-h-[calc(100dvh-2rem)] w-[min(64rem,calc(100vw-2rem))] rounded-lg border bg-card p-0 text-card-foreground backdrop:bg-black/60"
      >
        <div className="grid gap-4 p-4">
          <h2 className="m-0 text-lg font-semibold">{t('review.lookAlikes', { name: label, ofName: ofName(label) })}</h2>
          <p className="m-0 text-sm text-muted-foreground">{t('review.moreHint', { name: label })}</p>
          {pieces === null ? (
            !failed && (
              <p className="m-0 flex items-center gap-2 text-sm">
                <LoaderCircle aria-hidden className="size-4 animate-spin" />
                {t('review.moreLoading')}
              </p>
            )
          ) : pieces.length === 0 ? (
            <p className="m-0 text-sm">{t('review.moreNone')}</p>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {pieces.map((p) => {
                const isOdd = odd.has(pieceKey(p));
                return (
                  <div
                    key={pieceKey(p)}
                    className={cn('relative rounded-md has-[[aria-pressed]:focus-visible]:ring-3 has-[[aria-pressed]:focus-visible]:ring-ring/50', isOdd && 'ring-2 ring-destructive')}
                  >
                    <Tip label={t('review.oddMark')}>
                      <button type="button" aria-pressed={isOdd} aria-label={t('review.oddMark')} onClick={() => toggle(p)} className="relative block outline-none">
                        <img src={p.crop} alt="" loading="lazy" className={cn('h-52 max-w-none min-w-20 rounded-md bg-muted object-contain sm:h-64', isOdd && 'opacity-40')} />
                        {isOdd && <X aria-hidden className="absolute inset-0 m-auto size-10 text-destructive" />}
                      </button>
                    </Tip>
                    <PictureBar>
                      <InVideo piece={p} />
                    </PictureBar>
                  </div>
                );
              })}
            </div>
          )}
          {failed && (
            <ErrorNote
              className="text-sm"
              {...failed}
              action={
                failed.search && (
                  <Button variant="outline" size="sm" onClick={() => void load()}>
                    {t('error.retry')}
                  </Button>
                )
              }
            />
          )}
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="outline" onClick={() => dialog.current?.close()}>
              {t('review.moreClose')}
            </Button>
            <Button busy={!!sending} disabled={!pieces?.length} onClick={() => void run('more', confirm)}>
              {t('review.moreConfirm')}
            </Button>
          </div>
        </div>
      </dialog>
    </>
  );
}
