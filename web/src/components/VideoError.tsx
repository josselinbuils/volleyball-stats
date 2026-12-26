import { useEffect, useRef, useState, type RefObject } from 'react';
import { TriangleAlert } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';

// A failed load is tried again once by itself after this long (a phone between Wi-Fi and 4G); then on a tap.
const RETRY_MS = 3000;

/** Loads `video` again where it stood, playing if it was: one that failed takes no seek nor play until loaded again. */
function reload(element: HTMLVideoElement, playing: boolean) {
  const { currentTime } = element;
  element.addEventListener(
    'loadedmetadata',
    () => {
      element.currentTime = currentTime;
      if (playing) {
        element.play().catch(() => {});
      }
    },
    { once: true },
  );
  element.load();
}

/** Over `video`, once it cannot load (a file gone, no network), says so in place of a black picture, with a retry, tried
 * once by itself; gone when another one loads. One whose sound alone the browser plays (HEVC without its decoder) is told too. `onFailed`, told whether the video played, may take another copy instead
 * (a 1440p one the device cannot decode): it says whether it did. */
export function VideoError({ video, onFailed }: { video: HTMLVideoElement | RefObject<HTMLVideoElement | null> | null; onFailed?: (element: HTMLVideoElement, playing: boolean) => boolean }) {
  const { t } = useTranslation();
  const [failed, setFailed] = useState<HTMLVideoElement | null>(null);
  const [unseen, setUnseen] = useState(false);
  const failedRef = useRef(onFailed);
  failedRef.current = onFailed;
  // Whether it played when it failed, to play again once loaded.
  const playing = useRef(false);
  useEffect(() => {
    const element = video && 'current' in video ? video.current : video;
    if (!element) {
      return;
    }
    let tried = false;
    let timer = 0;
    // An aborted load (another source set) is no failure.
    const check = () => {
      const broken = !!element.error && element.error.code !== MediaError.MEDIA_ERR_ABORTED;
      if (broken && failedRef.current?.(element, playing.current)) {
        return;
      }
      setFailed(broken ? element : null);
      setUnseen(!broken && element.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && !element.videoWidth);
      window.clearTimeout(timer);
      if (broken && !tried) {
        tried = true;
        timer = window.setTimeout(() => reload(element, playing.current), RETRY_MS);
      }
    };
    const loaded = () => {
      tried = false;
      check();
    };
    const played = () => (playing.current = true);
    const paused = () => (playing.current = element.error ? playing.current : false);
    check();
    const events = ['error', 'loadstart', 'emptied'];
    events.forEach((e) => element.addEventListener(e, check));
    element.addEventListener('loadeddata', loaded);
    element.addEventListener('play', played);
    element.addEventListener('pause', paused);
    return () => {
      window.clearTimeout(timer);
      events.forEach((e) => element.removeEventListener(e, check));
      element.removeEventListener('loadeddata', loaded);
      element.removeEventListener('play', played);
      element.removeEventListener('pause', paused);
    };
  }, [video]);
  if (!failed && !unseen) {
    return null;
  }
  return (
    <div role="alert" className="pointer-events-none absolute inset-0 grid place-items-center p-4">
      <p className={cn('m-0 flex items-center gap-2 rounded-full bg-black/60 py-1.5 pl-3 text-sm text-white backdrop-blur-sm', failed ? 'pr-1.5' : 'pr-3')}>
        <TriangleAlert aria-hidden className="size-4 shrink-0" />
        {t(failed ? 'error.video' : 'error.videoUnseen')}
        {failed && (
          <Button
            variant="secondary"
            size="sm"
            className="pointer-events-auto h-7 rounded-full"
            onClick={(event) => {
              // Not a tap on the video, which plays or pauses it.
              event.stopPropagation();
              reload(failed, playing.current);
            }}
          >
            {t('error.retry')}
          </Button>
        )}
      </p>
    </div>
  );
}
