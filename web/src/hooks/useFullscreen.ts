import { useEffect, useSyncExternalStore, type RefObject } from 'react';

import { covered } from '@/lib/keys';

// Chrome and Edge, on a secure page (this machine's own is one): TypeScript has no types for it.
type KeyboardLock = { lock?: (keys: string[]) => Promise<void>; unlock?: () => void };
const keyboard = () => (navigator as Navigator & { keyboard?: KeyboardLock }).keyboard;

const onFullscreen = (change: () => void) => {
  document.addEventListener('fullscreenchange', change);
  return () => document.removeEventListener('fullscreenchange', change);
};

/** The element in full screen, null if none. */
export function useFullscreenElement() {
  return useSyncExternalStore(
    onFullscreen,
    () => document.fullscreenElement,
    () => null,
  );
}

/** Whether `block` fills the screen, and what puts it in or out. Escape first closes what is open in it (a player's list, a
 * dialog), then leaves the full screen. Safari, Firefox and a page over http do not hand
 * Escape over: there it always leaves it. */
export function useFullscreen(block: RefObject<HTMLElement | null>) {
  const full = useFullscreenElement() === block.current && block.current !== null;
  useEffect(() => {
    if (!full) {
      return;
    }
    void keyboard()
      ?.lock?.(['Escape'])
      .catch(() => {});
    // Before any other listener: a dialog the block stands in would close with it.
    const onKey = (event: KeyboardEvent) => {
      const inList = event.target instanceof HTMLElement && event.target.matches('[role="combobox"]') && !block.current?.closest('[role="dialog"]');
      if (event.key !== 'Escape' || inList || covered(block.current)) {
        return;
      }
      event.preventDefault();
      event.stopImmediatePropagation();
      if (!event.repeat && document.fullscreenElement) {
        void document.exitFullscreen();
      }
    };
    window.addEventListener('keydown', onKey, true);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      keyboard()?.unlock?.();
    };
  }, [full, block]);
  const toggle = () => void (full ? document.exitFullscreen() : block.current?.requestFullscreen());
  return [full, toggle] as const;
}
