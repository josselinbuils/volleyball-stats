import { useId, useState, type FormEvent } from 'react';
import { ImagePlus, UserX } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ask } from '@/components/ask';
import { ErrorNote } from '@/components/ErrorNote';
import { Face } from '@/components/SquadCard';
import { Hint } from '@/components/Tip';
import { NETWORKS, pictureUrl, type Edited, type Handles, type SquadPicture, type SquadPlayer } from '@/components/Teams/helpers/squads';
import { shrink } from '@/components/helpers/club';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { InputGroup, InputGroupAddon, InputGroupInput, InputGroupText } from '@/components/ui/input-group';
import { Checkbox } from '@/components/ui/checkbox';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { useRunning } from '@/hooks/useRunning';
import { call } from '@/lib/app';
import { explain, type Explained } from '@/lib/errors';
import { useFormat } from '@/lib/format';
import { cn } from '@/lib/utils';

// As the matches' pictures.
const PICTURE_PX = 480;

/** A player of `team`, null for one to add: their picture, name, jersey number, the `others` of the club's teams they
 * also play in and which of these is their own, their consent to appear unblurred on social networks and their accounts
 * there. A name, picture or consent changes in all of them, and the name in every match. */
export function PlayerDialog({ team, others, player, onClose, onEdited }: { team: string; others: string[]; player: SquadPlayer | null; onClose: () => void; onEdited: (edited: Edited) => void }) {
  const { t } = useTranslation();
  const [name, setName] = useState(player?.name ?? '');
  const [jersey, setJersey] = useState(player?.jersey == null ? '' : String(player.jersey));
  const [also, setAlso] = useState(player?.also ?? []);
  const [home, setHome] = useState(player?.home ?? null);
  const [social, setSocial] = useState(player?.social ?? false);
  const [handles, setHandles] = useState<Handles>(player?.handles ?? {});
  const fmt = useFormat();
  const homeId = useId();
  // The one picked or imported here: undefined, unchanged.
  const [picture, setPicture] = useState<SquadPicture | string | undefined>(undefined);
  const same = [...(player?.also ?? []), ...(player?.namesakes ?? [])];
  const [apart, setApart] = useState(!!player && !player.also.length && player.namesakes.length > 0);
  const [running, run] = useRunning<'save' | 'remove'>();
  const [error, setError] = useState<Explained | null>(null);
  const shown = picture ?? player?.picture ?? null;
  // Not a match's own: its matches' pictures are all to pick again.
  const chosen = picture !== undefined || !!player?.chosen;
  // Those the tab lists, among their teams.
  const theirTeams = [team, ...others.filter((o) => also.includes(o))];
  const several = theirTeams.length > 1 && !apart;
  // Left out while not said: unchanged.
  const theirs = several ? (home && theirTeams.includes(home) ? home : undefined) : null;
  const isShown = (choice: SquadPicture) => typeof shown === 'object' && shown?.file === choice.file && shown.match === choice.match;

  const send = async (merge: boolean): Promise<void> => {
    const r = await call<Edited & { name?: string }>('teams/player', {
      team,
      name: player?.name ?? null,
      to: {
        name: name.trim(),
        jersey: jersey === '' ? null : Number(jersey),
        teams: apart ? [team] : [team, ...also],
        home: theirs,
        apart,
        social,
        handles,
        ...(picture !== undefined && { picture }),
      },
      merge,
    });
    if (r.ok) {
      onEdited(r);
      onClose();
    } else if (r.error === 'exists') {
      if (await ask({ title: t('squads.mergeTitle', { name: name.trim() }), text: t('squads.mergeText'), confirm: t('squads.merge') })) {
        await send(true);
      }
    } else if (r.error === 'handle') {
      setError({ text: t('squads.badHandle'), detail: null, log: false });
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
              <Face src={shown && pictureUrl(shown)} />
            </div>
            <div className="grid min-w-0 flex-1 content-start gap-3">
              <label className="grid gap-1 font-medium">
                {t('squads.name')}
                <Input required autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
              </label>
              <label className="grid w-20 gap-1 font-medium">
                {t('squads.jersey')}
                <Input inputMode="numeric" maxLength={2} autoComplete="off" value={jersey} onChange={(e) => setJersey(e.target.value.replace(/\D/g, ''))} className="tabular-nums" />
              </label>
            </div>
          </div>
          <div className="grid gap-2">
            {player && player.choices.length > (chosen ? 0 : 1) && (
              <div className="grid grid-cols-5 gap-1.5">
                {player.choices.map((c, k) => (
                  <button
                    key={`${c.match}/${c.file}`}
                    type="button"
                    aria-pressed={isShown(c)}
                    onClick={() => setPicture(c)}
                    className={cn('overflow-hidden rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50', isShown(c) ? 'ring-2 ring-primary' : 'opacity-90 hover:opacity-100')}
                  >
                    <Face src={pictureUrl(c)} alt={t('review.photoN', { n: k + 1 })} />
                  </button>
                ))}
              </div>
            )}
            <label className="inline-flex h-8 w-fit cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-background px-2.5 font-medium focus-within:ring-3 focus-within:ring-ring/50 hover:bg-muted">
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
          </div>
          {others.length > 0 && !apart && (
            <fieldset className="grid gap-1.5">
              <legend className="mb-1.5 font-medium">{t('squads.alsoIn')}</legend>
              {others.map((o) => (
                <label key={o} className="flex items-center gap-2">
                  <Checkbox checked={also.includes(o)} onCheckedChange={(checked) => setAlso((teams) => (checked === true ? [...teams, o] : teams.filter((x) => x !== o)))} />
                  {o}
                </label>
              ))}
            </fieldset>
          )}
          {several && (
            <div className="grid gap-1.5">
              <span id={homeId} className="flex items-center gap-2 font-medium">
                {t('squads.home')}
                <Hint label={t('squads.homeHint')} />
              </span>
              <RadioGroup aria-labelledby={homeId} value={theirs ?? ''} onValueChange={setHome} className="gap-1.5">
                {theirTeams.map((o) => (
                  <label key={o} className="flex items-center gap-2">
                    <RadioGroupItem value={o} />
                    {o}
                  </label>
                ))}
              </RadioGroup>
            </div>
          )}
          {player && same.length > 0 && (
            <div className="flex items-center gap-2">
              <label className="flex items-center gap-2">
                <Checkbox checked={apart} onCheckedChange={(checked) => setApart(checked === true)} />
                {t('squads.apart', { teams: same.join(', '), name: player.name })}
              </label>
              <Hint label={t('squads.apartHint')} />
            </div>
          )}
          <div className="grid gap-1.5">
            <div className="flex items-center gap-2">
              <label className="flex items-center gap-2 font-medium">
                <Checkbox checked={social} onCheckedChange={(checked) => setSocial(checked === true)} />
                {t('squads.social')}
              </label>
              <Hint label={t('squads.socialHint')} />
            </div>
            {social && player?.social && player.since && <span className="text-sm text-muted-foreground">{t('squads.since', { date: fmt.date(player.since.slice(0, 10)) })}</span>}
            {social && (
              <div className="grid grid-cols-2 gap-3">
                {NETWORKS.map((network) => (
                  <label key={network} className="grid gap-1 font-medium">
                    {t(`squads.${network}`)}
                    <InputGroup>
                      <InputGroupAddon>
                        <InputGroupText>@</InputGroupText>
                      </InputGroupAddon>
                      <InputGroupInput
                        autoComplete="off"
                        spellCheck={false}
                        pattern="@?[A-Za-z0-9._]{1,30}"
                        value={handles[network] ?? ''}
                        onChange={(e) => setHandles((h) => ({ ...h, [network]: e.target.value.replace(/^@/, '') }))}
                      />
                    </InputGroup>
                  </label>
                ))}
              </div>
            )}
          </div>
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
