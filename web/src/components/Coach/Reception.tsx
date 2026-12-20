import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Legend } from '@/components/Court';
import { color, match, playerLabel, teamColor, teamEdge, type Contact, type Group } from '@/lib/match';
import { useFollowing, useMe } from '@/lib/me';
import { Section } from '@/components/Coach/Section';
import { Arrow, DOT, Glyph, HalfCourt } from '@/components/Coach/CourtMarks';
import { deeper, DEPTHS, FORMATIONS, MODES, receivers, type Depth, type Formation, type Mode, type Taken } from '@/components/Coach/helpers/reception';
import { byLabel, CourtCard, PlayerSelect } from '@/components/Coach/CourtCard';

// Where the players staying at the net stand, [x, y, width, height] in metres, drawn as one zone.
const NET_ZONE = [-2.25, 0.2, 4.5, 2.6] as const;

/** A reception system, how deep and, if picked, one of `g`'s players; one card with the system's spots and, where the player took
 * them, their usual place at each, and at the net. */
export function Reception({ g, contacts }: { g: Group; contacts: Contact[] }) {
  const { t } = useTranslation();
  const [mode, setMode] = useState<Mode>('arc');
  const [depth, setDepth] = useState<Depth>('normal');
  const formation = useMemo(() => deeper(FORMATIONS[mode], DEPTHS[depth]), [mode, depth]);
  const found = useMemo(() => receivers(contacts, g, match.people, formation), [contacts, g, formation]);
  const players = useMemo(() => byLabel(t, found), [found, t]);
  // The viewer's own places first, when they played there.
  const [key, setKey] = useFollowing(useMe().player);
  const picked = players.find((p) => p.key === key) ?? null;
  return (
    <Section title={t('coach.reception.title')} caption={t('coach.reception.caption')}>
      <div className="flex flex-wrap items-center gap-2">
        <Select value={mode} onValueChange={(v) => setMode(v as Mode)}>
          <SelectTrigger aria-label={t('coach.reception.system')} className="w-full bg-card sm:w-56">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {MODES.map((m) => (
              <SelectItem key={m} value={m}>
                {t(`coach.reception.modes.${m}`)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={depth} onValueChange={(v) => setDepth(v as Depth)}>
          <SelectTrigger aria-label={t('coach.reception.depth')} className="w-full bg-card sm:w-56">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {(Object.keys(DEPTHS) as Depth[]).map((d) => (
              <SelectItem key={d} value={d}>
                {t(`coach.reception.depths.${d}`)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <PlayerSelect players={players} value={picked?.key ?? null} onChange={setKey} />
      </div>
      <Legend>
        {picked && (
          <Glyph label={t('coach.placement.usual')}>
            <circle r={0.8} fill={teamColor(g)} stroke={teamEdge(g)} strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
          </Glyph>
        )}
        <Glyph label={t('coach.placement.spot')}>
          <circle r={0.8} fill={color('point')} stroke="var(--card)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
        </Glyph>
        <Glyph label={t('coach.reception.net')}>
          <rect x={-0.9} y={-0.7} width={1.8} height={1.4} rx={0.3} className="fill-foreground/15 stroke-foreground/40" strokeWidth={1} vectorEffect="non-scaling-stroke" />
        </Glyph>
      </Legend>
      <ul className="m-0 grid list-none grid-cols-2 gap-2 p-0 sm:grid-cols-3 lg:gap-4">
        <Card formation={formation} taken={picked?.taken ?? []} person={picked?.person ?? null} g={g} />
      </ul>
    </Section>
  );
}

/** The court, replaying the serves the picked player stood 1 m or more off their spot. */
function Card({ formation, taken, person, g }: { formation: Formation; taken: Taken[]; person: number | null; g: Group }) {
  const { t } = useTranslation();
  return (
    <CourtCard
      title={<b className="font-semibold">{t('coach.reception.serve')}</b>}
      off={person === null ? [] : taken.flatMap((x) => x.off)}
      playing={(tr) => tr('coach.reception.playing', { player: playerLabel(tr, person) })}
    >
      <HalfCourt>
        <rect x={NET_ZONE[0]} y={NET_ZONE[1]} width={NET_ZONE[2]} height={NET_ZONE[3]} rx={0.4} className="fill-foreground/15 stroke-foreground/40" strokeWidth={1} vectorEffect="non-scaling-stroke" />
        {taken.map(({ spot, usual: [uy, ux] }) => (
          <circle key={spot ?? 'net'} cx={ux} cy={uy} r={DOT} fill={teamColor(g)} stroke={teamEdge(g)} strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
        ))}
        {formation.spots.map(([y, x], k) => (
          <circle key={k} cx={x} cy={y} r={DOT} fill={color('point')} stroke="var(--card)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
        ))}
        {taken.map(({ spot, usual: [uy, ux] }) => spot !== null && <Arrow key={spot} from={[ux, uy]} to={[formation.spots[spot][1], formation.spots[spot][0]]} />)}
      </HalfCourt>
    </CourtCard>
  );
}
