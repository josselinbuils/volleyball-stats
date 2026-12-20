import { useSyncExternalStore } from 'react';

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
