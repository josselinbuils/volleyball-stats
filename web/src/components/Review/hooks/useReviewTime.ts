import { useEffect, useRef } from 'react';
import { BEAT_S, worked } from '@/components/Review/helpers/beat';

/** Tells the server, every BEAT_S, the time the owner works on the review (`review_time.py`): on which tab, where the match
 * tab's video stands and its rally (`where`), whether a run is waited on (`busy`). Measures only: a beat lost is not an error. */
export function useReviewTime(tab: string, where: () => { at: number; rally: number | null } | null, busy: boolean) {
  const state = useRef({ tab, where, busy });
  state.current = { tab, where, busy };
  useEffect(() => {
    let input = performance.now();
    let last = performance.now();
    const onInput = () => (input = performance.now());
    const events = ['keydown', 'pointerdown', 'wheel', 'touchstart'] as const;
    events.forEach((e) => window.addEventListener(e, onInput, { passive: true, capture: true }));
    const timer = window.setInterval(() => {
      const now = performance.now();
      const playing = [...document.querySelectorAll('video')].some((v) => !v.paused && !v.ended);
      const s = worked((now - last) / 1000, document.visibilityState === 'visible', (now - input) / 1000, playing, state.current.busy);
      last = now;
      if (s > 0) {
        const { tab, where, busy } = state.current;
        const body = JSON.stringify({ s: Math.round(s * 10) / 10, tab, ...where(), playing, busy });
        fetch('seen', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body, keepalive: true }).catch(() => {});
      }
    }, BEAT_S * 1000);
    return () => {
      window.clearInterval(timer);
      events.forEach((e) => window.removeEventListener(e, onInput, { capture: true }));
    };
  }, []);
}
