import { useEffect, useId, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { useFocusTrap } from '@/lib/focusTrap';
import { useFormat } from '@/lib/format';
import { usePlayer } from '@/lib/player';
import { cn } from '@/lib/utils';

/** The player in the page; once something plays out of its sight (`usePlayer().sheet`), over the page: on a phone in a
 * sheet from the bottom, else in a corner (`mini`), the picture and its controls alone, the page still in use. The same
 * elements move there, the video playing on, and their place keeps its height: the page stays where the viewer was. */
export function PlayerSheet({ title, className, children }: { title: string; className?: string; children: ReactNode }) {
  const { t } = useTranslation();
  const f = useFormat();
  const { sheet, mini, closeSheet, playlist } = usePlayer();
  const place = useRef<HTMLDivElement>(null);
  const height = useRef(0);
  const closeButton = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const id = useId();
  useEffect(() => {
    const box = place.current;
    if (!box) {
      return;
    }
    const observer = new ResizeObserver(() => {
      height.current = box.offsetHeight;
    });
    observer.observe(box);
    return () => observer.disconnect();
  }, []);
  useFocusTrap(panel, sheet && !mini);
  // Focus goes to "Fermer", stays in the sheet, then back to what played it; Escape closes, from inside it in the corner.
  useEffect(() => {
    if (!sheet) {
      return;
    }
    const before = document.activeElement as HTMLElement | null;
    closeButton.current?.focus({ preventScroll: true });
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && (!mini || panel.current?.contains(document.activeElement))) {
        closeSheet();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      before?.focus({ preventScroll: true });
    };
  }, [sheet, mini, closeSheet]);

  return (
    <div ref={place} style={sheet ? { height: height.current } : undefined}>
      {sheet && !mini && <div aria-hidden className="fixed inset-0 z-40 touch-none bg-black/50 animate-in fade-in-0" onClick={closeSheet} />}
      <div
        ref={panel}
        role={sheet ? 'dialog' : undefined}
        aria-modal={(sheet && !mini) || undefined}
        aria-labelledby={sheet ? id : undefined}
        data-mini={mini || undefined}
        className={cn(
          'group/player',
          sheet && 'fixed z-50 overflow-y-auto overscroll-contain bg-card shadow-lg animate-in slide-in-from-bottom duration-200 motion-reduce:animate-none',
          sheet &&
            (mini
              ? 'right-4 bottom-4 max-h-[calc(100dvh-2rem)] w-120 max-w-[calc(100vw-2rem)] rounded-xl px-3 pb-3 ring-1 ring-foreground/10'
              : 'inset-x-0 bottom-0 max-h-[calc(100dvh-1.5rem)] rounded-t-xl px-4 pb-4'),
        )}
      >
        {sheet && (
          <div className={cn('sticky top-0 z-20 mb-1 flex items-center justify-between gap-3 bg-card', mini ? '-mx-3 px-3 py-2' : '-mx-4 px-4 py-3')}>
            {/* In the corner, where the bar naming what plays is left out, its name. */}
            <p id={id} className={cn('truncate font-semibold', !mini && 'text-lg')}>
              {mini && playlist ? `${playlist.title(t)} · ${t('iOfN', { i: f.num(playlist.at + 1), n: f.num(playlist.clips.length) })}` : title}
            </p>
            <Button ref={closeButton} variant="outline" size={mini ? 'sm' : 'lg'} className="bg-card" onClick={closeSheet}>
              <X aria-hidden />
              {t('sheetClose')}
            </Button>
          </div>
        )}
        <div className={mini ? 'grid gap-3' : className}>{children}</div>
      </div>
    </div>
  );
}
