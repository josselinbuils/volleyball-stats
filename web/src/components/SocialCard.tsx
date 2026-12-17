import { useCallback, useEffect, useState } from 'react';
import { CircleCheck, Copy, Link2, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ask } from '@/components/ask';
import { ErrorNote } from '@/components/ErrorNote';
import { Hint, Tip } from '@/components/Tip';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Checkbox } from '@/components/ui/checkbox';
import { Input } from '@/components/ui/input';
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select';
import { Spinner } from '@/components/ui/spinner';
import { useRunning } from '@/hooks/useRunning';
import { call } from '@/lib/app';
import { copyText } from '@/lib/clipboard';
import { explain, failedAs, type Explained } from '@/lib/errors';
import { useFormat } from '@/lib/format';
import { cn } from '@/lib/utils';

/** A token of the social networks' endpoint (social.view): never its key, which only the server keeps. */
interface SocialToken {
  id: string;
  name: string;
  created: string;
  expires: string;
  expired: boolean;
  /** Its last use, nginx's time; null before. */
  used: string | null;
}

interface SocialState {
  on: boolean;
  tokens: SocialToken[];
  /** Players who agreed to be named. */
  agreed: number;
  /** The last push of the posts, failed. */
  error: string | null;
}

const DAYS = [7, 30, 90];

/** The Site tab's "Données pour IA et applis": the endpoint where an AI or an app reads each match's picture and facts (social.py),
 * on or off, and its links, each with its own token. */
