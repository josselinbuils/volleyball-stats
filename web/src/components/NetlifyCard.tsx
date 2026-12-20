import { useCallback, useEffect, useState } from 'react';
import { CircleCheck, Copy, ExternalLink, LogIn, LogOut, QrCode, TriangleAlert, Upload } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ask } from '@/components/ask';
import { ErrorNote } from '@/components/ErrorNote';
import { JobLine, type Told } from '@/components/JobLine';
import { MatchPicker, PickAll, usePicks, type Hosted } from '@/components/MatchPicker';
import { Tip } from '@/components/Tip';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Spinner } from '@/components/ui/spinner';
import { useRunning } from '@/hooks/useRunning';
import { call } from '@/lib/app';
import { copyText } from '@/lib/clipboard';
import { explain, type Explained } from '@/lib/errors';

interface NetlifyState extends Hosted {
  /** Whether the app can sign in (its Netlify application set). */
  available: boolean;
  /** A sign-in waiting for the user's consent on Netlify's page. */
  connecting: boolean;
  url: string | null;
  /** Deploys in the last 30 days, the free plan's a month, and from how many the card warns. */
  deploys: number;
  free: number;
  warn: number;
  job: Told | null;
}

const POLL_MS = 2000;

/** Netlify refused the app's token (`netlify.request`'s PermissionError). Here, not in `lib/errors.ts`: the public page shares that one. */
const refused = (error: string | null | undefined) => error?.replace(/^\w+Error: /, '') === 'netlify';

/** The Site tab's "Sans serveur" card: the matches' public pages on a free Netlify site, signed in from the app. Nothing while
 * the app cannot sign in. */
