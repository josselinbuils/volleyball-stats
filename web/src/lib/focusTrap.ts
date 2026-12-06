import { useEffect, type RefObject } from 'react';

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), video[controls], [tabindex]:not([tabindex="-1"])';

/** Tab kept inside `box` while `on`, from its last element back to its first and the other way: a modal's focus never
 * reaches the page behind it. A menu it opens (outside it, in a portal) keeps its own keys. */
export function useFocusTrap(box: RefObject<HTMLElement | null>, on: boolean): void {
  useEffect(() => {
    if (!on) {
      return;
    }
    const onKey = (e: KeyboardEvent) => {
      const inside = box.current;
      const at = document.activeElement;
      if (e.key !== 'Tab' || !inside || (at && at !== document.body && !inside.contains(at))) {
        return;
      }
      const stops = [...inside.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((el) => el.getClientRects().length > 0);
      const [first, last] = [stops[0], stops.at(-1)];
      if (!first || !last) {
        e.preventDefault();
        return;
      }
      if (!inside.contains(at) || at === (e.shiftKey ? first : last)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [box, on]);
}
