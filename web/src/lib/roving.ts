import { useEffect, useRef, type RefObject } from 'react';

type Item = HTMLElement | SVGElement;

// The keys moving to another item: the arrows to the next one, Home and End to the ends.
const MOVES: Record<string, (at: number, count: number) => number> = {
  ArrowLeft: (at) => Math.max(0, at - 1),
  ArrowRight: (at, count) => Math.min(count - 1, at + 1),
  Home: () => 0,
  End: (_, count) => count - 1,
};

/** One Tab stop for the many `[data-rove]` elements inside `box` (a rally each, hundreds over a match): the one last
 * focused, else the current one (`aria-current`), else the first; the arrows, Home and End move between them. */
export function useRoving(box: RefObject<Element | null>): void {
  const last = useRef<Item | null>(null);
  const items = () => [...(box.current?.querySelectorAll<Item>('[data-rove]') ?? [])];
  const settle = (all: Item[]) => {
    const stop = (last.current && all.includes(last.current) ? last.current : null) ?? all.find((el) => el.matches('[aria-current]')) ?? all[0];
    for (const el of all) {
      el.tabIndex = el === stop ? 0 : -1;
    }
  };
  // After each render: items come and go, the current one moves.
  useEffect(() => settle(items()));
  useEffect(() => {
    const el = box.current;
    if (!el) {
      return;
    }
    const onFocus = (e: Event) => {
      const item = (e.target as Element).closest<Item>('[data-rove]');
      if (item) {
        last.current = item;
        settle(items());
      }
    };
    const onKey = (e: Event) => {
      const { key, altKey, ctrlKey, metaKey, target } = e as KeyboardEvent;
      const move = MOVES[key];
      const all = items();
      const at = all.indexOf(target as Item);
      if (!move || at < 0 || altKey || ctrlKey || metaKey) {
        return;
      }
      e.preventDefault();
      all[move(at, all.length)].focus();
    };
    el.addEventListener('focusin', onFocus);
    el.addEventListener('keydown', onKey);
    return () => {
      el.removeEventListener('focusin', onFocus);
      el.removeEventListener('keydown', onKey);
    };
  }, [box]);
}
