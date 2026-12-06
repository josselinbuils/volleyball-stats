import { useEffect, useRef } from 'react';
import { BEAT_S, worked } from '@/components/Review/helpers/beat';
import { did, inputOf, pageRates } from '@/components/Review/helpers/did';

const post = (path: string, body: object) => fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true }).catch(() => {});

/** Tells the server, every BEAT_S, the time the owner works on the review (`review_time.py`): on which tab, where the match
 * tab's video stands and its rally (`where`), whether a run is waited on (`busy`); and what was done meanwhile (`did`: the
 * fixes, the videos' plays, pauses, seeks and speeds). Measures only: a beat lost is not an error. */
export function useReviewTime(tab: string, where: () => { at: number; rally: number | null } | null, busy: boolean) {
  const state = useRef({ tab, where, busy });
  state.current = { tab, where, busy };
  useEffect(() => {
    let input = performance.now();
    let last = performance.now();
    const onInput = (event: Event) => {
      input = performance.now();
      did.input(inputOf(event), Date.now());
    };
    const events = ['keydown', 'pointerdown', 'wheel', 'touchstart'] as const;
    events.forEach((e) => window.addEventListener(e, onInput, { passive: true, capture: true }));
    // The videos' events do not bubble: caught on their way down. A seek's start is the time last played or sought.
    const shown = new WeakMap<EventTarget, number>();
    const onVideo = (event: Event) => {
      const video = event.target;
      if (!(video instanceof HTMLVideoElement)) {
        return;
      }
      if (event.type === 'timeupdate' || event.type === 'seeked') {
        shown.set(video, video.currentTime);
      } else if (event.type === 'seeking') {
        did.seek(shown.get(video) ?? video.currentTime, video.currentTime);
      } else if (event.type === 'ratechange') {
        if (pageRates.get(video) !== video.playbackRate) {
          did.video('rate', video.currentTime, video.playbackRate);
        }
      } else {
        did.video(event.type as 'play' | 'pause', video.currentTime);
      }
    };
    const media = ['play', 'pause', 'seeking', 'seeked', 'timeupdate', 'ratechange'] as const;
    media.forEach((e) => document.addEventListener(e, onVideo, true));
    const send = (all: boolean) => {
      const done = did.take(Date.now(), all);
      if (done.length) {
        void post('did', { events: done, tab: state.current.tab });
      }
    };
    const timer = window.setInterval(() => {
      const now = performance.now();
      const playing = [...document.querySelectorAll('video')].some((v) => !v.paused && !v.ended);
      const s = worked((now - last) / 1000, document.visibilityState === 'visible', (now - input) / 1000, playing, state.current.busy);
      last = now;
      if (s > 0) {
        const { tab, where, busy } = state.current;
        // Its time the page's: a beat held up on its way (the server busy) keeps it.
        void post('seen', { s: Math.round(s * 10) / 10, tab, ...where(), playing, busy, t: Date.now() / 1000 });
      }
      send(false);
    }, BEAT_S * 1000);
    const onHide = () => document.visibilityState === 'hidden' && send(true);
    const onLeave = () => send(true);
    document.addEventListener('visibilitychange', onHide);
    window.addEventListener('pagehide', onLeave);
    return () => {
      window.clearInterval(timer);
      send(true);
      events.forEach((e) => window.removeEventListener(e, onInput, { capture: true }));
      media.forEach((e) => document.removeEventListener(e, onVideo, true));
      document.removeEventListener('visibilitychange', onHide);
      window.removeEventListener('pagehide', onLeave);
    };
  }, []);
}
