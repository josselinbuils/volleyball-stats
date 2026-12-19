import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { CircleCheck, CloudDownload, CloudUpload, DatabaseBackup, ExternalLink, Eye, FolderOpen, PlugZap, RotateCcw, ShieldCheck, Square, SquareCheck, Trash2, TriangleAlert } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Tip } from '@/components/Tip';
import { JobLine, type Told } from '@/components/JobLine';
import { ExportSite } from '@/components/ExportSite';
import { Masonry } from '@/components/Masonry';
import { NetlifyCard } from '@/components/NetlifyCard';
import { LateCauses } from '@/components/LateCauses';
import { SocialCard } from '@/components/SocialCard';
import { VideoPassword } from '@/components/VideoPassword';
import { HostChoice, type HostBody } from '@/components/Review/HostChoice';
import { call } from '@/lib/app';
import { explain, failedAs, type Explained } from '@/lib/errors';
import { useFormat } from '@/lib/format';
import type { PageChange } from '@/lib/hostedChanges';
import { ask } from '@/components/ask';
import { Spinner } from '@/components/ui/spinner';
import { Input } from '@/components/ui/input';
import { Checkbox } from '@/components/ui/checkbox';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { cn } from '@/lib/utils';
import { useRunning } from '@/hooks/useRunning';
import { openMatch } from '@/lib/openMatch';
import { reloadWhenFree } from '@/lib/reload';
import { useQuickTasks } from '@/lib/tasks';

/** The hosting server as server.py reads it. */
interface Server {
  address: string;
  folder: string;
  key: string;
  url: string;
}

/** A match online: its page's address, and when it last went up (`day` when not today), whether it changed since and what;
 * or `new`, ready to go online, `chosen` once its first upload's choice (with the video or not) is made. */
interface SiteMatch {
  name: string;
  date: string | null;
  title: string | null;
  teams: (string | null)[] | null;
  url: string | null;
  at: string | null;
  day: string | null;
  behind: boolean;
  changes: PageChange[] | null;
  video: boolean;
  new: boolean;
  chosen: boolean;
}

interface ServerState {
  server: Server | null;
  matches: SiteMatch[];
  auto: boolean;
  /** How this machine's last copy and check went. */
  last: { at: string | null; error: string | null; verified: string | null; problems: string[] };
  hosting: Told | null;
  backup: Told | null;
  verify: Told | null;
  pull: Told | null;
  /** The matches the last backup left to the owner: changed here and on `machine`. */
  conflicts: (Named & { machine: string })[];
  /** The code all pages online share (`hosted.site_code`): late when the app's changed since; null with no match online. */
  code: { behind: boolean; change: PageChange } | null;
  /** Whether the app offers the free Netlify site (its client id set). */
  netlify: boolean;
}

type Named = Pick<SiteMatch, 'name' | 'title' | 'teams'>;

// The pages' code in the matches picked: any match's upload takes it too.
const CODE = ':code';

// What sits beside the matches, restored as one.
const SHARED = 'shared';

interface Copies {
  /** GB free on the server, and bytes the backups use. */
  free: number;
  used: number;
  /** How many copies the server keeps, besides each match's newest. */
  keep: number;
  /** Newest first: its last save's time when known, its own size (what removing it frees) and the matches it holds the newest copy of. */
  days: { day: string; saved: string | null; matches: string[]; size: number; newest: string[] }[];
}

const EMPTY: Server = { address: '', folder: '', key: '', url: '' };
const FIELDS = [
  { key: 'address', placeholder: 'root@192.0.2.1' },
  { key: 'folder', placeholder: '/var/www/volleyball/' },
  { key: 'key', placeholder: '~/.ssh/id_ed25519' },
  { key: 'url', placeholder: 'https://' },
] as const;
const BUSY_MS = 3000;
// How to set up a server for the tab.
const GUIDE = 'https://github.com/josselinbuils/volleyball-stats/blob/main/docs/hosting.md#your-own-server';

