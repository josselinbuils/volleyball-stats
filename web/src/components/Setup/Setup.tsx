import { useCallback, useEffect, useRef, useState } from 'react';
import { Download, FolderInput, Frame, ListChecks, MapPin, Shield, Stethoscope, TriangleAlert, Video, Wifi } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { useRunning } from '@/hooks/useRunning';
import { ClubDialog } from '@/components/ClubDialog';
import { Doctor, checkText } from './Doctor';
import { FirstSteps } from './FirstSteps';
import { FramingDialog } from './FramingDialog';
import { GuideDialog } from './GuideDialog';
import { GymsDialog } from './Gyms';
import { ImportDialog } from './ImportDialog';
import { NetworkDialog } from './NetworkDialog';
import { PreparingCard } from './PreparingCard';
import { UpdateLine } from '@/components/Update';
import { explain, failedAs, type Explained } from '@/lib/errors';
import { call } from '@/lib/app';
import { useFormat } from '@/lib/format';
import { reloadWhenFree } from '@/lib/reload';
import { dropSticky } from '@/lib/sticky';
import { STEPS, type AppState, type Check, type FirstState, type FirstStep } from './helpers/setup';

/** Whether the models' download brings what `check` lacks: the models, ffmpeg where the app installs it. */
const downloads = (check: Check) => check.id === 'models' || (check.id === 'tools' && !!check.fetch);

// Polled faster while something runs.
const BUSY_MS = 3000;
const IDLE_MS = 20_000;

/** On the review's list of the matches: what used to need a command. The machine's problems, the guided first run
 * (`first`, as the list came; `onReview` opens a match for its review step), importing a match, the matches being prepared
 * until their review opens. */
