import { useState, type ReactNode } from 'react';
import { Camera, CircleCheck, CircleX, RefreshCw, ScrollText, TriangleAlert } from 'lucide-react';
import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';
import { ErrorNote, LogDialog } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { useRunning } from '@/hooks/useRunning';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { duration, roughly } from '@/components/JobProgress';
import { Spinner } from '@/components/ui/spinner';
import { cn } from '@/lib/utils';
import { CalibrateDialog } from './CalibrateDialog';
import type { Check } from './helpers/setup';

/** A check's text: what was found, and when it is not right, what to do. */
export function checkText(t: TFunction, check: Check): string {
  if (check.detail) {
    return t('app.doctor.failed', { detail: check.detail });
  }
  switch (check.id) {
    case 'tools':
      if (check.status === 'ok') {
        return check.version ? t('app.doctor.tools.ok', { version: check.version }) : t('app.doctor.tools.okPlain');
      }
      if (check.status === 'warn') {
        return t('app.doctor.tools.other', { version: check.version, wanted: check.wanted });
      }
      return check.fetch && !check.command ? t('app.doctor.tools.fetch') : t('app.doctor.tools.missing', { tools: (check.missing as string[]).join(', ') });
    case 'gpu':
      return t(`app.doctor.gpu.${check.kind}`, { name: check.name });
    case 'memory':
      return t(`app.doctor.memory.${check.status}${check.status !== 'ok' && check.wsl ? 'Wsl' : ''}`, { gb: check.gb });
    case 'disk':
      return check.slow
        ? t('app.doctor.disk.slow', { gb: check.gb })
        : t(`app.doctor.disk.${check.status}`, { gb: check.gb, need: check.need, drive: check.drive, context: check.drive ? 'drive' : undefined });
    case 'models':
      return check.status === 'ok' ? t('app.doctor.models.ok') : t('app.doctor.models.missing', { count: check.missing as number });
    case 'speed':
      return check.hour == null ? t('app.doctor.speed.unknown') : t(`app.doctor.speed.${check.status}`, { time: duration(t, roughly(check.hour)) });
    case 'code':
      return check.status === 'ok' ? t('app.doctor.code.ok') : t('app.doctor.code.behind', { count: check.behind });
    case 'busy':
      return check.status === 'ok' ? t('app.doctor.busy.ok') : t('app.doctor.busy.busy', { load: check.load, cores: check.cores });
  }
}

const ICONS = { ok: CircleCheck, warn: TriangleAlert, error: CircleX };
const COLOURS = { ok: 'text-(--point)', warn: 'text-warning', error: 'text-destructive' };

/** Every check of the machine, passed or not, one not right with what repairs it (`fix`). */
export function Doctor({ checks, fix, onRecheck, onClose }: { checks: Check[] | 'failed' | null; fix: (check: Check) => ReactNode; onRecheck: () => Promise<void>; onClose: () => void }) {
  const [checking, run] = useRunning();
  const { t } = useTranslation();
  const [reading, setReading] = useState(false);
  const [calibrating, setCalibrating] = useState(false);

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('app.doctor.title')}</DialogTitle>
        </DialogHeader>
        {checks === 'failed' ? (
          <ErrorNote text={t('error.noAnswer')} />
        ) : checks ? (
          <ul className="grid gap-3">
            {checks.map((check) => {
              const Icon = ICONS[check.status];
              return (
                <li key={check.id} className="flex items-start gap-2">
                  <Icon aria-label={t(`app.doctor.status.${check.status}`)} className={cn('mt-0.5 size-4 shrink-0', COLOURS[check.status])} />
                  <span className="grid gap-1">
                    <span className="font-medium">{t(`app.doctor.name.${check.id}`)}</span>
                    <span className="text-muted-foreground">{checkText(t, check)}</span>
                    {check.command && <code className="w-fit rounded-md bg-muted px-2 py-1 font-mono text-xs select-all">{check.command}</code>}
                    {check.status !== 'ok' && fix(check)}
                  </span>
                </li>
              );
            })}
          </ul>
        ) : (
          <p role="status" className="flex items-center gap-2 text-muted-foreground">
            <Spinner />
            {t('app.doctor.checking')}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" busy={!!checking} onClick={() => void run('recheck', onRecheck)}>
            <RefreshCw aria-hidden />
            {t('app.doctor.again')}
          </Button>
          <Button variant="outline" onClick={() => setReading(true)}>
            <ScrollText aria-hidden />
            {t('error.log')}
          </Button>
          <Button variant="outline" onClick={() => setCalibrating(true)}>
            <Camera aria-hidden />
            {t('app.lens.open')}
          </Button>
        </div>
        {reading && <LogDialog onClose={() => setReading(false)} />}
        {calibrating && <CalibrateDialog onClose={() => setCalibrating(false)} />}
      </DialogContent>
    </Dialog>
  );
}
