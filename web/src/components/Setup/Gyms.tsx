import { useEffect, useState, type FormEvent } from 'react';
import { Check, ImageOff, Pencil, ScanSearch, Trash2, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ask } from '@/components/ask';
import { ErrorNote } from '@/components/ErrorNote';
import { Tip } from '@/components/Tip';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Spinner } from '@/components/ui/spinner';
import { Input } from '@/components/ui/input';
import { useRunning } from '@/hooks/useRunning';
import { call } from '@/lib/app';
import { cn } from '@/lib/utils';
import { explain, type Explained } from '@/lib/errors';

/** A gym's stored courts (court.library): its folder, its name as typed (null for one stored before), one view per place
 * the camera stood, `picture` when one has its lines drawn. */
export type Gym = { name: string; label?: string | null; views: number; picture: boolean };

/** A gym as shown: its name as typed, else its folder's ("gymnase_dorat") as words ("Gymnase Dorat", as court.shown). */
export const gymLabel = (gym: Gym) => gym.label ?? gym.name.replace(/_/g, ' ').replace(/(^| )(\S)/g, (_, space: string, first: string) => space + first.toUpperCase());

/** The gyms stored, null while they come. */
export function useGyms() {
  const [gyms, setGyms] = useState<Gym[] | null>(null);
  const [error, setError] = useState<Explained | null>(null);
  const { t } = useTranslation();
  useEffect(() => {
    void call<{ gyms?: Gym[] }>('courts').then((r) => {
      setGyms(r.gyms ?? []);
      setError(r.ok ? null : explain(t, r.error));
    });
  }, [t]);
  return [gyms, setGyms, error] as const;
}

/** The gyms, each with its picture, renamed or deleted here; `onSearch` (a match's court dialog) looks for the match's
 * court in the one picked. */
export function GymList({ gyms, onChange, onSearch }: { gyms: Gym[] | null; onChange: (gyms: Gym[]) => void; onSearch?: (gym: string) => Promise<Explained | null> }) {
  const { t } = useTranslation();
  const [doing, run] = useRunning();
  const [editing, setEditing] = useState<string | null>(null);
  const [failed, setFailed] = useState<{ gym: string; error: Explained } | null>(null);
  // Pictures change place with a rename: asked again after each change.
  const [version, setVersion] = useState(0);

  if (!gyms) {
    return (
      <p role="status" className="flex items-center gap-2 text-muted-foreground">
        <Spinner />
        {t('app.gyms.loading')}
      </p>
    );
  }
  const change = (gym: string, action: string, body: object) =>
    run(`${action}:${gym}`, async () => {
      setFailed(null);
      const r = await call<{ gyms?: Gym[] }>(action, { gym, ...body });
      if (!r.ok) {
        setFailed({ gym, error: explain(t, r.error) });
        return;
      }
      setEditing(null);
      setVersion((v) => v + 1);
      onChange(r.gyms ?? []);
    });
  const remove = async (gym: Gym) => {
    if (await ask({ title: t('app.gyms.deleteTitle', { gym: gymLabel(gym) }), text: t('app.gyms.deleteText'), confirm: t('app.gyms.delete'), danger: true })) {
      await change(gym.name, 'courts/delete', {});
    }
  };
  const search = (gym: string) =>
    run(`search:${gym}`, async () => {
      setFailed(null);
      const error = await onSearch?.(gym);
      if (error) {
        setFailed({ gym, error });
      }
    });

  return (
    <ul className="grid gap-2">
      {gyms.map((gym) => (
        <li key={gym.name} className="grid gap-2 rounded-md border p-2">
          <div className="flex flex-wrap items-center gap-3">
            <Picture gym={gym.name} version={version} />
            {editing === gym.name ? (
              <Rename gym={gymLabel(gym)} busy={doing === `courts/rename:${gym.name}`} onSave={(name) => void change(gym.name, 'courts/rename', { name })} onCancel={() => setEditing(null)} />
            ) : (
              <>
                <p className="min-w-0 flex-1 font-medium break-words">{gymLabel(gym)}</p>
                <div className="flex gap-1">
                  <Tip label={t('app.gyms.rename')}>
                    <Button variant="ghost" size="icon-sm" aria-label={t('app.gyms.rename')} disabled={!!doing} onClick={() => setEditing(gym.name)}>
                      <Pencil aria-hidden />
                    </Button>
                  </Tip>
                  <Tip label={t('app.gyms.delete')}>
                    <Button variant="ghost" size="icon-sm" aria-label={t('app.gyms.delete')} busy={doing === `courts/delete:${gym.name}`} disabled={!!doing} onClick={() => void remove(gym)}>
                      <Trash2 aria-hidden />
                    </Button>
                  </Tip>
                </div>
                {onSearch && (
                  <Button variant="outline" busy={doing === `search:${gym.name}`} disabled={!!doing} onClick={() => void search(gym.name)}>
                    <ScanSearch aria-hidden />
                    {t('app.gyms.search')}
                  </Button>
                )}
              </>
            )}
          </div>
          {failed?.gym === gym.name && <ErrorNote className="text-sm" {...failed.error} />}
        </li>
      ))}
    </ul>
  );
}

/** A view's picture, its lines drawn; a grey frame while it comes or when no match filmed there keeps one. */
function Picture({ gym, version }: { gym: string; version: number }) {
  const [state, setState] = useState<'loading' | 'shown' | 'none'>('loading');
  return (
    <div className="relative aspect-video w-32 shrink-0 overflow-hidden rounded-sm bg-muted">
      {state === 'none' ? (
        <ImageOff aria-hidden className="absolute inset-0 m-auto size-5 text-muted-foreground" />
      ) : (
        <img
          src={`/app/courts/picture?gym=${encodeURIComponent(gym)}&v=${version}`}
          alt=""
          draggable={false}
          onLoad={() => setState('shown')}
          onError={() => setState('none')}
          className={cn('size-full object-cover', state !== 'shown' && 'invisible')}
        />
      )}
    </div>
  );
}

function Rename({ gym, busy, onSave, onCancel }: { gym: string; busy: boolean; onSave: (name: string) => void; onCancel: () => void }) {
  const { t } = useTranslation();
  const [name, setName] = useState(gym);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSave(name.trim());
  };
  return (
    <form onSubmit={submit} className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
      <Input autoFocus required aria-label={t('app.gyms.newName')} value={name} onChange={(e) => setName(e.target.value)} className="flex-1" />
      <div className="flex gap-1">
        <Tip label={t('app.gyms.save')}>
          <Button type="submit" size="icon-sm" aria-label={t('app.gyms.save')} busy={busy} disabled={!/[a-z0-9]/i.test(name.normalize('NFKD'))}>
            <Check aria-hidden />
          </Button>
        </Tip>
        <Tip label={t('app.gyms.cancel')}>
          <Button type="button" variant="ghost" size="icon-sm" aria-label={t('app.gyms.cancel')} disabled={busy} onClick={onCancel}>
            <X aria-hidden />
          </Button>
        </Tip>
      </div>
    </form>
  );
}

/** The gyms stored, for renaming or deleting one outside a match. */
export function GymsDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const [gyms, setGyms, error] = useGyms();
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t('app.gyms.title')}</DialogTitle>
          <DialogDescription>{t('app.gyms.intro')}</DialogDescription>
        </DialogHeader>
        {gyms?.length === 0 && !error ? <p className="text-muted-foreground">{t('app.gyms.none')}</p> : <GymList gyms={gyms} onChange={setGyms} />}
        {error && <ErrorNote {...error} />}
      </DialogContent>
    </Dialog>
  );
}
