import { useRef, useState } from 'react';
import { AlertTriangle, Scissors, Split, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { refusal, type Explained } from '@/lib/errors';
import { Button } from '@/components/ui/button';
import { reloading, useRunning } from '@/hooks/useRunning';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { ClipVideo } from '@/components/Review/ClipVideo';
import { post, type Conflict, type Linking, type Named } from '@/lib/review';
import { PlayerSelect } from '@/components/Review/PlayerSelect';
import type { NameOf } from '@/components/Review/helpers/players';
import { clock } from '@/lib/format';
import { Tip } from '@/components/Tip';
import { Spinner } from '@/components/ui/spinner';

/** The players holding two names after the last apply, to split (`onSplit`), each with the answers
 * joining them: a piece to cut where the person changes, or answers to forget. Each action reloads
 * the page. */
export function Conflicts({
  conflicts,
  width,
  height,
  players,
  nameOf,
  onSplit,
}: {
  conflicts: Conflict[];
  width: number;
  height: number;
  players: Named[];
  nameOf: NameOf;
  onSplit: (conflict: Conflict) => Promise<void>;
}) {
  const { t, i18n } = useTranslation();
  const [splitting, run] = useRunning();
  const list = new Intl.ListFormat(i18n.language, { type: 'conjunction' });
  return conflicts.map((c) => (
    <Card key={`${c.team}:${c.identity}`} className="border-destructive">
      <CardHeader>
        <CardTitle>
          <h2 className="flex items-center gap-2 text-lg font-semibold">
            <AlertTriangle aria-hidden className="size-5 text-destructive" />
            {t('review.conflict', { names: list.format(c.names) })}
          </h2>
        </CardTitle>
        {c.answers.length > 0 && <CardDescription>{t('review.conflictNote')}</CardDescription>}
        <Button
          variant="outline"
          className="justify-self-start bg-card"
          busy={splitting === `${c.team}:${c.identity}`}
          disabled={splitting !== null}
          onClick={() => void run(`${c.team}:${c.identity}`, () => onSplit(c))}
        >
          <Split aria-hidden />
          {t('review.split')}
        </Button>
      </CardHeader>
      {(c.answers.length > 0 || c.pinned.length > 0) && (
        <CardContent className="grid gap-6">
          {c.answers.map((a) => (
            <Linked key={a.id} answer={a} width={width} height={height} />
          ))}
          {c.pinned.length > 0 && <Pinned conflict={c} players={players} nameOf={nameOf} />}
        </CardContent>
      )}
    </Card>
  ));
}

function Linked({ answer, width, height }: { answer: Linking; width: number; height: number }) {
  const { t } = useTranslation();
  const time = useRef(0);
  const [seek, setSeek] = useState<{ time: number; n: number }>();
  const [failed, setFailed] = useState<Explained | null>(null);
  // The action sent, its button showing a loader until the page reloads: a cut where it cuts, or forgetting the answer.
  const [doing, run] = useRunning();
  const act = (path: 'cut' | 'forget', at?: number) =>
    run(path === 'cut' && at !== undefined ? `cut:${at}` : path, async () => {
      try {
        await post(path, { id: answer.id, ...(path === 'cut' ? { at: at ?? time.current } : {}) });
        await reloading();
      } catch (thrown) {
        setFailed(refusal(t, thrown));
      }
    });
  const someone = (name: string | null) => name ?? t('review.someoneElse');

  if (answer.kind === 'odd') {
    return (
      <div className="grid gap-2">
        <p className="m-0 text-sm font-medium">{t('review.claimMarks')}</p>
        <div className="flex gap-1.5 overflow-x-auto p-1">
          {answer.crops.map((src, k) => (
            <figure key={src} className="m-0 grid shrink-0 justify-items-center gap-0.5 text-xs">
              <img src={src} alt="" loading="lazy" className="h-32 max-w-none rounded-md bg-muted" />
              <figcaption className="font-medium">= {someone(answer.claims[k])}</figcaption>
            </figure>
          ))}
        </div>
        <Button variant="outline" className="justify-self-start bg-card" busy={doing === 'forget'} disabled={!!doing} onClick={() => void act('forget')}>
          <Trash2 aria-hidden />
          {t('review.forgetMarks')}
        </Button>
        {failed && <ErrorNote className="text-sm" {...failed} />}
      </div>
    );
  }
  return (
    <div className="grid gap-3">
      <p className="m-0 text-sm font-medium">
        {answer.kind === 'split'
          ? t('review.claimSplit', { from: clock(answer.clip.start), to: clock(answer.clip.end) })
          : t('review.claimPiece', { from: clock(answer.clip.start), to: clock(answer.clip.end), name: someone(answer.claim) })}
      </p>
      <p className="m-0 text-sm text-muted-foreground">{t('review.diagnose')}</p>
      <div className="flex items-end gap-0.5 overflow-x-auto p-1">
        {answer.strip.map((m, k) => (
          <div key={m.time} className="flex shrink-0 items-end gap-0.5">
            {k > 0 && (
              <Tip label={t('review.cutBetween', { a: clock(answer.strip[k - 1].time), b: clock(m.time) })}>
                <Button
                  variant="ghost"
                  size="icon"
                  className="mb-6 size-7"
                  aria-label={t('review.cutBetween', { a: clock(answer.strip[k - 1].time), b: clock(m.time) })}
                  busy={doing === `cut:${(answer.strip[k - 1].time + m.time) / 2}`}
                  disabled={!!doing}
                  onClick={() => void act('cut', (answer.strip[k - 1].time + m.time) / 2)}
                >
                  <Scissors aria-hidden />
                </Button>
              </Tip>
            )}
            <button
              type="button"
              onClick={() => setSeek((s) => ({ time: m.time, n: (s?.n ?? 0) + 1 }))}
              className="grid justify-items-center gap-0.5 rounded-md p-0.5 text-xs outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <img src={m.crop} alt="" loading="lazy" className="h-32 max-w-none rounded bg-muted" />
              <span className="tabular-nums">{clock(m.time)}</span>
            </button>
          </div>
        ))}
      </div>
      {answer.moments.length > 0 && (
        <div className="grid gap-1.5">
          <p className="m-0 text-sm text-muted-foreground">{t('review.moments')}</p>
          <div className="flex flex-wrap gap-1.5">
            {answer.moments.map((m) => (
              <button
                key={m.time}
                type="button"
                onClick={() => setSeek((s) => ({ time: m.time, n: (s?.n ?? 0) + 1 }))}
                className="grid justify-items-center gap-0.5 rounded-md border bg-card p-1 text-xs outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <img src={m.crop} alt="" loading="lazy" className="h-24 max-w-none rounded bg-muted" />
                <span className="tabular-nums">{clock(m.time)}</span>
                <span className="font-medium">= {someone(m.name)}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="grid items-start gap-3 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <ClipVideo clip={answer.clip} width={width} height={height} timeRef={time} seek={seek} />
        <div className="grid content-start gap-2">
          <Button variant="outline" className="justify-start bg-card" busy={doing === 'cut'} disabled={!!doing} onClick={() => void act('cut')}>
            <Scissors aria-hidden />
            {t('review.cut')}
          </Button>
          {answer.kind === 'piece' && (
            <Button variant="outline" className="justify-start bg-card" busy={doing === 'forget'} disabled={!!doing} onClick={() => void act('forget')}>
              <Trash2 aria-hidden />
              {t('review.forget')}
            </Button>
          )}
          {failed && <ErrorNote className="text-sm" {...failed} />}
        </div>
      </div>
    </div>
  );
}

/** Every question answer pinning a piece on one of the conflict's names, each correctable: the
 * player picked is pinned where their name was given. */
function Pinned({ conflict, players, nameOf }: { conflict: Conflict; players: Named[]; nameOf: NameOf }) {
  const { t, i18n } = useTranslation();
  const [failed, setFailed] = useState<Explained | null>(null);
  // The picture being moved shows a loader, the others' fields waiting; the page reloads once it is.
  const [doing, run] = useRunning();
  const repin = (id: string, who: string) =>
    run(id, async () => {
      setFailed(null);
      try {
        if (!(await post('repin', { id, who })).cancelled) {
          await reloading();
        }
      } catch (thrown) {
        setFailed(refusal(t, thrown));
      }
    });
  return (
    <section className="grid gap-2">
      <h3 className="m-0 text-base font-semibold">{t('review.pinned', { names: new Intl.ListFormat(i18n.language, { type: 'conjunction' }).format(conflict.names) })}</h3>
      <p className="m-0 text-sm text-muted-foreground">{t('review.pinnedNote')}</p>
      <div className="flex flex-wrap gap-2">
        {conflict.pinned.map((a) => (
          <figure key={a.id} className="m-0 grid w-36 content-start gap-1 text-xs">
            <img src={a.crop} alt="" loading="lazy" className="h-40 max-w-none justify-self-center rounded-md bg-muted" />
            <figcaption className="flex items-center justify-center gap-1">
              {doing === a.id && <Spinner className="size-3.5" />}
              <span className="tabular-nums">{clock(a.time)}</span> · <span className="font-medium">= {a.claim}</span>
            </figcaption>
            <fieldset disabled={doing !== null} aria-busy={doing === a.id || undefined} className="contents">
              <PlayerSelect players={players} nameOf={nameOf} value="" empty={t('review.repin')} label={t('review.repin')} className="w-full" onChange={(who) => who && void repin(a.id, who)} />
            </fieldset>
          </figure>
        ))}
      </div>
      {failed && <ErrorNote className="text-sm" {...failed} />}
    </section>
  );
}
