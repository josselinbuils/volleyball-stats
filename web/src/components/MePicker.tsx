import { useEffect, useRef } from 'react';
import { UserRound } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { CHIP } from '@/components/Chips';
import { Swatch } from '@/components/Swatch';
import { Who } from '@/components/Who';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { roster } from '@/helpers/roster';
import { groupName, hasTeams, playerLabel, teamColor, teamRing } from '@/lib/match';
import { askMe, pickMe, unasked, useAsking, useMe } from '@/lib/me';
import { isPhone } from '@/lib/phone';
import { cn } from '@/lib/utils';

/** Who the viewer is, for the whole page: their team or their name, a tap each; every section then opens on them. A
 * phone asks as the page opens (`arrival`: once nothing else asks), once per device. */
export function MePicker({ arrival }: { arrival: boolean }) {
  const { t } = useTranslation();
  const me = useMe();
  const asking = useAsking();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (arrival && hasTeams && isPhone() && unasked()) {
      askMe(true);
    }
  }, [arrival]);
  if (!hasTeams) {
    return null;
  }
  return (
    <Dialog open={asking} onOpenChange={askMe}>
      <DialogContent
        ref={box}
        // The box itself takes the focus: on its first answer, that one would look picked.
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          box.current?.focus();
        }}
        className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-md"
      >
        <DialogHeader>
          <DialogTitle>{t('me.ask')}</DialogTitle>
          <DialogDescription>{t('me.caption')}</DialogDescription>
        </DialogHeader>
        {roster().map(({ g, players }) => (
          <ToggleGroup
            key={g}
            type="single"
            variant="outline"
            value={me.key ?? ''}
            // A tap on who they already are keeps them.
            onValueChange={(v) => (v ? pickMe(v) : askMe(false))}
            aria-label={groupName(t, g)}
            className="w-full flex-wrap"
          >
            <ToggleGroupItem value={String(g)} className={cn(CHIP, 'gap-2 font-semibold')}>
              <Swatch color={teamColor(g)} ring={teamRing(g)} />
              {groupName(t, g)}
            </ToggleGroupItem>
            {players
              .map((p) => ({ ...p, label: playerLabel(t, p.person) ?? p.key }))
              .sort((a, b) => a.label.localeCompare(b.label))
              .map((p) => (
                <ToggleGroupItem key={p.key} value={p.key} className={cn(CHIP, 'pl-1.5 max-sm:pl-1')}>
                  <Who person={p.person} g={g} className="min-h-0" />
                </ToggleGroupItem>
              ))}
          </ToggleGroup>
        ))}
        <DialogFooter>
          <Button variant="outline" onClick={() => pickMe(null)}>
            {t(me.key === null ? 'me.skip' : 'me.nobody')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Who the viewer said they are, opening the question: in the bar every section follows, its text left to wider screens. */
export function MeButton({ className }: { className?: string }) {
  const { t } = useTranslation();
  const me = useMe();
  if (!hasTeams) {
    return null;
  }
  const person = roster()
    .flatMap((team) => team.players)
    .find((p) => p.key === me.player)?.person;
  return (
    <Button variant="outline" size="lg" aria-haspopup="dialog" onClick={() => askMe(true)} className={cn('max-w-48 min-w-0 bg-card text-[15px] max-sm:size-9 max-sm:px-0', className)}>
      {me.team === null ? (
        <>
          <UserRound aria-hidden />
          <span className="max-sm:sr-only">{t('me.ask')}</span>
        </>
      ) : (
        <>
          <span className="sr-only">{`${t('me.ask')} `}</span>
          {person === undefined ? (
            <>
              <Swatch color={teamColor(me.team)} ring={teamRing(me.team)} className="max-sm:size-4" />
              <span className="truncate max-sm:sr-only">{groupName(t, me.team)}</span>
            </>
          ) : (
            <Who person={person} g={me.team} className="min-h-0 min-w-0 [&>span:last-child]:truncate max-sm:[&>span:last-child]:sr-only" />
          )}
        </>
      )}
    </Button>
  );
}
