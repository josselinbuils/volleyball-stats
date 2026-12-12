import { useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Chips } from '@/components/Chips';
import { ErrorNote } from '@/components/ErrorNote';
import { SQUAD_CARD, SQUAD_GRID, SquadCard } from '@/components/SquadCard';
import { PlayerDialog } from '@/components/Teams/PlayerDialog';
import { otherTeams, pictureUrl, shownTeams, type Edited, type Squad, type SquadPlayer } from '@/components/Teams/helpers/squads';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { call } from '@/lib/app';
import { cn } from '@/lib/utils';

/** The club's teams (those of its dialog) and their players (picture, name, jersey number), one team at a time: a player
 * added, changed or removed. `first` opens on that team, another's too; `onEdited` is told of each change. */
export function Teams({ first, onEdited }: { first?: string; onEdited?: (edited: Edited) => void }) {
  const { t } = useTranslation();
  // Null while they load, 'failed' unread.
  const [squads, setSquads] = useState<Squad[] | 'failed' | null>(null);
  const [picked, setPicked] = useState(first);
  // The player edited, 'new' for one to add.
  const [open, setOpen] = useState<SquadPlayer | 'new' | null>(null);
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
      <div role="status" aria-label={t('squads.loading')} className={SQUAD_GRID}>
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
  const shown = shownTeams(squads, first);
  const squad = shown.find((s) => s.name === picked) ?? shown[0];
  if (!squad) {
    return <p className="m-0 rounded-lg border bg-card px-4 py-3 text-muted-foreground">{t('squads.none')}</p>;
  }

  return (
    <div className="grid gap-4">
      <Chips label={t('squads.pick')} value={squad.name} onChange={setPicked} options={shown.map((s) => ({ value: s.name, label: s.name }))} />
      <div className={SQUAD_GRID}>
        {squad.players.map((p) => (
          <button
            key={p.name}
            type="button"
            aria-label={t('squads.edit', { name: p.name })}
            onClick={() => setOpen(p)}
            className={cn(SQUAD_CARD, 'text-left outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50')}
          >
            <SquadCard src={p.picture && pictureUrl(p.picture)} name={p.name} jersey={p.jersey} also={p.also} />
          </button>
        ))}
        <button
          type="button"
          onClick={() => setOpen('new')}
          className="grid min-h-40 place-content-center justify-items-center gap-2 rounded-lg border border-dashed p-3 text-center text-balance text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <Plus aria-hidden className="size-6" />
          {t('squads.addPlayer')}
        </button>
      </div>
      {open && <PlayerDialog team={squad.name} others={otherTeams(shown, squad)} player={open === 'new' ? null : open} onClose={() => setOpen(null)} onEdited={edited} />}
    </div>
  );
}
