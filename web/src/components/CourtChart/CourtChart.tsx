import { useState } from 'react';
import { RotateCcw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { Court, Legend } from '@/components/Court';
import { SetBadge } from '@/components/SetBadge';
import { Swatch } from '@/components/Swatch';
import { clock } from '@/lib/format';
import { color, contacts as all, GROUPS, groupName, hasTeams, match, placed, playerLabel, playerNumber, teamColor, teamRing, TYPES, type ActionType, type Contact, type Group } from '@/lib/match';
import { useFollowing, useMe } from '@/lib/me';
import { isPhone } from '@/lib/phone';
import { usePlayer } from '@/lib/player';
import { playerKey } from '@/helpers/players';
import { contactClips } from '@/lib/playlist';
import { useSet } from '@/lib/sets';
import { Arrows } from '@/components/CourtChart/Arrows';
import { ContactDots } from '@/components/CourtChart/ContactDots';
import { ARROWED, arrows as toArrows, crowded, shownType } from '@/components/CourtChart/helpers/arrows';
import { ZoneGrid } from '@/components/CourtChart/ZoneGrid';

const VIEWS = ['contacts', 'zones', 'directions'] as const;
type View = (typeof VIEWS)[number];

/** The filtered touches on a top view of the court, one view at a time. */
export function CourtChart() {
  const { t } = useTranslation();
  const { play } = usePlayer();
  const { rallies, contacts } = useSet();
  // Opens on the arrows; a phone on the zones, its court too small for a match's arrows.
  const [view, setView] = useState<View>(() => (isPhone() ? 'zones' : 'directions'));
  const [chosen, setType] = useState<ActionType | 'all' | null>(null);
  // Opens on the viewer's team and their own touches.
  const me = useMe();
  const [group, setGroup] = useFollowing<Group | 'both'>(me.team ?? 'both');
  const [chosenPlayer, setPlayer] = useFollowing(me.player ?? 'all');
  // Touches stay where they were played: a half holds one team only when the shown rallies were
  // all played on the same ends.
  const left = rallies.length && rallies.every((r) => r.left === rallies[0].left) ? rallies[0].left : null;

  // Serves and attacks only for their arrows; the action picked for another view comes back with it.
  const present = TYPES.filter((p) => (view !== 'directions' || ARROWED.includes(p)) && contacts.some((c) => c.type === p));
  const type = shownType(chosen, present, view === 'directions');
  const unpicked = shownType(null, present, view === 'directions');
  // The identified players who touched the ball for their own team, as in the players' table: a track
  // swapping players across the net can lend a touch to the other team's player.
  const everyone = new Map<string, number>();
  for (const c of contacts) {
    const k = playerKey(c.person, match.people);
    if (k !== null && match.people[c.person as number].team === c.g) {
      everyone.set(k, c.person as number);
    }
  }
  const people = [...everyone]
    .filter(([, p]) => group === 'both' || match.people[p].team === group)
    .sort(([, a], [, b]) => match.people[a].team - match.people[b].team || (playerNumber(a) ?? 0) - (playerNumber(b) ?? 0));
  const player = people.some(([k]) => k === chosenPlayer) ? chosenPlayer : 'all';
  const one = everyone.get(player) ?? null;
  const only = one !== null ? match.people[one].team : group === 'both' ? null : group;
  const picked = contacts.filter((c) => (type === 'all' || c.type === type) && (only === null || c.g === only) && (player === 'all' || playerKey(c.person, match.people) === player));
  const arrows = view === 'directions' ? toArrows(picked, all) : [];
  const shown = view === 'directions' ? arrows.map((a) => a.from) : picked.filter(placed);
  const caption = t(crowded(arrows) ? 'captions.directionsMany' : `captions.${view}`);
  const title = (tr: TFunction) => [tr(`views.${view}`), type !== 'all' && tr(`types.${type}`), only !== null && groupName(tr, only), one !== null && playerLabel(tr, one)].filter(Boolean).join(', ');
  const describe = (c: Contact) => `${t(`types.${c.type}`)}, ${groupName(t, c.g)} · ${t('rallyLower', { n: c.rally + 1 })} · ${clock(c.t)}`;
  const playFrom = (c: Contact) => play(title, contactClips(shown, match.duration, all), shown.indexOf(c as (typeof shown)[number]));

  return (
    <Card id="court">
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">
            {t('court')}
            <SetBadge />
          </h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <ToggleGroup
            type="single"
            variant="outline"
            spacing={0}
            value={view}
            onValueChange={(v) => {
              if (v) {
                setView(v as View);
              }
            }}
            aria-label={t('viewsLabel')}
            className="w-full items-stretch bg-card sm:w-auto"
          >
            {VIEWS.map((v) => (
              <ToggleGroupItem
                key={v}
                value={v}
                className="h-auto min-h-8 flex-1 py-1.5 leading-tight whitespace-normal data-[state=on]:bg-primary data-[state=on]:text-primary-foreground sm:flex-none"
              >
                {t(`views.${v}`)}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
          <Select value={type} onValueChange={(v) => setType(v as ActionType | 'all')}>
            <SelectTrigger aria-label={t('typeFilter')} className="w-full bg-card sm:w-44">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t('allActions')}</SelectItem>
              {present.map((p) => (
                <SelectItem key={p} value={p}>
                  {t(`types.${p}`)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select value={String(group)} onValueChange={(v) => setGroup(v === 'both' ? v : (Number(v) as Group))}>
            <SelectTrigger aria-label={t(hasTeams ? 'teamFilter' : 'sideFilter')} className="w-full bg-card sm:w-44">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="both">{t(hasTeams ? 'bothTeams' : 'bothSides')}</SelectItem>
              {GROUPS.map((g) => (
                <SelectItem key={g} value={String(g)}>
                  {groupName(t, g)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {everyone.size > 0 && (
            <Select value={player} onValueChange={setPlayer}>
              <SelectTrigger aria-label={t('playerFilter')} className="w-full bg-card sm:w-52">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">{t('allPlayers')}</SelectItem>
                {people.map(([k, p]) => (
                  <SelectItem key={k} value={k}>
                    <Swatch color={teamColor(match.people[p].team)} ring={teamRing(match.people[p].team)} />
                    <span className="truncate">{playerLabel(t, p)}</span>
                    {group === 'both' && <span className="text-muted-foreground">{groupName(t, match.people[p].team)}</span>}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          {(type !== unpicked || group !== 'both' || player !== 'all') && (
            <Button
              variant="ghost"
              onClick={() => {
                setType(null);
                setGroup('both');
                setPlayer('all');
              }}
            >
              <RotateCcw aria-hidden />
              {t('reset')}
            </Button>
          )}
        </div>

        <CardDescription>{caption}</CardDescription>
        <div className="relative mx-auto w-full max-w-4xl">
          <Court zones role="group" aria-label={caption} ends={left === null ? undefined : [groupName(t, left), groupName(t, (3 - left) as Group)]}>
            {view === 'contacts' && <ContactDots shown={shown} describe={describe} onPlay={playFrom} />}
            {view === 'zones' && <ZoneGrid shown={shown} left={left} only={only} onPlay={(zoneTitle, inside) => play(() => zoneTitle, contactClips(inside, match.duration, all))} />}
            {view === 'directions' && <Arrows arrows={arrows} describe={describe} onPlay={playFrom} />}
          </Court>
          {!shown.length && (
            <p className="pointer-events-none absolute inset-x-0 top-0 bottom-6 m-0 grid place-items-center p-4">
              <span className="rounded-lg border bg-card px-3.5 py-2 text-center shadow-sm">{t(view === 'directions' ? 'emptyDirections' : 'emptyContacts')}</span>
            </p>
          )}
        </div>

        {view === 'contacts' && (
          <Legend>
            {GROUPS.filter((g) => only === null || g === only).map((g) => (
              <span key={g} className="inline-flex min-w-0 items-center gap-2">
                <Swatch color={teamColor(g)} ring={teamRing(g)} />
                <span className="truncate">{groupName(t, g)}</span>
              </span>
            ))}
            <span>{t('letters')}</span>
            {present
              .filter((p) => type === 'all' || p === type)
              .map((p) => (
                <span key={p}>
                  <b className="mr-1 font-semibold text-foreground">{t(`short.${p}`)}</b>
                  {t(`types.${p}`)}
                </span>
              ))}
          </Legend>
        )}
        {view === 'directions' && (
          <Legend>
            {(['point', 'error', 'play'] as const).map((r) => (
              <span key={r} className="inline-flex items-center gap-2">
                <Swatch color={color(r)} />
                {t(`results.${r}`)}
              </span>
            ))}
          </Legend>
        )}
      </CardContent>
    </Card>
  );
}
