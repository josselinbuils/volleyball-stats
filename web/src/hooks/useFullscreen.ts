import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type RefObject } from 'react';
import { flushSync } from 'react-dom';

import { covered } from '@/lib/keys';

// Chrome and Edge, on a secure page (this machine's own is one), not Brave: TypeScript has no types for it.
type KeyboardLock = { lock?: (keys: string[]) => Promise<void>; unlock?: () => void };
const keyboard = () => (navigator as Navigator & { keyboard?: KeyboardLock }).keyboard;

const isField = (target: EventTarget | null) => target instanceof HTMLElement && target.matches('[role="combobox"]');
const inDialog = (block: HTMLElement | null) => !!block?.closest('[role="dialog"]');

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

/** How long after an Escape that closed something a browser leaving the full screen does it for that same key. */
const SAME_KEY_MS = 300;
/** The wait before taking the full screen back: asked sooner, the key still down leaves it again. */
const BACK_MS = 250;

/** Whether `block` fills the screen, and what puts it in or out. Escape first closes what is open in it (a player's list, a
 * dialog), then leaves the full screen. Chrome and Edge hand Escape over. The others (Brave, Safari, Firefox, a page over
 * http) leave the full screen without telling the page: what was open closes, the block keeps filling the window (`held`,
 * its classes `fixed inset-0`), and takes the full screen back by itself, or at the next key or click when the browser wants
 * one. `data-full` on the block is what its parts' styles look at. */
export function useFullscreen(block: RefObject<HTMLElement | null>) {
  const native = useFullscreenElement() === block.current && block.current !== null;
  const [held, setHeld] = useState(false);
  const full = native || (held && block.current !== null);
  // When an Escape last closed something in the block.
  const closed = useRef(-Infinity);
  const leave = () => {
    setHeld(false);
    if (document.fullscreenElement) {
      void document.exitFullscreen();
    }
  };
  useLayoutEffect(() => {
    block.current?.toggleAttribute('data-full', full);
  }, [full, block]);
  useEffect(() => {
    if (!full) {
      return;
    }
    // Before any other listener: a dialog the block stands in would close with it.
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') {
        return;
      }
      if ((isField(event.target) && !inDialog(block.current)) || covered(block.current)) {
        closed.current = performance.now();
        return;
      }
      event.preventDefault();
      event.stopImmediatePropagation();
      if (!event.repeat) {
        leave();
      }
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [full, block]);
  useEffect(() => {
    if (!native) {
      return;
    }
    setHeld(false);
    void keyboard()
      ?.lock?.(['Escape'])
      .catch(() => {});
    const onExit = () => {
      if (document.fullscreenElement || !block.current || inDialog(block.current)) {
        return;
      }
      const focused = document.activeElement;
      const open = (isField(focused) && block.current.contains(focused)) || covered(block.current);
      if (!open && performance.now() - closed.current > SAME_KEY_MS) {
        return;
      }
      // Before the listeners of `useFullscreenElement`: the block never shows out of full screen, its video would start again.
      flushSync(() => setHeld(true));
      if (open) {
        (focused ?? document.body).dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true, cancelable: true }));
      }
    };
    window.addEventListener('fullscreenchange', onExit, true);
    return () => {
      window.removeEventListener('fullscreenchange', onExit, true);
      keyboard()?.unlock?.();
    };
  }, [native, block]);
  useEffect(() => {
    if (!held || native) {
      return;
    }
    const back = () => void block.current?.requestFullscreen().catch(() => {});
    const timer = window.setTimeout(back, BACK_MS);
    const onKey = (event: KeyboardEvent) => {
      if (!['Escape', 'Shift', 'Control', 'Alt', 'AltGraph', 'Meta'].includes(event.key)) {
        back();
      }
    };
    window.addEventListener('keydown', onKey, true);
    window.addEventListener('click', back);
    // The page under it, as `index.css` does in full screen.
    const { style } = document.documentElement;
    style.overflow = 'hidden';
    style.scrollbarGutter = 'auto';
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('keydown', onKey, true);
      window.removeEventListener('click', back);
      style.overflow = '';
      style.scrollbarGutter = '';
    };
  }, [held, native, block]);
  const toggle = () => (full ? leave() : void block.current?.requestFullscreen());
  return [full, toggle] as const;
}
