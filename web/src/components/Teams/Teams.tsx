import { useEffect, useState, type FormEvent } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ask } from '@/components/ask';
import { Chips } from '@/components/Chips';
import { ErrorNote } from '@/components/ErrorNote';
import { Face } from '@/components/Teams/Face';
import { PlayerDialog } from '@/components/Teams/PlayerDialog';
import { otherTeams, withTeam, type Edited, type Squad, type SquadPlayer } from '@/components/Teams/helpers/squads';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Skeleton } from '@/components/ui/skeleton';
import { Input } from '@/components/ui/input';
import { useRunning } from '@/hooks/useRunning';
import { call } from '@/lib/app';
import { explain, type Explained } from '@/lib/errors';

const GRID = 'grid grid-cols-[repeat(auto-fill,minmax(8rem,1fr))] gap-3';

/** The teams and their players (picture, name, jersey number), one team at a time, the club's first: a team added or
 * removed, a player added, changed or removed. `first` opens on that team; `onEdited` is told of each change. */
export function Teams({ first, onEdited }: { first?: string; onEdited?: (edited: Edited) => void }) {
  const { t } = useTranslation();
  // Null while they load, 'failed' unread.
  const [squads, setSquads] = useState<Squad[] | 'failed' | null>(null);
  const [picked, setPicked] = useState(first);
  // The player edited, 'new' for one to add.
  const [open, setOpen] = useState<SquadPlayer | 'new' | null>(null);
  const [adding, setAdding] = useState(false);
  const [running, run] = useRunning();
  const [error, setError] = useState<Explained | null>(null);
  const read = () => {
    setSquads(null);
    void call<{ teams: Squad[] }>('teams').then((r) => setSquads(r.ok ? r.teams : 'failed'));
  };
  useEffect(read, []);
  const edited = (next: Edited) => {
    setSquads(next.teams);
    onEdited?.(next);
  };

  if (squads === null) {
    return (
      <div role="status" aria-label={t('squads.loading')} className={GRID}>
        {Array.from({ length: 6 }, (_, k) => (
          <Skeleton key={k} className="aspect-[3/5] rounded-lg" />
        ))}
      </div>
    );
  }
  if (squads === 'failed') {
    return (
      <ErrorNote
        text={t('error.loadFailed')}
        log
        action={
          <Button size="sm" variant="outline" onClick={read}>
            {t('error.retry')}
          </Button>
        }
      />
    );
  }
  const shown = withTeam(squads, first);
  const squad = shown.find((s) => s.name === picked) ?? shown[0];
  const remove = async () => {
    if (!(await ask({ title: t('squads.removeTeamTitle', { team: squad.name }), confirm: t('squads.remove'), danger: true }))) {
      return;
    }
    await run('remove', async () => {
      const r = await call<Edited>('teams/remove', { team: squad.name });
      setError(r.ok ? null : explain(t, r.error));
      if (r.ok) {
        edited(r);
      }
    });
  };

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-2">
        {squad && (
          <div>
            <Chips label={t('squads.pick')} value={squad.name} onChange={setPicked} options={shown.map((s) => ({ value: s.name, label: s.name }))} />
          </div>
        )}
        <Button variant="ghost" size="sm" onClick={() => setAdding(true)}>
          <Plus aria-hidden />
          {t('squads.addTeam')}
        </Button>
      </div>
      {squad && (
        <div className={GRID}>
          {squad.players.map((p) => (
            <button
              key={p.name}
              type="button"
              aria-label={t('squads.edit', { name: p.name })}
              onClick={() => setOpen(p)}
              className="grid content-start overflow-hidden rounded-lg border bg-card text-left outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <Face picture={p.picture} />
              <span className="grid gap-0.5 p-2.5">
                <span className="flex items-baseline gap-2">
                  <span className="min-w-0 flex-1 font-medium [overflow-wrap:anywhere]">{p.name}</span>
                  {p.jersey !== null && <span className="text-sm text-muted-foreground tabular-nums">#{p.jersey}</span>}
                </span>
                {p.also.length > 0 && <span className="text-sm text-muted-foreground">{t('squads.also', { teams: p.also.join(', ') })}</span>}
              </span>
            </button>
          ))}
          <button
            type="button"
            onClick={() => setOpen('new')}
            className="grid min-h-40 place-content-center justify-items-center gap-2 rounded-lg border border-dashed text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <Plus aria-hidden className="size-6" />
            {t('squads.addPlayer')}
          </button>
        </div>
      )}
      {/* A team of a match is its match's: it stays. */}
      {squad && squad.matches === 0 && (
        <Button variant="ghost" size="sm" className="w-fit text-muted-foreground" busy={running === 'remove'} onClick={() => void remove()}>
          <Trash2 aria-hidden />
          {t('squads.removeTeam')}
        </Button>
      )}
      {error && <ErrorNote {...error} />}
      {open && squad && <PlayerDialog team={squad.name} others={otherTeams(shown, squad)} player={open === 'new' ? null : open} onClose={() => setOpen(null)} onEdited={edited} />}
      {adding && (
        <TeamDialog
          onClose={() => setAdding(false)}
          onAdded={(name, next) => {
            edited(next);
            setPicked(name);
            setAdding(false);
          }}
        />
      )}
    </div>
  );
}

/** A team to add, by its name. */
function TeamDialog({ onClose, onAdded }: { onClose: () => void; onAdded: (name: string, edited: Edited) => void }) {
  const { t } = useTranslation();
  const [name, setName] = useState('');
  const [running, run] = useRunning();
  const [error, setError] = useState<Explained | null>(null);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run('add', async () => {
      const r = await call<Edited>('teams/add', { team: name.trim() });
      if (r.ok) {
        onAdded(name.trim(), r);
      } else {
        setError(r.error === 'exists' ? { text: t('squads.teamExists'), detail: null, log: false } : explain(t, r.error));
      }
    });
  };
  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent aria-describedby={undefined}>
        <DialogHeader>
          <DialogTitle>{t('squads.addTeam')}</DialogTitle>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-4">
          <label className="grid gap-1 font-medium">
            {t('squads.name')}
            <Input required autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          {error && <ErrorNote {...error} />}
          <Button type="submit" busy={running !== null} disabled={!name.trim()}>
            {t('squads.add')}
          </Button>
        </form>
      </DialogContent>
    </Dialog>
  );
}
