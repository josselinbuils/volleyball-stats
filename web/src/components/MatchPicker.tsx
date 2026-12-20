import { useState, type ReactNode } from 'react';
import { CircleCheck, ExternalLink, Square, SquareCheck } from 'lucide-react';
import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';
import { LateCauses } from '@/components/LateCauses';
import { Tip } from '@/components/Tip';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { useFormat } from '@/lib/format';
import type { PageChange } from '@/lib/hostedChanges';
import { cn } from '@/lib/utils';

/** A match that can go online: its page's address, and when it last went up (`day` when not today), whether it changed
 * since and what; or `new`, ready to go online. */
export interface HostedMatch {
  name: string;
  date: string | null;
  title: string | null;
  teams: (string | null)[] | null;
  url: string | null;
  at: string | null;
  day: string | null;
  behind: boolean;
  changes: PageChange[] | null;
  new: boolean;
}

/** What a site holds: its matches and the code its pages share (`hosted.site_code`), late when the app's changed since;
 * null with no match online. */
export interface Hosted {
  matches: HostedMatch[];
  code: { behind: boolean; change: PageChange } | null;
}

// The pages' code in the matches picked: any match's upload takes it too.
const CODE = ':code';

/** A match the upload can take: late online, or not online yet. */
const due = (m: HostedMatch) => m.behind || m.new;

/** A match by its title, else its teams, else its folder. */
export const matchName = (t: TFunction, m: Pick<HostedMatch, 'name' | 'title' | 'teams'>) =>
  m.title ?? (m.teams ? t('matchTitle', { one: m.teams[0] ?? t('team', { n: 1 }), two: m.teams[1] ?? t('team', { n: 2 }) }) : m.name);

/** The matches of `site` picked to go online: at first the newest one due, else the code when late. `reset` picks so again. */
export function usePicks(site: Hosted | null) {
  const [picked, setPicked] = useState<Set<string> | null>(null);
  const codeDue = !!site?.code?.behind;
  const late = site?.matches.filter(due).map((m) => m.name) ?? [];
  if (site && !picked) {
    const first = late[0] ?? (codeDue ? CODE : null);
    setPicked(new Set(first ? [first] : []));
  }
  const chosen = late.filter((name) => picked?.has(name));
  // The code goes with any match; alone when picked alone.
  const codeAlone = codeDue && !chosen.length && !!picked?.has(CODE);
  const pickable = [...late, ...(codeDue ? [CODE] : [])];
  return {
    chosen,
    codeAlone,
    codeDue,
    /** Whether something is picked. */
    any: chosen.length > 0 || codeAlone,
    /** Whether all that can be is. */
    all: pickable.length > 0 && pickable.every((name) => (name === CODE ? codeAlone || chosen.length > 0 : chosen.includes(name))),
    several: pickable.length > 1,
    pick: (name: string, on: boolean) =>
      setPicked((p) => {
        const next = new Set(p);
        if (on) {
          next.add(name);
        } else {
          next.delete(name);
        }
        return next;
      }),
    pickAll: (on: boolean) => setPicked(new Set(on ? pickable : [])),
    reset: () => setPicked(null),
  };
}

type Picks = ReturnType<typeof usePicks>;

/** Whether a page online is late, up to date or not there yet, and why on hover. */
function Freshness({ late, label, why }: { late: boolean; label: string; why?: ReactNode }) {
  return (
    <Tip label={why}>
      <span className={cn('inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap', !late && 'text-muted-foreground')}>
        {late ? <span aria-hidden className="size-2 rounded-full bg-primary" /> : <CircleCheck aria-hidden className="size-4" />}
        {label}
      </span>
    </Tip>
  );
}

/** The matches of `site`, those due to tick, the pages' code first. */
export function MatchPicker({ site, picks, disabled }: { site: Hosted; picks: Picks; disabled: boolean }) {
  const { t } = useTranslation();
  const f = useFormat();
  const { chosen, codeAlone, codeDue, pick } = picks;
  return (
    <ul className="grid max-h-80 auto-rows-max divide-y overflow-y-auto overscroll-contain rounded-md border text-sm">
      {site.code && (
        <li className="flex min-w-0 items-center gap-3 px-3 py-2">
          <Checkbox
            aria-label={t('server.code')}
            checked={codeDue && (codeAlone || chosen.length > 0)}
            disabled={disabled || !codeDue || chosen.length > 0}
            onCheckedChange={(checked) => pick(CODE, checked === true)}
          />
          <span className="min-w-0 flex-1 font-medium [overflow-wrap:anywhere]">{t('server.code')}</span>
          <Freshness late={codeDue} label={t(codeDue ? 'server.late' : 'server.upToDate')} why={codeDue && <LateCauses changes={[site.code.change]} />} />
        </li>
      )}
      {site.matches.map((m) => {
        const name = matchName(t, m);
        return (
          <li key={m.name} className="flex min-w-0 items-center gap-3 px-3 py-2">
            <Checkbox aria-label={name} checked={chosen.includes(m.name)} disabled={disabled || !due(m)} onCheckedChange={(checked) => pick(m.name, checked === true)} />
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
            <Freshness
              late={due(m)}
              label={t(m.new ? 'server.notOnline' : m.behind ? 'server.late' : 'server.upToDate')}
              why={
                m.at || m.changes?.length ? (
                  <div className="grid gap-1">
                    {m.at && <p className="m-0">{m.day ? t('review.hostedDay', { day: f.date(m.day), at: m.at }) : t('review.hosted', { at: m.at })}</p>}
                    {m.behind && <LateCauses changes={m.changes} />}
                  </div>
                ) : undefined
              }
            />
          </li>
        );
      })}
    </ul>
  );
}

/** Ticks all the matches due, or none; nothing with a single one. */
export function PickAll({ picks, disabled }: { picks: Picks; disabled: boolean }) {
  const { t } = useTranslation();
  if (!picks.several) {
    return null;
  }
  return (
    <Button variant="outline" className="bg-card" disabled={disabled} onClick={() => picks.pickAll(!picks.all)}>
      {picks.all ? <Square aria-hidden /> : <SquareCheck aria-hidden />}
      {t(picks.all ? 'server.pickNone' : 'server.pickAll')}
    </Button>
  );
}