export function Setup({ first: given, onReview, reviewing }: { first?: FirstState; onReview?: (() => void) | false; reviewing: boolean }) {
  const { t } = useTranslation();
  const f = useFormat();
  const [state, setState] = useState<AppState | null>(null);
  // The machine's checks: null while they run the first time, 'failed' when the server did not answer.
  const [checks, setChecks] = useState<Check[] | 'failed' | null>(null);
  const [modelsError, setModelsError] = useState<Explained | null>(null);
  const [dialog, setDialog] = useState<'import' | 'guide' | 'framing' | 'doctor' | 'club' | 'gyms' | 'network' | null>(null);
  const since = useRef<number | null>(null);
  const refresh = useCallback(async () => {
    // Unanswered (the server restarts): the next poll reads it.
    const found = await call<AppState>('state');
    // The server stopped or restarted: what it told on screen is gone with it.
    if (!found.ok || (since.current !== null && found.since !== since.current)) {
      dropSticky();
    }
    if (found.ok) {
      since.current = found.since;
      setState(found);
    }
  }, []);
  const recheck = useCallback(async () => {
    try {
      const found = await fetch('/app/doctor');
      setChecks(found.ok ? ((await found.json()) as Check[]) : 'failed');
    } catch {
      setChecks('failed');
    }
  }, []);
  useEffect(() => {
    void refresh();
    void recheck();
  }, [refresh, recheck]);
  const updating = !!state?.learn.job?.running;
  const running = !!state && (state.preparing.some((p) => p.job?.running) || !!state.models?.running || updating);
  useEffect(() => {
    const timer = window.setInterval(() => void refresh(), running || dialog ? BUSY_MS : IDLE_MS);
    return () => window.clearInterval(timer);
  }, [refresh, running, dialog]);
  // A match whose pipeline ends opens from the list: the page reloads to show it there.
  const wasRunning = useRef<string[]>([]);
  useEffect(() => {
    if (!state) {
      return;
    }
    if (wasRunning.current.some((name) => !state.preparing.some((p) => p.name === name))) {
      reloadWhenFree();
    }
    wasRunning.current = state.preparing.filter((p) => p.state === 'running').map((p) => p.name);
  }, [state]);
  // The update ended: the cards say again which matches wait for one.
  const wasUpdating = useRef(false);
  useEffect(() => {
    if (wasUpdating.current && !updating) {
      reloadWhenFree();
    }
    wasUpdating.current = updating;
  }, [updating]);
  // Models downloaded: their check passes.
  const modelsRunning = !!state?.models?.running;
  const [starting, run] = useRunning();
  useEffect(() => {
    if (!modelsRunning) {
      void recheck();
    }
  }, [modelsRunning, recheck]);

  // As the list came until the first poll answers.
  const first = state?.first ?? given;
  const left = !!first && STEPS.some((s) => !first.done.includes(s));
  const [marking, runMark] = useRunning<'guide' | 'hidden'>();
  const [markError, setMarkError] = useState<Explained | null>(null);
  const mark = (seen: 'guide' | 'hidden', value = true) =>
    runMark(seen, async () => {
      const r = await call('first', { seen, value });
      setMarkError(r.ok || seen === 'guide' ? null : explain(t, r.error));
      await refresh();
    });
  // The code's version has its own notice (Behind), the machine's load only matters when a pipeline starts.
  const found = (Array.isArray(checks) ? checks : []).filter((c) => c.status !== 'ok' && c.id !== 'code' && c.id !== 'busy');
  // An error stays on the list; a warning shows in Diagnostics, counted on its button until it is opened.
  const problems = found.filter((c) => c.status === 'error');
  const unseen = found.filter((c) => c.status === 'warn' && !c.closed);
  const seen = async () => {
    const told = await Promise.all(unseen.map(async (c) => ((await call('doctor', { id: c.id, status: c.status })).ok ? c.id : null)));
    setChecks((all) => (Array.isArray(all) ? all.map((c) => (told.includes(c.id) ? { ...c, closed: true } : c)) : all));
  };
  const openDialog = (which: NonNullable<typeof dialog>) => {
    setDialog(which);
    if (which === 'guide' && first && !first.done.includes('guide')) {
      void mark('guide');
    }
    if (which === 'doctor') {
      void seen();
    }
  };
  const step = (s: FirstStep) => {
    if (s === 'review') {
      if (onReview) {
        onReview();
      }
    } else if (s === 'share') {
      location.hash = '#site';
    } else if (s !== 'analysis') {
      openDialog(s);
    }
  };

  /** What repairs `check` from here: the download of what it lacks, and how it went. */
  const fix = (check: Check) =>
    downloads(check) && (
      <>
        <Button
          size="sm"
          variant="outline"
          className="w-fit bg-card"
          busy={modelsRunning || !!starting}
          onClick={() =>
            void run('models', async () => {
              const r = await call('models', {});
              setModelsError(r.ok ? null : explain(t, r.error));
              await refresh();
            })
          }
        >
          <Download aria-hidden />
          {modelsRunning ? t('app.doctor.downloading') : t('app.doctor.download')}
        </Button>
        {modelsError && <ErrorNote {...modelsError} />}
        {state?.models?.failed && !modelsRunning && <ErrorNote text={t('app.doctor.downloadFailed')} />}
      </>
    );

  return (
    <section className="grid gap-3" aria-label={t('app.setup')}>
      {state?.backup && (
        <Alert variant={state.backup.kind === 'off' || state.backup.kind === 'old' ? 'warning' : 'destructive'} className="sm:items-center sm:*:[svg]:translate-y-0">
          <TriangleAlert aria-hidden />
          <AlertDescription className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            {state.backup.error ? (
              <ErrorNote {...failedAs(t, t(`app.backup.${state.backup.kind}`), state.backup.error)} />
            ) : (
              <span className="[overflow-wrap:anywhere]">
                {state.backup.kind === 'old' ? (state.backup.at ? t('app.backup.old', { at: f.when(state.backup.at) }) : t('app.backup.never')) : t(`app.backup.${state.backup.kind}`)}
              </span>
            )}
            <Button size="sm" variant="outline" className="w-fit bg-card" asChild>
              <a href="#site">{t('app.backup.open')}</a>
            </Button>
          </AlertDescription>
        </Alert>
      )}
      {problems.map((check) => (
        <Alert key={check.id} variant="destructive">
          <TriangleAlert aria-hidden />
          <AlertTitle>{t(`app.doctor.name.${check.id}`)}</AlertTitle>
          <AlertDescription className="grid gap-2">
            <span>{checkText(t, check)}</span>
            {check.command && <code className="w-fit rounded-md bg-muted px-2 py-1 font-mono text-xs select-all">{check.command}</code>}
            {fix(check)}
          </AlertDescription>
        </Alert>
      ))}
      {first && left && !first.hidden && <FirstSteps first={first} onStep={step} onHide={() => void mark('hidden')} hiding={marking === 'hidden'} opening={reviewing} reviewable={!!onReview} />}
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => setDialog('import')}>
          <FolderInput aria-hidden />
          {t('app.import.open')}
        </Button>
        <Button variant="outline" className="bg-card" onClick={() => openDialog('guide')}>
          <Video aria-hidden />
          {t('app.guide.open')}
        </Button>
        <Button variant="outline" className="bg-card" onClick={() => openDialog('framing')}>
          <Frame aria-hidden />
          {t('app.framing.open')}
        </Button>
        <Button variant="outline" className="bg-card" onClick={() => openDialog('club')}>
          <Shield aria-hidden />
          {t('app.club.open')}
        </Button>
        <Button variant="outline" className="bg-card" onClick={() => openDialog('gyms')}>
          <MapPin aria-hidden />
          {t('app.gyms.open')}
        </Button>
        <Button variant="outline" className="relative bg-card" onClick={() => openDialog('doctor')}>
          <Stethoscope aria-hidden />
          {t('app.doctor.open')}
          {unseen.length > 0 && (
            <span
              aria-label={t('app.doctor.warnings', { count: unseen.length })}
              className="absolute -top-2 -right-2.5 min-w-5 rounded-full bg-warning px-1.5 text-xs leading-5 font-semibold text-black tabular-nums"
            >
              {unseen.length}
            </span>
          )}
        </Button>
        <Button variant="outline" className="bg-card" onClick={() => openDialog('network')}>
          <Wifi aria-hidden />
          {t('app.network.open')}
        </Button>
        {first && left && first.hidden && (
          <Button variant="outline" className="bg-card" busy={marking === 'hidden'} onClick={() => void mark('hidden', false)}>
            <ListChecks aria-hidden />
            {t('app.first.title')}
          </Button>
        )}
      </div>
      {markError && <ErrorNote {...markError} />}
      {state && <UpdateLine learn={state.learn} onChange={refresh} />}
      {state && state.preparing.length > 0 && (
        <div className="grid gap-3">
          <h2 className="px-1 text-lg font-semibold">{t('app.preparing')}</h2>
          <ol className="grid gap-3 lg:grid-cols-2">
            {state.preparing.map((item) => (
              <li key={item.name}>
                <PreparingCard item={item} onChange={refresh} />
              </li>
            ))}
          </ol>
        </div>
      )}
      {dialog === 'import' && (
        <ImportDialog
          onClose={(started) => {
            setDialog(null);
            if (started) {
              void refresh();
            }
          }}
        />
      )}
      {dialog === 'guide' && <GuideDialog onClose={() => setDialog(null)} onFraming={() => openDialog('framing')} />}
      {dialog === 'framing' && <FramingDialog onClose={() => setDialog(null)} onGuide={() => openDialog('guide')} />}
      {dialog === 'club' && <ClubDialog onClose={() => setDialog(null)} />}
      {dialog === 'network' && <NetworkDialog onClose={() => setDialog(null)} />}
      {dialog === 'gyms' && <GymsDialog onClose={() => setDialog(null)} />}
      {dialog === 'doctor' && <Doctor checks={checks} fix={fix} onRecheck={recheck} onClose={() => setDialog(null)} />}
    </section>
  );
}
