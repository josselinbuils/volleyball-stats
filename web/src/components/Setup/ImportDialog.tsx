import { useEffect, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { clock } from '@/lib/format';
import { cn } from '@/lib/utils';
import { call } from '@/lib/app';
import type { Explained } from '@/lib/errors';
import { RecordingPlayer } from './RecordingPlayer';
import { SourcePicker, type Found } from './SourcePicker';
import { suggestedTeams, type ClubState } from '@/components/helpers/club';
import { Input } from '@/components/ui/input';
import { ColourInput } from '@/components/ColourInput';
import { RecordingChoice } from '@/components/Setup/RecordingChoice';
import { NET_RANGE, importError, parseTime, validName } from './helpers/setup';

interface TeamField {
  name: string;
  colour: string | null;
}

/** A match imported from the camera's card, a folder or a video picked in the system's file window: where, which recording, the teams, the day. The copy, then the
 * court's search, run in the background. */
export function ImportDialog({ onClose }: { onClose: (started: boolean) => void }) {
  const { t, i18n } = useTranslation();
  const metres = (x: number) => x.toLocaleString(i18n.language, { maximumFractionDigits: 2 });
  const [found, setFound] = useState<Found | null>(null);
  const [recording, setRecording] = useState(0);
  const [teams, setTeams] = useState<[TeamField, TeamField]>([
    { name: '', colour: null },
    { name: '', colour: null },
  ]);
  const [date, setDate] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [net, setNet] = useState('');
  // The player's time, following the last one typed in the cut's fields.
  const [previewAt, setPreviewAt] = useState(0);
  const [error, setError] = useState<Explained | null>(null);
  const [sending, setSending] = useState(false);
  const [suggested, setSuggested] = useState<string[]>([]);
  useEffect(() => {
    void call<ClubState>('club').then((r) => {
      if (r.ok) {
        setSuggested(suggestedTeams(r));
        setNet((typed) => typed || metres(r.net));
      }
    });
  }, []);
  const refuse = (error: string | undefined) => {
    const [key, values, detail] = importError(error);
    // Only a failure the app does not name may tell more in its log.
    setError({ text: t(key, values), detail: detail ?? null, log: key === 'app.import.failed' });
  };
  const read = (r: Found) => {
    setFound(r);
    setRecording(r.recordings.length - 1);
    setDate(r.recordings[r.recordings.length - 1].date);
    setFrom('');
    setTo('');
    setPreviewAt(0);
  };

  const times = [from, to].map((v) => (v.trim() ? parseTime(v) : 0));
  const netM = Number(net.replace(',', '.'));
  const netOk = net.trim() !== '' && netM >= NET_RANGE[0] && netM <= NET_RANGE[1];
  const ready = found && teams.every((team) => validName(team.name)) && times.every((v) => v !== null) && !!date && netOk;
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!ready || sending) {
      return;
    }
    setSending(true);
    setError(null);
    const r = await call('import', {
      source: found.source,
      recording: recording + 1,
      teams: teams.map((team) => ({ name: team.name.trim(), colour: team.colour })),
      date,
      net: netM,
      from: from.trim() || null,
      to: to.trim() || null,
    });
    setSending(false);
    if (r.ok) {
      onClose(true);
    } else {
      refuse(r.error);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose(false)}>
      <DialogContent
        className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-3xl"
        // A click beside it keeps what was typed or clicked: it closes by its cross or Escape.
        onInteractOutside={(event) => event.preventDefault()}
      >
        <DialogHeader>
          <DialogTitle>{t('app.import.title')}</DialogTitle>
          <DialogDescription>{t('app.import.where')}</DialogDescription>
        </DialogHeader>
        <SourcePicker onStart={() => (setError(null), setFound(null))} onFound={read} onError={refuse} />
        {found && (
          <form onSubmit={submit} className="grid gap-4">
            {found.recordings.length > 1 && (
              <RecordingChoice recordings={found.recordings} value={recording} onChange={(k) => (setRecording(k), setDate(found.recordings[k].date), setFrom(''), setTo(''), setPreviewAt(0))} />
            )}
            <RecordingPlayer
              key={recording}
              source={found.source}
              recording={recording + 1}
              chapters={found.recordings[recording].chapters}
              at={previewAt}
              from={from.trim() ? times[0] : null}
              to={to.trim() ? times[1] : null}
              onPick={(key, seconds) => (key === 'from' ? setFrom : setTo)(clock(seconds))}
            />
            <div className="flex flex-wrap gap-3">
              {(
                [
                  ['from', from, setFrom],
                  ['to', to, setTo],
                ] as const
              ).map(([key, value, set], k) => (
                <label key={key} className="grid gap-1">
                  {t(`app.import.${key}`)}
                  <Input
                    placeholder={key === 'from' ? '0:00' : clock(found.recordings[recording].duration)}
                    value={value}
                    aria-invalid={times[k] === null}
                    onChange={(e) => {
                      set(e.target.value);
                      const typed = parseTime(e.target.value);
                      if (typed !== null) {
                        setPreviewAt(Math.min(typed, found.recordings[recording].duration));
                      }
                    }}
                    className="w-28 tabular-nums"
                  />
                </label>
              ))}
            </div>
            <fieldset className="grid gap-1.5">
              <legend className="mb-1.5 font-medium">{t('app.import.sides')}</legend>
              <div className="grid gap-3 sm:grid-cols-2">
                {teams.map((team, k) => (
                  <div key={k} className="grid gap-1">
                    <label htmlFor={`team-${k}`} className={cn('text-sm text-muted-foreground', k === 1 && 'sm:text-right')}>
                      {t(k === 0 ? 'app.import.left' : 'app.import.right')}
                    </label>
                    <div className="flex gap-2">
                      <Input
                        id={`team-${k}`}
                        list="team-names"
                        autoComplete="off"
                        required
                        value={team.name}
                        aria-invalid={team.name !== '' && !validName(team.name)}
                        onChange={(e) => setTeams((all) => all.map((x, j) => (j === k ? { ...x, name: e.target.value } : x)) as [TeamField, TeamField])}
                        className="flex-1"
                      />
                      <ColourInput
                        aria-label={t('app.import.colour')}
                        value={team.colour ?? '#888888'}
                        onChange={(e) => setTeams((all) => all.map((x, j) => (j === k ? { ...x, colour: e.target.value } : x)) as [TeamField, TeamField])}
                        className={cn(!team.colour && 'opacity-50')}
                      />
                    </div>
                    {/[,:]/.test(team.name) && <span className={cn('text-sm text-muted-foreground', k === 1 && 'sm:text-right')}>{t('app.import.nameChars')}</span>}
                  </div>
                ))}
              </div>
            </fieldset>
            <datalist id="team-names">
              {suggested.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
            <div className="flex flex-wrap gap-3">
              <label className="grid gap-1 font-medium">
                {t('app.import.date')}
                <Input type="date" required value={date} onChange={(e) => setDate(e.target.value)} className="w-fit" />
              </label>
              <label className="grid gap-1 font-medium">
                {t('app.import.net')}
                <span className="flex items-center gap-2 font-normal">
                  <Input
                    inputMode="decimal"
                    required
                    placeholder={metres(2.43)}
                    value={net}
                    aria-invalid={net.trim() !== '' && !netOk}
                    onChange={(e) => setNet(e.target.value)}
                    className="w-20 tabular-nums"
                  />
                  m
                </span>
              </label>
            </div>
            <Button type="submit" busy={sending} disabled={!ready}>
              {t('app.import.start')}
            </Button>
          </form>
        )}
        {error && <ErrorNote {...error} />}
      </DialogContent>
    </Dialog>
  );
}
