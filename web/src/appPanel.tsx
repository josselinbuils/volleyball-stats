import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '@/i18n';
import { addSheet } from '@/lib/sheet';
import { catchPageErrors } from '@/lib/pageErrors';
import { AppList } from '@/components/AppList';
import type { MatchList } from '@/components/Matches';
import { TooltipProvider } from '@/components/ui/tooltip';

/** The review server's list of the matches in `element`, the app's screens with it (`AppList`): the online list never loads them. */
export function mountList(element: HTMLElement, list: MatchList) {
  catchPageErrors();
  addSheet();
  createRoot(element).render(
    <StrictMode>
      <TooltipProvider delayDuration={200}>
        <AppList {...list} />
      </TooltipProvider>
    </StrictMode>,
  );
}
