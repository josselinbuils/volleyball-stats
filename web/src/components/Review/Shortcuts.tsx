import { useEffect, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Keyboard, RotateCcw } from 'lucide-react';
import { Tip } from '@/components/Tip';
import { VideoButton } from '@/components/VideoButton';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { assign, assignable, DEFAULT_KEYS, saveShortcuts, useShortcuts, type Action } from '@/components/Review/helpers/shortcuts';
import { TYPES } from '@/components/Review/ReportEditor';
import { combined, keyName } from '@/lib/keys';
import { cn } from '@/lib/utils';

const KEY = 'inline-flex h-6 min-w-6 items-center justify-center rounded-md border px-1.5 font-sans text-xs font-medium';
/** A fixed key and what it does, `character` when it is turned off with the letters; or an action, its key to change. */
type Row = { keys: string; label: string; character?: boolean } | { action: Action; label: string };

/** A tab's keyboard shortcuts in a dialog, opened from the video's bar or the players' intro (none on a touch screen): a click on a
 * letter changes it, the box turns all of them off. */
export function Shortcuts({ tab }: { tab: 'match' | 'questions' | 'names' }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const { off, keys } = useShortcuts();
  // The action waiting for its new key, and the one whose key the last change took, given the other.
  const [waiting, setWaiting] = useState<Action | null>(null);
  const [swapped, setSwapped] = useState<Action | null>(null);

  const step = { keys: '← →', label: t('review.shortcutStep') };
  const play = { keys: t('review.spaceKey'), label: t('review.shortcutPlay') };
  const sections: { title: string; rows: Row[] }[] = {
    match: [
      {
        title: t('review.shortcutsVideo'),
        rows: [
          play,
          { action: 'replay' as const, label: t('review.shortcutReplay') },
          step,
          { keys: '↑ ↓', label: t('review.shortcutTouches') },
          { action: 'nextToCheck' as const, label: t('review.nextToCheck') },
          { action: 'autoZoom' as const, label: t('review.autoZoom') },
        ],
      },
      {
        title: t('review.shortcutsRally'),
        rows: [
          { action: 'add' as const, label: t('review.shortcutAdd') },
          { action: 'validate' as const, label: t('review.shortcutValidate') },
          { keys: '↵', label: t('review.shortcutPlayer') },
          { keys: t('review.deleteKey'), label: t('review.shortcutRemove') },
        ],
      },
      { title: t('review.shortcutType'), rows: TYPES.map((type) => ({ action: type, label: t(`types.${type}`) })) },
    ],
    questions: [
      {
        title: t('review.shortcutsQuestion'),
        rows: [
          { keys: '1 2 3…', label: t('review.shortcutAnswer'), character: true },
          { keys: '↵', label: t('review.shortcutWho') },
        ],
      },
      { title: t('review.shortcutsVideo'), rows: [play, step] },
    ],
    names: [
      {
        title: t('review.shortcutsNames'),
        rows: [
          { keys: '↑ ↓', label: t('review.shortcutCard') },
          { keys: '← →', label: t('review.shortcutPicture') },
          { keys: t('review.spaceKey'), label: t('review.shortcutMark') },
          { action: 'name' as const, label: t('review.shortcutName') },
        ],
      },
    ],
  }[tab];
  const changeable = sections.flatMap(({ rows }) => rows.flatMap((row) => ('action' in row ? [row] : [])));
  const labelOf = (action: Action) => changeable.find((row) => row.action === action)?.label ?? '';
  const changed = changeable.some(({ action }) => keys[action] !== DEFAULT_KEYS[action]);

  // On the window, before the dialog (Escape keeps it open) and whatever has the focus: Safari gives a clicked button none.
  useEffect(() => {
    if (!waiting) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Tab') {
        setWaiting(null);
        return;
      }
      // The browser's and the system's own (F5, the volume, Ctrl and a letter) keep working, none can be taken.
      const key = keyName(event);
      if (combined(event) || !(assignable(key) || /^( |Escape|Enter|Backspace|Delete|Arrow.*)$/.test(event.key))) {
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      if (event.key === 'Escape') {
        setWaiting(null);
      } else if (assignable(key) && !event.repeat && (!event.shiftKey || /^[\p{L}\d]$/u.test(key))) {
        const next = assign(keys, waiting, key);
        saveShortcuts({ keys: next.keys });
        setSwapped(next.swapped ?? null);
        setWaiting(null);
      }
    };
    // Firefox clicks a button as Space goes up, its press prevented or not.
    const onUp = (event: KeyboardEvent) => event.key === ' ' && event.preventDefault();
    window.addEventListener('keydown', onKey, true);
    window.addEventListener('keyup', onUp, true);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      window.removeEventListener('keyup', onUp, true);
    };
  }, [waiting, keys]);

  const change = (next: boolean) => {
    setOpen(next);
    setWaiting(null);
    setSwapped(null);
  };
  const keyOf = (row: Row): ReactNode => {
    if (!('action' in row)) {
      return <kbd className={cn(KEY, 'bg-muted')}>{row.keys}</kbd>;
    }
    const key = keys[row.action].toUpperCase();
    return (
      <Tip label={t('review.shortcutChangeKey')}>
        <button
          type="button"
          className={cn(
            KEY,
            'bg-card outline-none hover:bg-accent focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:pointer-events-none',
            waiting === row.action && 'border-ring ring-3 ring-ring/50',
          )}
          aria-label={t('review.shortcutChange', { key, label: row.label })}
          disabled={off}
          onClick={() => {
            setSwapped(null);
            setWaiting(row.action);
          }}
        >
          {waiting === row.action ? '…' : key}
        </button>
      </Tip>
    );
  };
  const noted = waiting ?? swapped;
  const note = waiting ? t('review.shortcutNew') : swapped && t('review.shortcutSwapped', { key: keys[swapped].toUpperCase() });
  return (
    <>
      {tab === 'names' ? (
        <Tip label={t('review.shortcuts')}>
          <button
            type="button"
            aria-label={t('review.shortcuts')}
            className="ml-1.5 inline-flex rounded-sm align-middle outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 pointer-coarse:hidden"
            onClick={() => change(true)}
          >
            <Keyboard aria-hidden className="size-4" />
          </button>
        </Tip>
      ) : (
        <VideoButton label={t('review.shortcuts')} className="pointer-coarse:hidden" onClick={() => change(true)}>
          <Keyboard aria-hidden />
        </VideoButton>
      )}
      <Dialog open={open} onOpenChange={change}>
        <DialogContent
          container={document.fullscreenElement}
          aria-describedby={undefined}
          className="max-h-[calc(100dvh-2rem)] overflow-y-auto"
          onPointerDown={() => setWaiting(null)}
          // On the dialog, not its close button: nothing there to press.
          onOpenAutoFocus={(event) => {
            event.preventDefault();
            (event.currentTarget as HTMLElement).focus();
          }}
        >
          <DialogHeader>
            <DialogTitle>{t('review.shortcuts')}</DialogTitle>
          </DialogHeader>
          <div className="flex h-7 items-center justify-between gap-2">
            <label className="flex items-center gap-2">
              <Checkbox checked={!off} onCheckedChange={(on) => saveShortcuts({ off: on !== true })} />
              {t('review.shortcutsOn')}
            </label>
            {changed && !off && (
              <Button
                variant="ghost"
                size="sm"
                onClick={(event) => {
                  // Gone once done: the focus stays in the dialog.
                  event.currentTarget.closest<HTMLElement>('[role="dialog"]')?.focus();
                  setSwapped(null);
                  saveShortcuts({ keys: { ...keys, ...Object.fromEntries(changeable.map(({ action }) => [action, DEFAULT_KEYS[action]])) } });
                }}
              >
                <RotateCcw aria-hidden />
                {t('review.shortcutsReset')}
              </Button>
            )}
          </div>
          <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-4">
            {sections.map(({ title, rows }) => (
              <section key={title} className="col-span-2 grid grid-cols-subgrid gap-y-2">
                <h3 className="col-span-2 text-xs font-medium text-muted-foreground">{title}</h3>
                <dl className="col-span-2 grid grid-cols-subgrid items-center gap-y-2">
                  {rows.map((row) => {
                    const action = 'action' in row ? row.action : null;
                    return (
                      <div key={row.label} className={cn('col-span-2 grid grid-cols-subgrid items-center', off && (action || ('character' in row && row.character)) && 'opacity-50')}>
                        <dt>{keyOf(row)}</dt>
                        <dd>
                          {row.label}
                          {action && action === noted && <span className="text-muted-foreground"> · {note}</span>}
                        </dd>
                      </div>
                    );
                  })}
                </dl>
              </section>
            ))}
          </div>
          <span role="status" className="sr-only">
            {noted && `${labelOf(noted)} · ${note}`}
          </span>
        </DialogContent>
      </Dialog>
    </>
  );
}
