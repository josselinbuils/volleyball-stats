import { useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Swatch } from '@/components/Swatch';
import { GROUPS, groupName, teamColor, teamRing } from '@/lib/match';
import type { Timeout, TimeoutChange } from '@/lib/review';

/** Asks which team took `timeout`, or says it is none; closed without an answer, it stays as it is. */
export function TimeoutAsk({
  timeout,
  saving,
  onChange,
  onClose,
}: {
  timeout: Timeout | null;
  /** The editor's action running (`useRunning`): the button whose `key` it is shows a loader, every one waits. */
  saving: string | null;
  /** `key`: `timeout:START:WHAT`, the button's. */
  onChange: (key: string, change: TimeoutChange) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  // The one asked about stays shown while the dialog closes.
  const last = useRef(timeout);
  last.current = timeout ?? last.current;
  const { start, end } = last.current ?? { start: 0, end: 0 };
  const key = (what: string | number) => `timeout:${start}:${what}`;
  const on = (what: string | number) => ({ busy: saving === key(what), disabled: saving !== null });
  return (
    <Dialog open={!!timeout} onOpenChange={(open) => !open && onClose()}>
      <DialogContent container={document.fullscreenElement} aria-describedby={undefined} className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>{t('review.timeoutAsk')}</DialogTitle>
        </DialogHeader>
        <div className="flex flex-wrap gap-2">
          {GROUPS.map((g) => (
            <Button key={g} variant="outline" className="flex-1" {...on(g)} onClick={() => onChange(key(g), { start, end, team: g })}>
              <Swatch color={teamColor(g)} ring={teamRing(g)} />
              {groupName(t, g)}
            </Button>
          ))}
        </div>
        <DialogFooter>
          <Button variant="ghost" {...on('remove')} onClick={() => onChange(key('remove'), { start, end, removed: true })}>
            {t('review.timeoutRemove')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
