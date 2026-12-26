import { useEffect, useRef, useState } from 'react';
import { ArrowLeftRight, Camera, CircleCheck, Crosshair, Play, RotateCcw, HardDriveDownload, Square, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ask } from '@/components/ask';
import { ErrorNote } from '@/components/ErrorNote';
import { Tip } from '@/components/Tip';
import { Button } from '@/components/ui/button';
import { useRunning } from '@/hooks/useRunning';
import { Card } from '@/components/ui/card';
import { useFormat, type Format } from '@/lib/format';
import { CalibrateDialog } from './CalibrateDialog';
import { CourtDialog } from './CourtDialog';
import { FramingVerdict } from './FramingDialog';
import { JobProgress, roughly, useDuration } from '@/components/JobProgress';
import { importing } from '@/components/Tasks';
import { Zoomable } from '@/components/Zoomable';
import { call } from '@/lib/app';
import { explain, failedAs, type Explained } from '@/lib/errors';
import { sticky } from '@/lib/sticky';
import { imageUrl, teamNames, type Check, type Preparing } from './helpers/setup';

/** When work of `seconds` started now ends: its time today, else its day too. */
function endOf(seconds: number, language: string, f: Format): string {
  const end = new Date(Date.now() + seconds * 1000);
  return end.toDateString() === new Date().toDateString() ? end.toLocaleTimeString(language, { hour: '2-digit', minute: '2-digit' }) : f.when(end.toISOString());
}

/** A match on its way to the review: the copy, the court, a look at both before the analysis, the analysis, or why it
 * stopped. */
