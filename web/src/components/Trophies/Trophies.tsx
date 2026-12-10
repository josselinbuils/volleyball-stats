import { useMemo } from 'react';
import { BatteryFull, ChevronsUp, Crosshair, Hammer, Hourglass, Mountain, Music, Rocket, Shield, ShieldCheck, Timer, Users, Zap, type LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { SetBadge } from '@/components/SetBadge';
import { useFormat } from '@/lib/format';
import { GROUPS, hasTeams, match, contacts as allContacts, playerLabel, rallies as allRallies } from '@/lib/match';
import { usePlayer } from '@/lib/player';
import { contactClips, rallyClips, type Clip } from '@/lib/playlist';
import { useSet } from '@/lib/sets';
import { lines } from '@/components/Stats/helpers/stats';
import { GOLD_CSS } from '@/components/Stats/Mvp';
import { trophies, type Trophy } from '@/components/Trophies/helpers/trophies';
import { Tip } from '@/components/Tip';

const ICONS: Record<string, LucideIcon> = {
  touches: BatteryFull,
  kills: Hammer,
  blockPoints: Shield,
  aces: Crosshair,
  digs: ShieldCheck,
  sets: Music,
  perfect: Mountain,
  serveRun: Timer,
  fastServe: Zap,
  fastAttack: Rocket,
  jump: ChevronsUp,
  duo: Users,
  longest: Hourglass,
};

/** Who won a trophy, a tie's players joined, the last two by "and". */
function winners(t: TFunction, trophy: Trophy): string | null {
  if (trophy.kind === 'longest') {
    return null;
  }
  if (trophy.kind === 'duo') {
    return t('trophies.duoNames', { setter: playerLabel(t, trophy.setter), attacker: playerLabel(t, trophy.attacker) });
  }
  const names = trophy.people.map((p) => playerLabel(t, p) ?? '');
  return names.length > 1 ? t('trophies.and', { a: names.slice(0, -1).join(', '), b: names[names.length - 1] }) : names[0];
}

function clips(trophy: Trophy): Clip[] {
  if (trophy.kind === 'longest') {
    return rallyClips([trophy.rally], match.duration);
  }
  if (trophy.kind === 'serveRun') {
    return rallyClips(
      allRallies.filter((r) => trophy.rallies.includes(r.i)),
      match.duration,
    );
  }
  return contactClips(trophy.contacts, match.duration, allContacts);
}

/** The match's awards, for what players did well, each replaying its moments. */
export function Trophies() {
  const { t } = useTranslation();
  const { contacts, rallies } = useSet();
  const withPlayers = hasTeams && Object.values(match.people).some((p) => p.number !== null);
  const won = useMemo(
    () =>
      withPlayers
        ? trophies(
            GROUPS.flatMap((g) => lines(contacts, match.people, g)),
            contacts,
            rallies,
            match.people,
          )
        : [],
    [withPlayers, contacts, rallies],
  );
  if (!won.length) {
    return null;
  }
  return (
    <Card id="trophies">
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">
            {t('trophies.title')}
            <SetBadge />
          </h2>
        </CardTitle>
        <CardDescription>{t('trophies.caption')}</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="m-0 grid list-none grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] gap-2 p-0 max-sm:grid-cols-2">
          {won.map((trophy) => (
            <Award key={trophy.kind} trophy={trophy} />
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

function Award({ trophy }: { trophy: Trophy }) {
  const { t } = useTranslation();
  const f = useFormat();
  const { play } = usePlayer();
  const Icon = ICONS[trophy.kind];
  const name = t(`trophies.names.${trophy.kind}`);
  const who = winners(t, trophy);
  const detail =
    trophy.kind === 'longest'
      ? t('trophies.details.longest', { n: trophy.n, seconds: f.secs(trophy.seconds) })
      : trophy.kind === 'fastServe' || trophy.kind === 'fastAttack'
        ? t(`trophies.details.${trophy.kind}`, { speed: trophy.n })
        : trophy.kind === 'jump'
          ? t('trophies.details.jump', { cm: trophy.n })
          : t(`trophies.details.${trophy.kind}`, { count: trophy.n, of: trophy.kind === 'duo' ? trophy.of : undefined });
  return (
    <li>
      <Tip label={t('watchN', { count: clips(trophy).length })}>
        <button
          type="button"
          onClick={() => play((tr) => [tr(`trophies.names.${trophy.kind}`), winners(tr, trophy)].filter(Boolean).join(', '), clips(trophy))}
          className="flex h-full w-full items-start gap-2.5 rounded-lg border bg-card px-2.5 py-2 text-left max-sm:grid max-sm:grid-cols-[auto_minmax(0,1fr)] max-sm:content-start max-sm:items-center max-sm:gap-x-2 max-sm:gap-y-0.5 transition-colors outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <span aria-hidden className="inline-grid size-9 shrink-0 place-items-center rounded-full text-[#3a2a00] shadow-sm max-sm:size-7" style={{ background: GOLD_CSS }}>
            <Icon className="size-5 max-sm:size-4" />
          </span>
          {/* A phone: the icon beside the trophy's name, the rest under both. */}
          <span className="grid min-w-0 gap-0.5 max-sm:contents">
            <b className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">{name}</b>
            {who && <span className="font-semibold [overflow-wrap:anywhere] max-sm:col-span-2">{who}</span>}
            <span className="text-[13px] text-muted-foreground max-sm:col-span-2">{detail}</span>
          </span>
        </button>
      </Tip>
    </li>
  );
}