/** A match the upload can take: late online, or not online yet. */
const due = (m: SiteMatch) => m.behind || m.new;

function Loading({ text }: { text: string }) {
  return (
    <p role="status" className="flex items-center gap-2 text-muted-foreground">
      <Spinner />
      {text}
    </p>
  );
}

/** A line of the backups' state: fine (muted, a check) or wrong (red, a warning), with what it adds below. */
function Status({ ok, alert = !ok, children }: { ok: boolean; alert?: boolean; children: ReactNode }) {
  const Icon = ok ? CircleCheck : TriangleAlert;
  return (
    <div role={alert ? 'alert' : undefined} className={cn('flex gap-2 [overflow-wrap:anywhere]', ok ? 'text-muted-foreground' : 'text-destructive')}>
      <Icon aria-hidden className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

/** The "Site" tab of the review's list: the hosting server, the matches online, the videos' password and links, the export and the
 * backups. */
export function SiteTab() {
  const { t, i18n } = useTranslation();
  const f = useFormat();
  const [state, setState] = useState<ServerState | null>(null);
  // Whether this page runs on the app's computer, which alone sees the videos' password.
  const [form, setForm] = useState<Server>(EMPTY);
  const [note, setNote] = useState<{ ok: true; text: string } | { ok: false; error: Explained } | null>(null);
  // The server's state unread: the tab says so, with a retry.
  const [unread, setUnread] = useState(false);
  // What failed to start in the hosting's card and in the backups'.
  const [hostError, setHostError] = useState<Explained | null>(null);
  const [backupError, setBackupError] = useState<Explained | null>(null);
  const [openError, setOpenError] = useState<{ name: string; error: Explained } | null>(null);
  // Nothing newer on the server: "Tout récupérer" says so.
  const [nothingNewer, setNothingNewer] = useState(false);
  const [copies, setCopies] = useState<Copies | null | 'failed'>(null);
  const [listing, setListing] = useState(false);
  const [keep, setKeep] = useState('');
  // A removal waiting for its confirmation: one copy, or those a new count removes.
  const [confirm, setConfirm] = useState<{ day: string } | { keep: number; removes: string[] } | null>(null);
  const [copiesError, setCopiesError] = useState(false);
  // A copy to restore from, and what of it.
  const [restoring, setRestoring] = useState<{ day: string; matches: string[]; what: string } | null>(null);
  // Done, or why not.
  const [restored, setRestored] = useState<true | Explained | null>(null);
  // The matches to put online, late or new ones only: at first the newest.
  const [picked, setPicked] = useState<Set<string> | null>(null);
  // The first upload's choice asked for the new matches picked.
  const [choosing, setChoosing] = useState(false);
  // The action running: saving, testing, starting a job, switching the automatic copies, a count or a copy removed.
  const [doing, run] = useRunning();
  // Each state applied only when newer than the one shown: a slow poll's answer, sent before an action, comes after its own.
  const sent = useRef(0);
  const shown = useRef(0);
  const newer = useCallback(() => {
    const id = ++sent.current;
    return (r: ServerState) => {
      if (id >= shown.current) {
        shown.current = id;
        setState(r);
      }
    };
  }, []);
  const refresh = useCallback(async () => {
    const show = newer();
    const r = await call<ServerState>('server');
    if (r.ok) {
      show(r);
      const newest = r.matches.find(due)?.name ?? (r.code?.behind ? CODE : null);
      setPicked((p) => p ?? new Set(newest ? [newest] : []));
    }
    return r;
  }, [newer]);
  // `asked`: the request already sent, the tab's first one.
  const listCopies = useCallback(async (asked?: ReturnType<typeof call<Copies>>) => {
    setListing(true);
    const r = await (asked ?? call<Copies>('server/copies'));
    setListing(false);
    setCopies(r.ok ? r : 'failed');
    if (r.ok) {
      setKeep(String(r.keep));
    }
  }, []);
  const load = useCallback(() => {
    setUnread(false);
    // The backups asked at once, not after the state: each takes seconds.
    const asked = call<Copies>('server/copies');
    void refresh().then((r) => {
      if (r.ok) {
        setForm(r.server ?? EMPTY);
        if (r.server) {
          void listCopies(asked);
        }
      } else {
        setUnread(true);
      }
    });
  }, [refresh, listCopies]);
  useEffect(load, [load]);
  // The list's timer starts the automatic backup, often over in seconds: the tasks' quick poll shows it (the tab's state
  // takes seconds to read).
  const autoTask = useQuickTasks().find((task) => task.id === 'backup' && task.auto && task.running);
  const backupJob: Told | null = autoTask ? { ...autoTask, kind: 'backup', progress: autoTask.fraction, failed: undefined, started: 0 } : (state?.backup ?? null);
  const backupRunning = !!backupJob?.running;
  const autoRunning = backupRunning && !!backupJob?.auto;
  const pulling = !!state?.pull?.running;
  const running = !!(state?.hosting?.running || state?.backup?.running || state?.verify?.running || pulling);
  useEffect(() => {
    if (!running) {
      return;
    }
    const timer = window.setInterval(() => void refresh(), BUSY_MS);
    return () => window.clearInterval(timer);
  }, [running, refresh]);
  // A backup that ends adds its copy to the list; an automatic one, seen through the tasks, its time to the tab.
  const backingUp = useRef<'auto' | 'manual' | null>(null);
  useEffect(() => {
    if (backingUp.current && !backupRunning) {
      void listCopies();
      if (backingUp.current === 'auto') {
        void refresh();
      }
    }
    backingUp.current = backupRunning ? (autoRunning ? 'auto' : 'manual') : null;
  }, [backupRunning, autoRunning, listCopies, refresh]);
  // The matches brought show in the list, which the page carries: it loads again once they came.
  const wasPulling = useRef(false);
  useEffect(() => {
    if (wasPulling.current && !pulling && !state?.pull?.failed) {
      reloadWhenFree();
    }
    wasPulling.current = pulling;
  }, [pulling, state?.pull?.failed]);

  const save = (event: FormEvent) => {
    event.preventDefault();
    void run('save', async () => {
      const show = newer();
      const r = await call<ServerState>('server', form);
      if (r.ok) {
        show(r);
        setForm(r.server ?? EMPTY);
      }
      setNote(
        r.ok
          ? { ok: true, text: t('server.saved') }
          : { ok: false, error: r.error === 'network' ? explain(t, r.error) : { text: t(r.error === 'key' ? 'server.noKey' : 'server.invalid'), detail: null, log: false } },
      );
    });
  };
  const test = () =>
    run('test', async () => {
      setNote(null);
      const r = await call('server/test', {});
      setNote(
        r.ok
          ? { ok: true, text: t('server.reached') }
          : { ok: false, error: r.error?.startsWith('missing:') ? { text: t('server.missing'), detail: null, log: false } : explain(t, r.error, 'server.unreached') },
      );
    });
  const setAuto = (on: boolean) =>
    run('auto', async () => {
      const show = newer();
      const r = await call<ServerState>('server/auto', { on });
      if (r.ok) {
        show(r);
      }
      setBackupError(r.ok ? null : explain(t, r.error));
    });
  const remove = (body: { day: string } | { keep: number; apply: true }) => {
    setConfirm(null);
    return run('day' in body ? `delete:${body.day}` : 'keep', async () => {
      const r = await call('day' in body ? 'server/delete' : 'server/keep', body);
      setCopiesError(!r.ok);
      await listCopies();
    });
  };
  const applyKeep = async () => {
    const count = Number(keep);
    const r = await run('keep', () => call<{ removes: string[] }>('server/keep', { keep: count, apply: false }));
    if (!r.ok) {
      setCopiesError(true);
    } else if (r.removes.length) {
      setConfirm({ keep: count, removes: r.removes });
    } else {
      void remove({ keep: count, apply: true });
    }
  };
  // The match opened in the review, which asks which copy to keep; its loader stays until the page goes.
  const choose = (name: string) => {
    setOpenError(null);
    return run(`open:${name}`, async () => {
      try {
        await openMatch(name);
      } catch (e) {
        setOpenError({ name, error: explain(t, (e as Error).message, 'matches.openFailed') });
        return;
      }
      await new Promise<never>(() => {});
    });
  };
  const start = (key: 'host' | 'backup' | 'verify', choice?: HostBody) =>
    run(key, async () => {
      // A first upload's films are made in the page's language.
      const body = key !== 'host' ? {} : chosen.length ? { matches: chosen, ...choice, lang: i18n.language } : { code: true };
      const show = newer();
      const r = await call<ServerState>(`server/${key}`, body);
      if (r.ok) {
        show(r);
      }
      (key === 'host' ? setHostError : setBackupError)(r.ok ? null : explain(t, r.error));
    });
  // Every match newer on the server brought; those changed here replaced once confirmed, their copy from here set aside.
  const pullAll = () =>
    run('pull', async () => {
      setNothingNewer(false);
      let r = await call<ServerState & { due: number; changed: Named[] }>('server/pull', {});
      if (r.ok && r.changed.length) {
        const names = r.changed.map(nameOf).join(', ');
        if (!(await ask({ title: t('server.replace', { count: r.changed.length }), text: t('server.replaceText', { count: r.changed.length, names }), confirm: t('server.replaceConfirm') }))) {
          return;
        }
        const show = newer();
        r = await call<ServerState & { due: number; changed: Named[] }>('server/pull', { apply: true });
        if (r.ok) {
          show(r);
        }
      }
      if (r.ok) {
        setNothingNewer(!r.due);
      }
      setBackupError(r.ok ? null : explain(t, r.error));
    });
  const restore = (body: { day: string; what: string }) => {
    setRestoring(null);
    return run(`restore:${body.day}`, async () => {
      const r = await call('server/restore', { copy: body.day, what: body.what });
      setRestored(r.ok ? true : explain(t, r.error));
      await refresh();
    });
  };
  // A copy is named by its last save, else by its day, and its hour since copies are hourly.
  const copyName = (day: string) => {
    const saved = copies && copies !== 'failed' ? copies.days.find((d) => d.day === day)?.saved : null;
    return saved ? f.when(saved) : day.includes('T') ? f.when(`${day}:00`) : f.date(day);
  };
  const saved = state?.server;
  const late = state?.matches.filter(due).map((m) => m.name) ?? [];
  const chosen = late.filter((name) => picked?.has(name));
  // The code goes with any match; alone when picked alone.
  const codeDue = !!state?.code?.behind;
  const codeAlone = codeDue && !chosen.length && !!picked?.has(CODE);
  const pickable = [...late, ...(codeDue ? [CODE] : [])];
  const allPicked = pickable.every((name) => (name === CODE ? codeAlone || chosen.length > 0 : chosen.includes(name)));
  const fresh = state?.matches.filter((m) => m.new && picked?.has(m.name)) ?? [];
  // The new matches picked without their first upload's choice ask it first.
  const host = () => (fresh.some((m) => !m.chosen) ? setChoosing(true) : void start('host'));
  const hosting = doing === 'host' || !!state?.hosting?.running;
  // A job on the server (a copy, its check, a pull, an upload) or an action here: another waits.
  const serverBusy = running || doing !== null;
  // What an update ready to go waits for, said under its button.
  const waitsFor = !saved || hosting || !(chosen.length || codeAlone) ? null : state?.backup?.running ? 'backup' : state?.verify?.running ? 'verify' : pulling ? 'pull' : null;
  const pick = (name: string, on: boolean) =>
    setPicked((p) => {
      const next = new Set(p);
      if (on) {
        next.add(name);
      } else {
        next.delete(name);
      }
      return next;
    });
  const changed = FIELDS.some(({ key }) => form[key].trim() !== (saved?.[key] ?? ''));
  const nameOf = (m: Named) => m.title ?? (m.teams ? t('matchTitle', { one: m.teams[0] ?? t('team', { n: 1 }), two: m.teams[1] ?? t('team', { n: 2 }) }) : m.name);
  if (!state) {
    return unread ? (
      <ErrorNote
        text={t('error.loadFailed')}
        log
        className="px-1"
        action={
          <Button size="sm" variant="outline" className="bg-card" onClick={load}>
            {t('error.retry')}
          </Button>
        }
      />
    ) : (
      <Loading text={t('server.loading')} />
    );
  }

  return (
    <div>
      {/* The cards packed in two columns from lg; on a phone one list, the backups last. */}
      <Masonry className="gap-3">
        {/* Without a server of one's own, the free site first. */}
        {!saved && state.netlify && <NetlifyCard />}
        <Card className="gap-3 px-4 py-3.5">
          <h2 className="text-lg font-semibold">{t('server.connection')}</h2>
          <p className="text-muted-foreground">
            {t('server.need')}{' '}
            <a href={GUIDE} target="_blank" rel="noreferrer" className="font-medium text-foreground underline-offset-4 hover:underline">
              {t('server.guide')}
              <ExternalLink aria-hidden className="ml-1 inline size-3.5 align-[-2px] text-muted-foreground" />
            </a>
          </p>
          <form onSubmit={save} className="grid gap-3">
            {FIELDS.map(({ key, placeholder }) => (
              <label key={key} className="grid gap-1 font-medium">
                {t(`server.${key}`)}
                <Input required={key !== 'url'} value={form[key]} placeholder={placeholder} onChange={(e) => setForm((s) => ({ ...s, [key]: e.target.value }))} />
              </label>
            ))}
            <div className="flex flex-wrap gap-2">
              <Button type="submit" busy={doing === 'save'} disabled={!changed || doing !== null}>
                {t('server.save')}
              </Button>
              <Button type="button" variant="outline" className="bg-card" busy={doing === 'test'} disabled={!saved || changed || doing !== null} onClick={() => void test()}>
                <PlugZap aria-hidden />
                {t('server.test')}
              </Button>
            </div>
            {note?.ok && (
              <p role="status" className="text-muted-foreground">
                {note.text}
              </p>
            )}
            {note && !note.ok && <ErrorNote {...note.error} />}
          </form>
        </Card>
        <Card className="gap-3 px-4 py-3.5">
          <h2 className="text-lg font-semibold">{t('server.online')}</h2>
          {state.matches.length ? (
            <ul className="grid max-h-80 auto-rows-max divide-y overflow-y-auto overscroll-contain rounded-md border text-sm">
              {state.code && (
                <li className="flex min-w-0 items-center gap-3 px-3 py-2">
                  <Checkbox
                    aria-label={t('server.code')}
                    checked={codeDue && (codeAlone || chosen.length > 0)}
                    disabled={hosting || !codeDue || chosen.length > 0}
                    onCheckedChange={(checked) => pick(CODE, checked === true)}
                  />
                  <span className="min-w-0 flex-1 font-medium [overflow-wrap:anywhere]">{t('server.code')}</span>
                  <Tip label={codeDue ? <LateCauses changes={[state.code.change]} /> : undefined}>
                    <span className={cn('inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap', !codeDue && 'text-muted-foreground')}>
                      {codeDue ? <span aria-hidden className="size-2 rounded-full bg-primary" /> : <CircleCheck aria-hidden className="size-4" />}
                      {t(codeDue ? 'server.late' : 'server.upToDate')}
                    </span>
                  </Tip>
                </li>
              )}
              {state.matches.map((m) => {
                const name = nameOf(m);
                return (
                  <li key={m.name} className="flex min-w-0 items-center gap-3 px-3 py-2">
                    <Checkbox aria-label={name} checked={due(m) && !!picked?.has(m.name)} disabled={hosting || !due(m)} onCheckedChange={(checked) => pick(m.name, checked === true)} />
                    {/* The date goes under the match when the row is narrow. */}
                    <span className="flex min-w-0 flex-1 flex-wrap justify-between gap-x-3">
                      {m.url ? (
                        <a href={m.url} target="_blank" rel="noreferrer" className="min-w-0 font-medium [overflow-wrap:anywhere] hover:underline">
                          {name}
                          <ExternalLink aria-hidden className="ml-1.5 inline size-3.5 align-[-2px] text-muted-foreground" />
                        </a>
                      ) : (
                        <span className="min-w-0 font-medium [overflow-wrap:anywhere]">{name}</span>
                      )}
                      {m.date && <span className="whitespace-nowrap text-muted-foreground">{f.date(m.date)}</span>}
                    </span>
                    <Tip
                      label={
                        m.at || m.changes?.length ? (
                          <div className="grid gap-1">
                            {m.at && <p className="m-0">{m.day ? t('review.hostedDay', { day: f.date(m.day), at: m.at }) : t('review.hosted', { at: m.at })}</p>}
                            {m.behind && <LateCauses changes={m.changes} />}
                          </div>
                        ) : undefined
                      }
                    >
                      <span className={cn('inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap', !due(m) && 'text-muted-foreground')}>
                        {due(m) ? <span aria-hidden className="size-2 rounded-full bg-primary" /> : <CircleCheck aria-hidden className="size-4" />}
                        {t(m.new ? 'server.notOnline' : m.behind ? 'server.late' : 'server.upToDate')}
                      </span>
                    </Tip>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="text-muted-foreground">{t('server.noneOnline')}</p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button busy={hosting} disabled={!saved || !(chosen.length || codeAlone) || serverBusy} onClick={host}>
              <CloudUpload aria-hidden />
              {(chosen.length || codeAlone) && allPicked ? t(fresh.length ? 'server.putAllOnline' : 'server.hostAll') : t(fresh.length ? 'server.putOnline' : 'server.host', { count: chosen.length })}
            </Button>
            {pickable.length > 1 && (
              <Button variant="outline" className="bg-card" disabled={hosting} onClick={() => setPicked(new Set(allPicked ? [] : pickable))}>
                {allPicked ? <Square aria-hidden /> : <SquareCheck aria-hidden />}
                {t(allPicked ? 'server.pickNone' : 'server.pickAll')}
              </Button>
            )}
            {/* The site with the code as it is here, its data as online (`preview.py`). */}
            {state.code && (
              <Button variant="outline" className="bg-card" asChild>
                <a href="/preview/" target="_blank" rel="noreferrer">
                  <Eye aria-hidden />
                  {t('server.preview')}
                </a>
              </Button>
            )}
            {saved?.url && (
              <Button variant="outline" className="bg-card" asChild>
                <a href={saved.url} target="_blank" rel="noreferrer">
                  <ExternalLink aria-hidden />
                  {t('server.openOnline')}
                </a>
              </Button>
            )}
          </div>
          {waitsFor && <p className="text-muted-foreground">{t(`server.waits.${waitsFor}`)}</p>}
          {hostError && <ErrorNote {...hostError} />}
          <JobLine job={state.hosting} running={t('server.hosting')} />
        </Card>
        <Card className="gap-3 px-4 py-3.5">
          <h2 className="text-lg font-semibold">{t('passwords.title')}</h2>
          <VideoPassword
            matches={state.matches.flatMap((m) => (m.video && m.url ? [{ name: m.name, label: nameOf(m), url: m.url }] : []))}
            list={saved?.url || null}
            busy={hosting}
            onState={(next) => newer()(next as ServerState)}
          />
        </Card>
        <Card className="gap-3 px-4 py-3.5">
          <h2 className="text-lg font-semibold">{t('export.title')}</h2>
          <ExportSite />
        </Card>
        {saved?.url && <SocialCard />}
        {saved && state.netlify && <NetlifyCard />}
        <Card className="gap-3 px-4 py-3.5">
          <h2 className="text-lg font-semibold">{t('server.backups')}</h2>
          <label className="flex items-center gap-2">
            <Checkbox checked={!!state.auto} disabled={!saved || doing !== null} onCheckedChange={(checked) => void setAuto(checked === true)} />
            {t('server.auto')}
          </label>
          <div className="grid gap-1">
            {state.last.error ? (
              <Status ok={false} alert={false}>
                <ErrorNote {...failedAs(t, t('server.lastFailed'), state.last.error)} />
              </Status>
            ) : (
              <Status ok={!!state.last.at}>{state.last.at ? t('server.lastAt', { at: f.when(state.last.at) }) : t('server.never')}</Status>
            )}
            {state.conflicts.map((c) => (
              <Status key={c.name} ok={false}>
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <p className="min-w-0">{t('server.conflict', { name: nameOf(c), machine: c.machine })}</p>
                  <Button size="sm" variant="outline" className="ml-auto bg-card text-foreground" busy={doing === `open:${c.name}`} disabled={doing !== null} onClick={() => void choose(c.name)}>
                    <FolderOpen aria-hidden />
                    {t('server.choose')}
                  </Button>
                </div>
                {openError?.name === c.name && <ErrorNote {...openError.error} />}
              </Status>
            ))}
            {!state.verify?.running && state.last.verified && (
              <Status ok={!state.last.problems.length}>
                <p>{state.last.problems.length ? t('server.differ', { at: f.when(state.last.verified) }) : t('server.same', { at: f.when(state.last.verified) })}</p>
                {state.last.problems.length > 0 && (
                  <ul className="list-disc pl-5 text-sm">
                    {state.last.problems.map((p) => (
                      <li key={p}>{p}</li>
                    ))}
                  </ul>
                )}
              </Status>
            )}
            {restored === true && <Status ok>{t('server.restored')}</Status>}
            {restored && restored !== true && <ErrorNote {...restored} />}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" className="bg-card" busy={doing === 'backup' || (backupRunning && !autoRunning)} disabled={!saved || serverBusy} onClick={() => void start('backup')}>
              <DatabaseBackup aria-hidden />
              {t('server.backUp')}
            </Button>
            <Button variant="outline" className="bg-card" busy={doing === 'verify' || !!state.verify?.running} disabled={!saved || serverBusy} onClick={() => void start('verify')}>
              <ShieldCheck aria-hidden />
              {t('server.verify')}
            </Button>
            <Button
              variant="outline"
              className="bg-card"
              busy={doing === 'pull' || pulling}
              disabled={!saved || backupRunning || pulling || !!state.hosting?.running || doing !== null}
              onClick={() => void pullAll()}
            >
              <CloudDownload aria-hidden />
              {t('server.pullAll')}
            </Button>
          </div>
          {nothingNewer && <p className="text-muted-foreground">{t('server.nothingNewer')}</p>}
          {backupError && <ErrorNote {...backupError} />}
          <JobLine job={backupJob} running={t('server.backingUp')} lead={autoRunning ? t('server.auto') : undefined} quiet />
          {state.verify?.running && <JobLine job={state.verify} running={t('server.verifying')} />}
          <JobLine job={state.pull} running={t('server.pulling')} quiet />
          {listing && !(copies && copies !== 'failed') && <Loading text={t('server.listing')} />}
          {copies === 'failed' && !listing && (
            <ErrorNote
              text={t('server.copiesFailed')}
              log
              action={
                <Button size="sm" variant="outline" className="bg-card" onClick={() => void listCopies()}>
                  {t('error.retry')}
                </Button>
              }
            />
          )}
          {copiesError && <ErrorNote />}
          {copies && copies !== 'failed' && (
            <div className="grid gap-2">
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                {t('server.room', { used: f.size(copies.used), free: f.size(copies.free * 1024 ** 3) })}
                {listing && <Spinner aria-label={t('server.listing')} className="size-3.5" />}
              </p>
              <ol className="grid max-h-80 auto-rows-max divide-y overflow-y-auto overscroll-contain rounded-md border text-sm tabular-nums">
                {copies.days.map(({ day, matches, size, newest }) => (
                  <li key={day} className="flex items-center gap-3 py-1 pr-1 pl-3">
                    {/* The count goes under the day when the row is narrow. */}
                    <span className="flex min-w-0 flex-1 flex-wrap justify-between gap-x-3">
                      <span className="whitespace-nowrap">{copyName(day)}</span>
                      <span className="whitespace-nowrap text-muted-foreground">{t('server.matchesN', { count: matches.length })}</span>
                    </span>
                    <Tip label={t('server.sizeTip')}>
                      <span className="w-16 text-right">{f.size(size)}</span>
                    </Tip>
                    <div className="flex">
                      <Tip label={t('server.restore')}>
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          aria-label={t('server.restore')}
                          busy={doing === `restore:${day}`}
                          disabled={!!doing}
                          onClick={() => setRestoring({ day, matches, what: matches[0] ?? SHARED })}
                        >
                          <RotateCcw aria-hidden />
                        </Button>
                      </Tip>
                      <Tip label={newest.length ? t('server.newest') : t('server.delete')}>
                        {/* A disabled button gets no pointer events: the tip sits on its wrapper. */}
                        <span>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label={t('server.delete')}
                            busy={doing === `delete:${day}`}
                            disabled={newest.length > 0 || doing !== null}
                            onClick={() => setConfirm({ day })}
                          >
                            <Trash2 aria-hidden />
                          </Button>
                        </span>
                      </Tip>
                    </div>
                  </li>
                ))}
              </ol>
              <form
                className="flex flex-wrap items-center gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  void applyKeep();
                }}
              >
                <label htmlFor="server-keep">{t('server.keep')}</label>
                <Input id="server-keep" type="number" min={1} max={365} required value={keep} onChange={(e) => setKeep(e.target.value)} className="w-20 tabular-nums" />
                <Button type="submit" size="sm" variant="outline" className="bg-card" busy={doing === 'keep'} disabled={Number(keep) === copies.keep || doing !== null}>
                  {t('server.apply')}
                </Button>
              </form>
            </div>
          )}
        </Card>
      </Masonry>
      {choosing && (
        <HostChoice
          onCancel={() => setChoosing(false)}
          onChoose={(choice) => {
            setChoosing(false);
            void start('host', choice);
          }}
        />
      )}
      {restoring && (
        <Dialog open onOpenChange={(open) => !open && setRestoring(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>{t('server.restoreTitle', { date: copyName(restoring.day) })}</DialogTitle>
              <DialogDescription>{t('server.restoreText')}</DialogDescription>
            </DialogHeader>
            <RadioGroup aria-label={t('server.restoreText')} value={restoring.what} onValueChange={(what) => setRestoring({ ...restoring, what })}>
              {[...restoring.matches, SHARED].map((what) => (
                <label key={what} className="flex items-center gap-2 [overflow-wrap:anywhere]">
                  <RadioGroupItem value={what} />
                  {what === SHARED ? t('server.shared') : what}
                </label>
              ))}
            </RadioGroup>
            <DialogFooter>
              <Button variant="outline" onClick={() => setRestoring(null)}>
                {t('app.cancel')}
              </Button>
              <Button onClick={() => void restore(restoring)}>
                <RotateCcw aria-hidden />
                {t('server.restore')}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
      {confirm && (
        <Dialog open onOpenChange={(open) => !open && setConfirm(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>{'day' in confirm ? t('server.deleteTitle', { date: copyName(confirm.day) }) : t('server.keepTitle', { count: confirm.removes.length })}</DialogTitle>
              <DialogDescription>{t('server.deleteText')}</DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button variant="outline" onClick={() => setConfirm(null)}>
                {t('app.cancel')}
              </Button>
              <Button variant="destructive" onClick={() => void remove('day' in confirm ? { day: confirm.day } : { keep: confirm.keep, apply: true })}>
                {t('app.delete')}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}
