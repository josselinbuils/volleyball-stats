import { useEffect, useState, type RefObject } from 'react';
import { createPortal } from 'react-dom';
import type { LucideIcon } from 'lucide-react';
import { cn } from '@/lib/utils';

export interface Option {
  key: string;
  label: string;
  picture?: string;
  /** In the place of a picture it has none of. */
  icon?: LucideIcon;
  /** Shown after the label, fainter. */
  hint?: string;
  /** Shown at the row's end, fainter: a number, aligned with the other rows'. */
  aside?: string;
}

/** Where the list of the `field` goes while `open`: it sits over the page, under the field, and
 * follows it when anything scrolls (focusing or typing scrolls the picture strip itself). */
export function useFieldPlace(field: RefObject<HTMLInputElement | null>, open: boolean): DOMRect | null {
  const [place, setPlace] = useState<DOMRect | null>(null);
  useEffect(() => {
    if (!open) {
      return;
    }
    const follow = () => setPlace(field.current?.getBoundingClientRect() ?? null);
    follow();
    window.addEventListener('scroll', follow, true);
    window.addEventListener('resize', follow);
    return () => {
      window.removeEventListener('scroll', follow, true);
      window.removeEventListener('resize', follow);
    };
  }, [field, open]);
  return place;
}

/** The options a field's text matches, over the page at `place`, `active` highlighted. */
export function OptionList({
  id,
  label,
  place,
  options,
  active,
  onPick,
  onActive,
}: {
  id: string;
  label: string;
  place: DOMRect;
  options: Option[];
  active: number;
  onPick: (key: string) => void;
  onActive: (k: number) => void;
}) {
  const pictured = options.some((o) => o.picture);
  // The arrows' highlight stays in sight.
  useEffect(() => {
    document.getElementById(`${id}-${active}`)?.scrollIntoView({ block: 'nearest' });
  }, [id, active]);
  return createPortal(
    <ul
      id={id}
      role="listbox"
      aria-label={label}
      // Down to the screen's bottom edge, a few rows at least.
      style={{ left: place.left, top: place.bottom + 4, minWidth: place.width, maxHeight: Math.max(160, Math.min(448, window.innerHeight - place.bottom - 12)) }}
      className="fixed z-50 m-0 w-max max-w-[90vw] list-none overflow-auto rounded-md border bg-popover p-1 text-[13px] text-popover-foreground shadow-md"
    >
      {options.map((o, k) => (
        <li
          key={o.key}
          id={`${id}-${k}`}
          role="option"
          aria-selected={k === active}
          // Before the field's blur, which would close the list.
          onMouseDown={(event) => {
            event.preventDefault();
            onPick(o.key);
          }}
          onMouseEnter={() => onActive(k)}
          className={cn('flex cursor-pointer items-center gap-2 rounded px-2 py-1', k === active && 'bg-accent text-accent-foreground')}
        >
          {pictured &&
            (o.picture ? (
              <img src={o.picture} alt="" loading="lazy" className="h-16 w-12 shrink-0 rounded-sm bg-muted object-cover object-top" />
            ) : (
              <span aria-hidden className="grid h-16 w-12 shrink-0 place-items-center rounded-sm bg-muted text-muted-foreground">
                {o.icon && <o.icon className="size-5" />}
              </span>
            ))}
          {o.label}
          {o.hint && <span className="text-muted-foreground">{o.hint}</span>}
          {o.aside && <span className="ml-auto pl-2 text-muted-foreground tabular-nums">{o.aside}</span>}
        </li>
      ))}
    </ul>,
    // In full screen, only the full-screen block shows.
    document.fullscreenElement ?? document.body,
  );
}
