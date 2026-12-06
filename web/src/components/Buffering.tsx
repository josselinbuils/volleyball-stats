import { useEffect, useState, type RefObject } from 'react';
import { LoaderCircle } from 'lucide-react';
import { useTranslation } from 'react-i18next';

// Shown only past this wait: a quick jump shows no flash.
const BUFFERING_MS = 300;

/** Whether `video` waits for data, to play on or to show the moment it moved to. */
export const waits = (video: HTMLVideoElement) => !video.error && (video.seeking || (!video.paused && video.readyState < HTMLMediaElement.HAVE_FUTURE_DATA));

// Paused too, a video fetching its first picture shows black (one not fetching, `preload="none"`, waits for a tap).
const blank = (video: HTMLVideoElement) => !video.error && video.networkState === HTMLMediaElement.NETWORK_LOADING && video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA;

/** A spinner over `video` while it waits for data or has no picture yet; none while `hidden`. */
export function Buffering({ video, hidden = false }: { video: HTMLVideoElement | RefObject<HTMLVideoElement | null>; hidden?: boolean }) {
  const { t } = useTranslation();
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const element = 'current' in video ? video.current : video;
    if (!element) {
      return;
    }
    let timer = 0;
    const check = () => {
      if (!waits(element) && !blank(element)) {
        window.clearTimeout(timer);
        timer = 0;
        setShown(false);
      } else if (!timer) {
        // A wait already counted goes on: another event leaves its start.
        timer = window.setTimeout(() => {
          timer = 0;
          setShown(waits(element) || blank(element));
        }, BUFFERING_MS);
      }
    };
    check();
    const events = ['loadstart', 'loadedmetadata', 'loadeddata', 'suspend', 'waiting', 'playing', 'canplay', 'seeking', 'seeked', 'play', 'pause', 'emptied', 'error'];
    events.forEach((e) => element.addEventListener(e, check));
    return () => {
      window.clearTimeout(timer);
      events.forEach((e) => element.removeEventListener(e, check));
    };
  }, [video]);
  if (!shown || hidden) {
    return null;
  }
  // Over the picture, in the video's own box.
  return (
    <div role="status" aria-label={t('videoLoading')} className="pointer-events-none absolute inset-0 grid place-items-center">
      <span className="rounded-full bg-black/60 p-2.5 text-white backdrop-blur-sm">
        <LoaderCircle aria-hidden className="size-8 animate-spin" />
      </span>
    </div>
  );
}
