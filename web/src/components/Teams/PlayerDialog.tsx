import { useState, type FormEvent } from 'react';
import { ImagePlus, Trash2, UserX } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ask } from '@/components/ask';
import { ErrorNote } from '@/components/ErrorNote';
import { Face } from '@/components/Teams/Face';
import { type Edited, type SquadPicture, type SquadPlayer } from '@/components/Teams/helpers/squads';
import { shrink } from '@/components/helpers/club';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useRunning } from '@/hooks/useRunning';
import { INPUT, call } from '@/lib/app';
import { explain, type Explained } from '@/lib/errors';
import { cn } from '@/lib/utils';

// As the matches' pictures.
const PICTURE_PX = 480;

/** A player of `team`, null for one to add: their picture, name, jersey number and the `others` of the club's teams they
 * also play in. A name or picture changes in all of them, and the name in every match. */
export function PlayerDialog({ team, others, player, onClose, onEdited }: { team: string; others: string[]; player: SquadPlayer | null; onClose: () => void; onEdited: (edited: Edited) => void }) {
  const { t } = useTranslation();
  const [name, setName] = useState(player?.name ?? '');
  const [jersey, setJersey] = useState(player?.jersey == null ? '' : String(player.jersey));
  const [also, setAlso] = useState(player?.also ?? []);
  // Undefined unchanged, null the last match's.
  const [picture, setPicture] = useState<SquadPicture | string | null | undefined>(undefined);
  const same = [...(player?.also ?? []), ...(player?.namesakes ?? [])];
  const [apart, setApart] = useState(!!player && !player.also.length && player.namesakes.length > 0);
  const [running, run] = useRunning<'save' | 'remove'>();
  const [error, setError] = useState<Explained | null>(null);
  const shown = picture === undefined ? (player?.picture ?? null) : (picture ?? player?.choices[0] ?? null);
  const chosen = picture === undefined ? !!player?.chosen : picture !== null;
  const isShown = (choice: SquadPicture) => typeof shown === 'object' && shown?.file === choice.file && shown.match === choice.match;

  const send = async (merge: boolean): Promise<void> => {
    const r = await call<Edited & { name?: string }>('teams/player', {
      team,
      name: player?.name ?? null,
      to: { name: name.trim(), jersey: jersey === '' ? null : Number(jersey), teams: apart ? [team] : [team, ...also], apart, ...(picture !== undefined && { picture }) },
      merge,
    });
    if (r.ok) {
      onEdited(r);
      onClose();
    } else if (r.error === 'exists') {
      if (await ask({ title: t('squads.mergeTitle', { name: name.trim() }), text: t('squads.mergeText'), confirm: t('squads.merge') })) {
        await send(true);
      }
    } else {
      setError(explain(t, r.error));
    }
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    void run('save', () => send(false));
  };
  const remove = async () => {
    if (!player || !(await ask({ title: t('squads.removeTitle', { name: player.name, team }), text: t('squads.removeText'), confirm: t('squads.remove'), danger: true }))) {
      return;
    }
    await run('remove', async () => {
      const r = await call<Edited>('teams/player/remove', { team, name: player.name });
      if (r.ok) {
        onEdited(r);
        onClose();
      } else {
        setError(explain(t, r.error));
      }
    });
  };

  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        aria-describedby={undefined}
        className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-md"
        // A click beside it keeps what was typed: it closes by its cross or Escape.
        onInteractOutside={(event) => event.preventDefault()}
        // A player opened is first looked at: no keyboard over them on a phone.
        onOpenAutoFocus={(event) => {
          if (player) {
            event.preventDefault();
            (event.currentTarget as HTMLElement).focus();
          }
        }}
      >
        <DialogHeader>
          <DialogTitle>{player ? `${player.name} · ${team}` : t('squads.addTo', { team })}</DialogTitle>
        </DialogHeader>
        <form onSubmit={submit} className="grid grid-cols-1 gap-4">
          <div className="flex gap-4">
            <div className="w-28 shrink-0 self-start overflow-hidden rounded-lg">
              <Face picture={shown} />
            </div>
            <div className="grid min-w-0 flex-1 content-start gap-3">
              <label className="grid gap-1 font-medium">
                {t('squads.name')}
                <input required autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} className={cn(INPUT, 'w-full min-w-0')} />
              </label>
              <label className="grid w-20 gap-1 font-medium">
                {t('squads.jersey')}
                <input
                  inputMode="numeric"
                  maxLength={2}
                  autoComplete="off"
                  value={jersey}
                  onChange={(e) => setJersey(e.target.value.replace(/\D/g, ''))}
                  className={cn(INPUT, 'w-full min-w-0 tabular-nums')}
                />
              </label>
            </div>
          </div>
          <div className="grid gap-2">
            {player && player.choices.length > 1 && (
              <div className="grid grid-cols-5 gap-1.5">
                {player.choices.map((c, k) => (
                  <button
                    key={`${c.match}/${c.file}`}
                    type="button"
                    aria-pressed={isShown(c)}
                    onClick={() => setPicture(c)}
                    className={cn('overflow-hidden rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50', isShown(c) ? 'ring-2 ring-primary' : 'opacity-90 hover:opacity-100')}
                  >
                    <Face picture={c} alt={t('review.photoN', { n: k + 1 })} />
                  </button>
                ))}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2">
              <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-background px-2.5 font-medium focus-within:ring-3 focus-within:ring-ring/50 hover:bg-muted">
                <ImagePlus aria-hidden className="size-4" />
                {t('squads.picture')}
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="sr-only"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = '';
                    if (file) {
                      setError(null);
                      shrink(file, PICTURE_PX).then(setPicture, () => setError({ text: t('app.club.unreadable'), detail: null, log: false }));
                    }
                  }}
                />
              </label>
              {chosen && (
                <Button type="button" variant="ghost" size="sm" onClick={() => setPicture(null)}>
                  <Trash2 aria-hidden />
                  {t('squads.removePicture')}
                </Button>
              )}
            </div>
          </div>
          {others.length > 0 && !apart && (
            <fieldset className="grid gap-1.5">
              <legend className="mb-1.5 font-medium">{t('squads.alsoIn')}</legend>
              {others.map((o) => (
                <label key={o} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={also.includes(o)}
                    onChange={(e) => setAlso((teams) => (e.target.checked ? [...teams, o] : teams.filter((x) => x !== o)))}
                    className="size-4 shrink-0 accent-(--primary)"
                  />
                  {o}
                </label>
              ))}
            </fieldset>
          )}
          {same.length > 0 && (
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={apart} onChange={(e) => setApart(e.target.checked)} className="size-4 shrink-0 accent-(--primary)" />
              {t('squads.apart', { teams: same.join(', ') })}
            </label>
          )}
          {error && <ErrorNote {...error} />}
          <div className="flex flex-wrap justify-between gap-2">
            {player && (
              <Button type="button" variant="ghost" className="text-destructive" busy={running === 'remove'} disabled={running !== null} onClick={() => void remove()}>
                <UserX aria-hidden />
                {t('squads.removePlayer')}
              </Button>
            )}
            <Button type="submit" className="ml-auto" busy={running === 'save'} disabled={running !== null || !name.trim()}>
              {t(player ? 'squads.save' : 'squads.add')}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
