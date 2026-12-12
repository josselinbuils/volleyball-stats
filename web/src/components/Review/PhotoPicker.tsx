import { useState, type ReactNode } from 'react';
import { ImageIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';
import { Tip } from '@/components/Tip';
import { Spinner } from '@/components/ui/spinner';
import { match } from '@/lib/match';
import { post, review, type Named } from '@/lib/review';

/** The player's card picture as the match page shows it: a click on it lists the other moments to pick for it; a pick
 * swaps it in place (`onPicked`), its look following, else rebuilds the pages and the review reloads. While `stale` (an apply came
 * since), the picture shows as out of date, or a placeholder for none, and none can be picked. `info` and `actions` (buttons)
 * go beside the picture. */
export function PhotoPicker({
  player,
  stale,
  info,
  actions,
  onPicked,
  onError,
}: {
  player: Named;
  stale: boolean;
  info?: ReactNode;
  actions?: ReactNode;
  onPicked: () => void;
  onError: (thrown: unknown) => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const found = review?.photos?.[`${player.team}:${player.identity}`] ?? [];
  const person = Object.values(match.people).find((x) => x.team === player.team && x.number === player.identity);
  const current = person?.photo;
  const pick = async (frame: number, box: number[]) => {
    setSaving(true);
    try {
      const saved = await post('photo', { team: player.team, identity: player.identity, frame, box });
      if (!saved.person || !person || !review?.photos) {
        location.reload();
        return;
      }
      person.photo = saved.person.photo;
      if (saved.person.look) {
        person.look = saved.person.look;
      } else {
        delete person.look;
      }
      const key = `${player.team}:${player.identity}`;
      review.photos[key] = [found.find((m) => m.frame === frame && m.box.join() === box.join())!, ...found.filter((m) => m.frame !== frame || m.box.join() !== box.join())];
      setOpen(false);
      setSaving(false);
      onPicked();
    } catch (thrown) {
      setSaving(false);
      onError(thrown);
    }
  };

  return (
    <div className="grid gap-2">
      {/* The buttons beside the picture, under it on a phone: too narrow for them. */}
      <div className={cn('grid items-start gap-x-3 gap-y-2', stale || current || found.length > 0 ? 'grid-cols-[auto_minmax(0,1fr)] sm:grid-rows-[auto_1fr]' : 'grid-cols-[minmax(0,1fr)]')}>
        {stale ? (
          <Tip label={t('review.photoUpdating')}>
            <div className="relative grid h-32 w-24 place-items-center sm:row-span-2 overflow-hidden rounded-md bg-muted" role="img" aria-label={t('review.photoUpdating')}>
              {current && <img src={current} alt="" className="absolute inset-0 size-full object-cover object-top opacity-40" />}
              <Spinner className="relative size-5 text-foreground" />
            </div>
          </Tip>
        ) : found.length > 0 ? (
          <Tip label={t('review.changePhoto')}>
            <button
              type="button"
              aria-label={t('review.changePhoto')}
              aria-expanded={open}
              disabled={saving}
              onClick={() => setOpen((o) => !o)}
              className="relative grid h-32 w-24 place-items-center overflow-hidden rounded-md bg-muted outline-none hover:opacity-90 focus-visible:ring-3 focus-visible:ring-ring/50 sm:row-span-2"
            >
              {current && <img src={current} alt="" className={cn('absolute inset-0 size-full object-cover object-top', saving && 'opacity-40')} />}
              {saving ? (
                <Spinner className="relative size-5 text-foreground" />
              ) : current ? (
                // Seen without a hover: a touch screen has none.
                <span aria-hidden className="absolute right-1 bottom-1 grid size-6 place-items-center rounded-full bg-background/85 text-foreground">
                  <ImageIcon className="size-3.5" />
                </span>
              ) : (
                <ImageIcon aria-hidden className="size-6 text-muted-foreground" />
              )}
            </button>
          </Tip>
        ) : (
          current && <img src={current} alt={t('review.currentPhoto')} className="h-32 w-24 rounded-md bg-muted object-cover object-top sm:row-span-2" />
        )}
        {info}
        {actions && <div className="flex flex-wrap gap-2 max-sm:col-span-full">{actions}</div>}
      </div>
      {open && !stale && (
        <div className="grid grid-cols-4 gap-1.5">
          {found.map((m, k) => (
            <button
              key={`${m.frame}:${m.box.join(',')}`}
              type="button"
              disabled={saving}
              aria-pressed={k === 0}
              className={cn('overflow-hidden rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50', k === 0 ? 'ring-2 ring-primary' : 'opacity-90 hover:opacity-100')}
              onClick={() => (k === 0 ? setOpen(false) : void pick(m.frame, m.box))}
            >
              <img src={m.crop} alt={k === 0 ? t('review.currentPhoto') : t('review.photoN', { n: k + 1 })} loading="lazy" className="aspect-[3/4] w-full bg-muted object-cover object-top" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