export function PreparingCard({ item, onChange }: { item: Preparing; onChange: () => Promise<void> }) {
  const { t, i18n } = useTranslation();
  const f = useFormat();
  const duration = useDuration();
  const [placing, setPlacing] = useState(false);
  const [calibrating, setCalibrating] = useState(false);
  const [busy, setBusy] = useState<Check | null>(null);
  const [error, setError] = useState<Explained | null>(null);
  // The pictures change when the sides swap or the court is placed again.
  const [version, setVersion] = useState(0);
  const names = teamNames(item);
  const job = item.job;
  // Stopped by the user or killed (a sleep, a crash): no failure to tell.
  const stopped = ['stopped', 'interrupted'].includes(job?.error ?? '');
  // An analysis stopped, or with tracking kept, carries on: "Reprendre"; one that failed with nothing kept, "Réessayer".
  const resumes = item.resume != null && (item.resume > 0 || item.state === 'stalled' || stopped);
  // The action running, its button showing a loader.
  const [doing, run] = useRunning();
  const act = (path: string, body: object = {}) =>
    run(path, async () => {
      setError(null);
      const r = await call<{ busy?: Check }>(path, { match: item.name, ...body });
      if (r.status === 409 && r.busy) {
        setBusy(r.busy);
      } else if (!r.ok) {
        setError(explain(t, r.error));
      } else {
        setBusy(null);
      }
      setVersion((v) => v + 1);
      await onChange();
    });
  const confirmed = async (what: 'stop' | 'delete') => {
    const question =
      what === 'stop'
        ? { title: t('app.stopTitle'), text: t('app.stopText', { context: item.state === 'running' ? 'resume' : undefined }), confirm: t('app.stop') }
        : { title: t('app.deleteTitle'), text: t('app.deleteText'), confirm: t('app.delete') };
    if (await ask({ ...question, danger: true })) {
      await act(what, what === 'stop' ? { id: item.name } : {});
    }
  };
  // The card or disk the video came from, told by a notification of the system once free, kept on screen until closed.
  const card = item.card;
  const cardBusy = useRef(card?.busy);
  useEffect(() => {
    if (cardBusy.current && card && !card.busy) {
      sticky(t('app.card.free', { card: card.name }), { body: names ? t('matchTitle', { one: names[0], two: names[1] }) : item.name, tag: `card-${item.name}` });
    }
    cardBusy.current = card?.busy;
  }, [card, names, item.name, t]);
  const status = {
    importing: importing(t, job?.stage),
    measuring: t('app.state.measuring'),
    court: item.searching
      ? t('app.state.searching')
      : item.placing
        ? t('app.state.placing')
        : item.fitFailed
          ? t('app.state.fitFailed')
          : item.missed
            ? t('app.state.missed', { gym: item.missed })
            : t('app.state.court'),
    check: t('app.state.check', { context: item.seconds == null ? 'unknown' : undefined }),
    running: [t('app.state.running'), job?.stage && t(`review.stage.${job.stage}`, { defaultValue: job.stage })].filter(Boolean).join(' · '),
    failed: t(stopped ? 'app.state.stopped' : 'app.state.failed', { step: t(`app.step.${job?.failed}`, { defaultValue: job?.failed }) }),
    elsewhere: t('app.state.elsewhere'),
    stalled: t('app.state.stalled'),
  }[item.state];

  return (
    <Card className="h-full gap-3 px-4 py-3.5">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          {item.date && (
            <time dateTime={item.date} className="text-sm font-medium text-muted-foreground">
              {f.date(item.date)}
            </time>
          )}
          <h3 className="text-lg leading-snug font-semibold [overflow-wrap:anywhere]">{names ? t('matchTitle', { one: names[0], two: names[1] }) : item.name}</h3>
        </div>
        {!job?.running && item.state !== 'elsewhere' && (
          <Tip label={t('app.delete')}>
            <Button variant="ghost" size="icon-sm" aria-label={t('app.delete')} busy={doing === 'delete'} disabled={!!doing} onClick={() => void confirmed('delete')}>
              <Trash2 aria-hidden />
            </Button>
          </Tip>
        )}
      </div>
      {job?.running ? (
        <JobProgress label={status} fraction={job.progress ?? null} part={item.state === 'running' ? job.part : null} left={item.left} late={item.late} battery={job.battery} task={job.id}>
          {status}
        </JobProgress>
      ) : item.state === 'failed' && job?.error && !stopped ? (
        <ErrorNote {...failedAs(t, status, job.error)} />
      ) : (
        <p className={(item.state === 'failed' && !stopped) || item.fitFailed || item.missed ? 'text-destructive' : undefined}>{status}</p>
      )}
      {card && (
        <p className="flex items-center gap-1.5 text-sm">
          {card.busy ? <HardDriveDownload aria-hidden className="size-4 shrink-0" /> : <CircleCheck aria-hidden className="size-4 shrink-0 text-success" />}
          {t(card.busy ? 'app.card.busy' : 'app.card.free', { card: card.name })}
        </p>
      )}
      {item.state === 'failed' && (job?.why || job?.failed === 'import') && (
        <p className="text-sm">
          {[job.why && t(`app.why.${job.why}`, { drive: job.drive, context: job.drive ? 'drive' : undefined }), job.failed === 'import' && t('app.importAgain')].filter(Boolean).join(' ')}
        </p>
      )}
      {item.state === 'check' && (
        <div className="grid gap-3 sm:grid-cols-2">
          {item.start && names && (
            <figure className="grid gap-1.5">
              <Zoomable>
                <img src={imageUrl(item.name, 'start', version)} alt="" draggable={false} className="w-full" />
              </Zoomable>
              <figcaption className="grid gap-1.5 text-sm">
                {t('app.check.sides', { left: names[0], right: names[1] })}
                <Button size="sm" variant="outline" className="w-fit" busy={doing === 'swap'} disabled={!!doing} onClick={() => void act('swap')}>
                  <ArrowLeftRight aria-hidden />
                  {t('app.check.swap')}
                </Button>
              </figcaption>
            </figure>
          )}
          {item.court && (
            <figure className="grid gap-1.5">
              <Zoomable>
                <img src={imageUrl(item.name, 'court', version)} alt="" draggable={false} className="w-full" />
              </Zoomable>
              <figcaption className="grid gap-1.5 text-sm">
                {t('app.check.court')}
                <Button size="sm" variant="outline" className="w-fit" onClick={() => setPlacing(true)}>
                  <Crosshair aria-hidden />
                  {t('app.check.replace')}
                </Button>
              </figcaption>
            </figure>
          )}
        </div>
      )}
      {item.state === 'check' && item.framing && (
        <div className="grid gap-1.5 text-sm">
          <FramingVerdict framing={item.framing} />
          <p className="m-0 text-muted-foreground">{t('app.framing.next')}</p>
        </div>
      )}
      {(item.state === 'check' || item.resume != null) && item.seconds != null && (
        <div className="grid gap-1 text-sm">
          <p>{t('app.estimate', { time: duration(roughly(item.seconds)), end: endOf(item.seconds, i18n.language, f) })}</p>
          {item.slow && <p>{t('app.estimateSlow')}</p>}
          {item.laptop && <p>{t('app.estimateLaptop')}</p>}
        </div>
      )}
      {item.lens && !job?.running && (
        <div className="grid gap-1.5 text-sm">
          <p className="m-0">{t(`app.lens.${item.lens}`)}</p>
          {item.lens === 'none' && (
            <Button size="sm" variant="outline" className="w-fit" onClick={() => setCalibrating(true)}>
              <Camera aria-hidden />
              {t('app.lens.open')}
            </Button>
          )}
        </div>
      )}
      {busy && (
        <p role="alert" className="text-sm">
          {t(busy.nice ? 'app.busyNice' : 'app.busy', { load: busy.load, cores: busy.cores })}
        </p>
      )}
      {error && <ErrorNote className="text-sm" {...error} />}
      <div className="flex flex-wrap gap-2">
        {item.state === 'court' && !job?.running && (
          <Button onClick={() => setPlacing(true)}>
            <Crosshair aria-hidden />
            {t('app.court.open')}
          </Button>
        )}
        {(item.state === 'check' || item.state === 'stalled' || (item.state === 'failed' && job?.failed === 'pipeline')) && (
          <Button busy={doing === 'run'} disabled={!!doing} onClick={() => void act('run', { anyway: !!busy })}>
            {item.state === 'check' || resumes ? <Play aria-hidden /> : <RotateCcw aria-hidden />}
            {busy ? t('app.runAnyway') : item.state === 'check' ? t('app.run') : resumes ? t('app.resume') : t('app.retry')}
          </Button>
        )}
        {item.state === 'failed' && ['speed', 'court'].includes(job?.failed ?? '') && (
          <Button busy={doing === 'court/auto'} disabled={!!doing} onClick={() => void act('court/auto')}>
            <RotateCcw aria-hidden />
            {t('app.retry')}
          </Button>
        )}
        {job?.running && (
          <Button variant="outline" busy={doing === 'stop'} disabled={!!doing} onClick={() => void confirmed('stop')}>
            <Square aria-hidden />
            {t('app.stop')}
          </Button>
        )}
      </div>
      {calibrating && <CalibrateDialog onClose={() => (setCalibrating(false), void onChange())} />}
      {placing && (
        <CourtDialog
          match={item.name}
          onClose={(placed) => {
            setPlacing(false);
            if (placed) {
              setVersion((v) => v + 1);
              void onChange();
            }
          }}
        />
      )}
    </Card>
  );
}
