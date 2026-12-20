import { Children, type CSSProperties, type ReactNode, useLayoutEffect, useRef, useState } from 'react';
import { pack } from '@/lib/masonry';
import { cn } from '@/lib/utils';

// Tailwind's lg.
const WIDE = '(min-width: 64rem)';

/** Cards in two columns from lg, each placed under the shortest column so none ends far above the other; in their order,
 * one under another, below. An item keeps its element (and its state) when it moves. The gap comes from `className`. */
export function Masonry({ children, className }: { children: ReactNode; className?: string }) {
  const items = Children.toArray(children);
  // The items shown: one swapped for another is measured too.
  const keys = items.map((item, k) => (item as { key?: string }).key ?? k).join(' ');
  const box = useRef<HTMLDivElement>(null);
  const [wide, setWide] = useState(() => typeof matchMedia === 'function' && matchMedia(WIDE).matches);
  const [layout, setLayout] = useState<ReturnType<typeof pack> & { gap: number }>();

  useLayoutEffect(() => {
    const query = matchMedia(WIDE);
    const change = () => setWide(query.matches);
    query.addEventListener('change', change);
    return () => query.removeEventListener('change', change);
  }, []);

  useLayoutEffect(() => {
    const el = box.current;
    if (!el || !wide) {
      setLayout(undefined);
      return;
    }
    const place = () => {
      const gap = parseFloat(getComputedStyle(el).rowGap) || 0;
      const next = pack(
        [...el.children].map((child) => (child as HTMLElement).offsetHeight),
        2,
        gap,
      );
      setLayout((old) => (JSON.stringify(old) === JSON.stringify({ ...next, gap }) ? old : { ...next, gap }));
    };
    const observer = new ResizeObserver(place);
    for (const child of el.children) {
      observer.observe(child);
    }
    place();
    return () => observer.disconnect();
  }, [wide, keys]);

  return (
    <div ref={box} className={cn('flex flex-col', wide && 'relative', className)} style={wide && layout ? { height: layout.height } : undefined}>
      {items.map((item, k) => {
        const place = wide && layout?.places[k];
        return (
          <div
            key={(item as { key?: string }).key ?? k}
            className={cn(wide && 'absolute w-[calc((100%-var(--gap))/2)]')}
            style={
              wide
                ? ({
                    '--gap': `${layout?.gap ?? 0}px`,
                    top: place ? place.top : 0,
                    left: place && place.column ? `calc(50% + ${(layout?.gap ?? 0) / 2}px)` : 0,
                    visibility: place ? undefined : 'hidden',
                  } as CSSProperties)
                : undefined
            }
          >
            {item}
          </div>
        );
      })}
    </div>
  );
}