export function SocialCard() {
  const { t } = useTranslation();
  const f = useFormat();
  const [state, setState] = useState<SocialState | null>(null);
  const [unread, setUnread] = useState<Explained | null>(null);
  const [error, setError] = useState<Explained | null>(null);
  const [name, setName] = useState('');
  const [days, setDays] = useState(30);
  // The link just made, shown once.
  const [made, setMade] = useState<{ id: string; name: string; link: string } | null>(null);
  const [copied, setCopied] = useState<boolean | null>(null);
  const [doing, run] = useRunning();
  const refresh = useCallback(async () => {
    const r = await call<SocialState>('social');
    if (r.ok) {
      setState(r);
      setUnread(null);
    } else {
      setUnread(explain(t, r.error, 'error.loadFailed'));
    }
  }, [t]);
  useEffect(() => void refresh(), [refresh]);

  const title = (
    <div className="flex items-center gap-2">
      <h2 className="text-lg font-semibold">{t('social.title')}</h2>
      <Hint label={t('social.intro')} />
    </div>
  );
  if (!state) {
    return (
      <Card className="gap-3 px-4 py-3.5">
        {title}
        {unread ? (
          <ErrorNote
            {...unread}
            action={
              <Button size="sm" variant="outline" className="bg-card" onClick={() => void refresh()}>
                {t('error.retry')}
              </Button>
            }
          />
        ) : (
          <p role="status" className="flex items-center gap-2 text-muted-foreground">
            <Spinner />
            {t('server.loading')}
          </p>
        )}
      </Card>
    );
  }

  const send = (key: string, route: string, body: object) =>
    run(key, async () => {
      setError(null);
      const r = await call<SocialState & { link?: string }>(route, body);
      if (r.ok) {
        setState(r);
      } else {
        setError(explain(t, r.error));
      }
      return r;
    });
  const create = async () => {
    const r = await send('create', 'social/token', { name, days });
    if (r.ok && r.link) {
      setMade({ id: /\/social\/([0-9a-f]+)\//.exec(r.link)?.[1] ?? '', name: name.trim(), link: r.link });
      setCopied(null);
      setName('');
    }
  };
  const revoke = async (token: SocialToken) => {
    if (await ask({ title: t('social.revokeTitle', { name: token.name }), text: t('social.revokeText'), confirm: t('social.revoke') })) {
      await send(`revoke:${token.id}`, 'social/revoke', { id: token.id });
    }
  };
  const copy = async (link: string) => {
    try {
      await copyText(link);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  const switching = doing === 'on' || doing === 'retry';
  // Gone once revoked.
  const shown = made && state.tokens.some((token) => token.id === made.id) ? made : null;

  return (
    <Card className="gap-3 px-4 py-3.5">
      {title}
      <label className="flex items-center gap-2">
        <Checkbox checked={state.on} disabled={doing !== null} onCheckedChange={(checked) => void send('on', 'social/on', { on: checked === true })} />
        {t('social.on')}
        {switching && <Spinner className="text-muted-foreground" />}
      </label>
      <p className="text-muted-foreground">{t('social.agreed', { count: state.agreed })}</p>
      {state.error && (
        <ErrorNote
          {...failedAs(t, t('social.pushFailed'), state.error)}
          action={
            <Button size="sm" variant="outline" className="bg-card" busy={doing === 'retry'} disabled={doing !== null} onClick={() => void send('retry', 'social/on', { on: true })}>
              {t('error.retry')}
            </Button>
          }
        />
      )}
      {state.tokens.length > 0 && (
        <ul className="grid divide-y rounded-md border text-sm">
          {state.tokens.map((token) => (
            <li key={token.id} className="flex min-w-0 items-center gap-3 px-3 py-2">
              <span className="flex min-w-0 flex-1 flex-wrap justify-between gap-x-3">
                <span className="min-w-0 font-medium [overflow-wrap:anywhere]">{token.name}</span>
                <span className={cn('whitespace-nowrap', token.expired ? 'text-destructive' : 'text-muted-foreground')}>
                  {token.expired ? t('social.expired') : t('social.until', { day: f.date(token.expires) })}
                  {' · '}
                  {token.used ? t('social.used', { at: f.when(token.used) }) : t('social.unused')}
                </span>
              </span>
              <Tip label={t('social.revoke')}>
                <Button variant="ghost" size="icon-sm" aria-label={t('social.revoke')} busy={doing === `revoke:${token.id}`} disabled={doing !== null} onClick={() => void revoke(token)}>
                  <Trash2 aria-hidden />
                </Button>
              </Tip>
            </li>
          ))}
        </ul>
      )}
      {shown && (
        <div className="grid gap-2 rounded-md border bg-muted/40 px-3 py-2 text-sm">
          <p className="font-medium">{t('social.made', { name: shown.name })}</p>
          <div className="flex min-w-0 items-center gap-2">
            <code className="min-w-0 flex-1 font-mono text-xs [overflow-wrap:anywhere]">{shown.link}</code>
            <Tip label={t(copied ? 'passwords.copied' : 'passwords.copy')}>
              <Button variant="ghost" size="icon-sm" aria-label={t(copied ? 'passwords.copied' : 'passwords.copy')} onClick={() => void copy(shown.link)}>
                {copied ? <CircleCheck aria-hidden /> : <Copy aria-hidden />}
              </Button>
            </Tip>
          </div>
          {copied === false && <ErrorNote text={t('passwords.copyFailed')} />}
          {!state.on && <p className="text-muted-foreground">{t('social.whenOn')}</p>}
        </div>
      )}
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void create();
        }}
      >
        <Input aria-label={t('social.name')} placeholder={t('social.name')} required maxLength={40} value={name} onChange={(e) => setName(e.target.value)} className="w-44 min-w-0 flex-1" />
        <NativeSelect aria-label={t('social.length')} value={String(days)} onChange={(e) => setDays(Number(e.target.value))}>
          {DAYS.map((d) => (
            <NativeSelectOption key={d} value={d}>
              {t('social.days', { count: d })}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <Button type="submit" variant="outline" className="bg-card" busy={doing === 'create'} disabled={!name.trim() || doing !== null}>
          <Link2 aria-hidden />
          {t('social.create')}
        </Button>
      </form>
      {error && <ErrorNote {...error} />}
    </Card>
  );
}
