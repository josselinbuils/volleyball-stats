import { useRef, type KeyboardEvent, type ReactNode } from 'react';
import { cn } from '@/lib/utils';

// The keys moving to another tab, by how far: the arrows to the next one, Home and End to the ends.
const MOVES: Record<string, (at: number, count: number) => number> = {
  ArrowLeft: (at, count) => (at - 1 + count) % count,
  ArrowRight: (at, count) => (at + 1) % count,
  Home: () => 0,
  End: (_, count) => count - 1,
};

/** A tab bar, the open tab underlined and bold: each label keeps its bold width so nothing moves. One stop for Tab, the
 * open tab; the arrows, Home and End open another. */
export function Tabs<T extends string>({ tabs, value, onChange, label }: { tabs: { id: T; label: ReactNode }[]; value: T; onChange: (id: T) => void; label: string }) {
  // A tab clicked keeps the arrows for the page (the review's frame steps) until the focus leaves the bar; one reached with
  // the keyboard takes them. (`:focus-visible` cannot tell: a key pressed turns it on before the keydown.)
  const clicked = useRef(false);
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const move = MOVES[e.key];
    // With Alt, Ctrl or Cmd, the browser's own (Alt and an arrow goes back).
    if (!move || clicked.current || e.altKey || e.ctrlKey || e.metaKey) {
      return;
    }
    e.preventDefault();
    const to = move(
      Math.max(
        0,
        tabs.findIndex((tab) => tab.id === value),
      ),
      tabs.length,
    );
    onChange(tabs[to].id);
    e.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]')[to]?.focus();
  };
  return (
    <div
      role="tablist"
      aria-label={label}
      onKeyDown={onKeyDown}
      onPointerDown={() => (clicked.current = true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) {
          clicked.current = false;
        }
      }}
      className="flex gap-1 overflow-x-auto shadow-[inset_0_-1px_0_var(--border)]"
    >
      {tabs.map(({ id, label: shown }) => (
        <button
          key={id}
          role="tab"
          type="button"
          aria-selected={value === id}
          tabIndex={value === id ? 0 : -1}
          onClick={() => onChange(id)}
          className={cn(
            'inline-flex h-10 shrink-0 items-center border-b-2 px-3 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset',
            value === id ? 'border-primary font-semibold text-foreground' : 'border-transparent text-muted-foreground hover:text-foreground',
          )}
        >
          <span className="grid">
            <span className="col-start-1 row-start-1 flex items-center justify-center gap-1.5">{shown}</span>
            <span aria-hidden className="invisible col-start-1 row-start-1 flex items-center justify-center gap-1.5 font-semibold">
              {shown}
            </span>
          </span>
        </button>
      ))}
    </div>
  );
}
