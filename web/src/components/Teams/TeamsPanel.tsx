import { useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Teams } from '@/components/Teams/Teams';
import type { Edited } from '@/components/Teams/helpers/squads';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { reloading } from '@/hooks/useRunning';

/** The teams beside the review, open on `team`. The names its cards list follow each change (`onRoster`); one changed on
 * a card shows once the panel closes, the page loaded again. */
export function TeamsPanel({ team, onRoster, onClose }: { team: string; onRoster: (roster: NonNullable<Edited['roster']>) => void; onClose: () => void }) {
  const { t } = useTranslation();
  const here = useRef(false);
  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next) {
          onClose();
          if (here.current) {
            void reloading();
          }
        }
      }}
    >
      <DialogContent
        aria-describedby={undefined}
        className="top-0 right-0 left-auto h-dvh max-w-full translate-x-0 translate-y-0 content-start overflow-y-auto rounded-none sm:max-w-xl data-closed:zoom-out-100 data-open:zoom-in-100"
      >
        <DialogHeader>
          <DialogTitle>{t('squads.title')}</DialogTitle>
        </DialogHeader>
        <Teams
          first={team}
          onEdited={(edited) => {
            here.current ||= edited.here;
            if (edited.roster) {
              onRoster(edited.roster);
            }
          }}
        />
      </DialogContent>
    </Dialog>
  );
}