export function NetlifyCard() {
  const { t } = useTranslation();
  const [state, setState] = useState<NetlifyState | null>(null);
  const [unread, setUnread] = useState<Explained | null>(null);
  const [error, setError] = useState<Explained | null>(null);
  const picks = usePicks(state?.url ? state : null);
  const [copied, setCopied] = useState<boolean | null>(null);
  const [showQr, setShowQr] = useState(false);
  const [doing, run] = useRunning();
  const refresh = useCallback(async () => {
    const r = await call<NetlifyState>('netlify');
    if (r.ok) {
      setState(r);
      setUnread(null);
    } else {
      setUnread(explain(t, r.error, 'error.loadFailed'));
    }
    return r;
  }, [t]);
  useEffect(() => void refresh(), [refresh]);
  const running = !!state?.job?.running;
  const waiting = running || !!state?.connecting;
  useEffect(() => {
    if (!waiting) {
      return;
    }
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [waiting, refresh]);
  // A deploy that ends shows its matches up to date.
  const [wasRunning, setWasRunning] = useState(false);
  if (wasRunning !== running) {
    setWasRunning(running);
    if (!running) {
      picks.reset();
    }
  }

  if (!state) {
    return unread ? (
      <Card className="gap-3 px-4 py-3.5">
        <h2 className="text-lg font-semibold">{t('netlify.title')}</h2>
        <ErrorNote
          {...unread}
          action={
            <Button size="sm" variant="outline" className="bg-card" onClick={() => void refresh()}>
              {t('error.retry')}
            </Button>
          }
        />
      </Card>
    ) : (
      <Card className="gap-3 px-4 py-3.5">
        <h2 className="text-lg font-semibold">{t('netlify.title')}</h2>
        <p role="status" className="flex items-center gap-2 text-muted-foreground">
          <Spinner />
          {t('server.loading')}
        </p>
      </Card>
    );
  }
  if (!state.available) {
    return null;
  }

  // Netlify's page opened at once, in the click: a tab opened after an answer is blocked.
  const connect = () => {
    const tab = window.open('', '_blank');
    return run('connect', async () => {
      setError(null);
      const r = await call<{ url: string }>('netlify/connect', {});
      if (r.ok) {
        if (tab) {
          tab.location.href = r.url;
        } else {
          window.open(r.url, '_blank');
        }
        await refresh();
      } else {
        tab?.close();
        setError(explain(t, r.error));
      }
    });
  };
  const disconnect = (confirmed: boolean) =>
    run('disconnect', async () => {
      if (!confirmed && !(await ask({ title: t('netlify.disconnectTitle'), text: t('netlify.disconnectText'), confirm: t('netlify.disconnect') }))) {
        return;
      }
      setError(null);
      const r = await call<NetlifyState>('netlify/disconnect', {});
      if (r.ok) {
        setState(r);
        picks.reset();
      } else {
        setError(explain(t, r.error));
      }
    });
  const signedOut: Explained = { text: t('netlify.signedOut'), detail: null, log: false };
  const publishing = doing === 'publish' || running;
  const publish = () =>
    run('publish', async () => {
      setError(null);
      const r = await call<NetlifyState>('netlify/publish', { matches: picks.chosen });
      if (r.ok) {
        setState(r);
      } else {
        setError(refused(r.error) ? signedOut : explain(t, r.error));
      }
    });
  const copy = async (url: string) => {
    try {
      await copyText(url);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  if (!state.url) {
    return (
      <Card className="gap-3 px-4 py-3.5">
        <h2 className="text-lg font-semibold">{t('netlify.title')}</h2>
        <p className="text-muted-foreground">{t('netlify.intro')}</p>
        <div className="flex flex-wrap gap-2">
          <Button busy={doing === 'connect' || state.connecting} disabled={doing === 'disconnect'} onClick={() => void connect()}>
            <LogIn aria-hidden />
            {t('netlify.connect')}
          </Button>
          {state.connecting && (
            <Button variant="outline" className="bg-card" busy={doing === 'disconnect'} onClick={() => void disconnect(true)}>
              {t('app.cancel')}
            </Button>
          )}
        </div>
        {state.connecting && <p className="text-muted-foreground">{t('netlify.consent')}</p>}
        {error && <ErrorNote {...error} />}
      </Card>
    );
  }

  return (
    <Card className="gap-3 px-4 py-3.5">
      <h2 className="text-lg font-semibold">{t('netlify.title')}</h2>
      <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
        <a href={state.url} target="_blank" rel="noreferrer" className="min-w-0 font-medium [overflow-wrap:anywhere] hover:underline">
          {state.url.replace(/^https?:\/\//, '').replace(/\/$/, '')}
          <ExternalLink aria-hidden className="ml-1.5 inline size-3.5 align-[-2px] text-muted-foreground" />
        </a>
        <div className="ml-auto flex">
          <Tip label={t(copied ? 'passwords.copied' : 'passwords.copy')}>
            <Button variant="ghost" size="icon-sm" aria-label={t(copied ? 'passwords.copied' : 'passwords.copy')} onClick={() => void copy(state.url!)}>
              {copied ? <CircleCheck aria-hidden /> : <Copy aria-hidden />}
            </Button>
          </Tip>
          <Tip label={t('netlify.qr')}>
            <Button variant="ghost" size="icon-sm" aria-label={t('netlify.qr')} onClick={() => setShowQr(true)}>
              <QrCode aria-hidden />
            </Button>
          </Tip>
        </div>
      </div>
      {copied === false && <ErrorNote text={t('passwords.copyFailed')} />}
      {state.matches.length ? <MatchPicker site={state} picks={picks} disabled={publishing} /> : <p className="text-muted-foreground">{t('netlify.none')}</p>}
      <div className="flex flex-wrap gap-2">
        <Button busy={publishing} disabled={!picks.any || doing === 'disconnect'} onClick={() => void publish()}>
          <Upload aria-hidden />
          {picks.all ? t('netlify.publishAll') : t('netlify.publish', { count: picks.chosen.length })}
        </Button>
        <PickAll picks={picks} disabled={publishing} />
        <Button variant="ghost" className="ml-auto" busy={doing === 'disconnect'} disabled={publishing} onClick={() => void disconnect(false)}>
          <LogOut aria-hidden />
          {t('netlify.disconnect')}
        </Button>
      </div>
      {state.deploys >= state.warn && (
        <p role="status" className="flex gap-2 text-sm text-muted-foreground">
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
          {t('netlify.deploys', { count: state.deploys, free: state.free })}
        </p>
      )}
      {error && <ErrorNote {...error} />}
      {state.job?.failed && refused(state.job.error) ? <ErrorNote {...signedOut} /> : <JobLine job={state.job} running={t('netlify.publishing')} />}
      {showQr && (
        <Dialog open onOpenChange={setShowQr}>
          <DialogContent className="sm:max-w-sm">
            <DialogHeader>
              <DialogTitle>{t('netlify.qr')}</DialogTitle>
            </DialogHeader>
            {/* Black on white in both themes: a phone's camera reads it so. */}
            <img src="/app/netlify/qr" alt={state.url} className="mx-auto aspect-square w-full max-w-64 rounded-md bg-white [image-rendering:pixelated]" />
          </DialogContent>
        </Dialog>
      )}
    </Card>
  );
}
