import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Captions, ListVideo, Maximize, MicOff, MicVocal, Minimize, Pause, Settings, Play, Repeat1, SkipBack, SkipForward, Snail, Volume2, VolumeX, type LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { SkipIcon } from '@/components/SkipIcon';
import { VideoButton } from '@/components/VideoButton';
import { clock } from '@/lib/format';
import { contacts, match, rallies as every } from '@/lib/match';
import { isTouch } from '@/helpers/contacts';
import { nearTouch, SLOW_RATE } from '@/helpers/slow';
import { boxOf, seek, togglePlay, usePlayer, useVideoTime } from '@/lib/player';
import { useSet } from '@/lib/sets';
import { cn } from '@/lib/utils';
import { around, isDownload, merged, placer, seekLine, unshifted, within } from '@/components/Watch/helpers/seekBar';
import { span as allowed } from '@/components/Watch/helpers/span';
import { useWatchList } from '@/components/Watch/useWatchList';
import { speaks } from '@/components/Watch/Commentary';
import { setCommentary, useCommentary } from '@/lib/voice';
import { WatchPanel } from '@/components/Watch/WatchPanel';
import { LayoutMenu, type Layout } from '@/components/Watch/LayoutMenu';
import { QUALITIES, type Quality } from '@/components/Watch/helpers/quality';
import { DropdownMenu, DropdownMenuCheckboxItem, DropdownMenuContent, DropdownMenuGroup, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';

/** Seconds the skip buttons move the video by. */
const SKIP = 10;
/** Whether the video slows down at each touch, kept in this browser. */
const SLOW_KEY = 'slowTouches';
/** The ball's touches, sorted: the slow mode slows down at them. */
const TOUCH_TIMES = contacts
  .filter(isTouch)
  .map((c) => c.t)
  .sort((a, b) => a - b);

function savedSlow(): boolean {
  try {
    return localStorage.getItem(SLOW_KEY) === '1';
  } catch {
    return false;
  }
}
// How often the seek bar reads what the browser holds of the video.
const HELD_MS = 500;
// Chromium (Chrome, Edge, Android) reports a video's loaded parts at their bytes' share of the file (`placer`).
const CHROMIUM = (navigator as Navigator & { userAgentData?: { brands: { brand: string }[] } }).userAgentData?.brands.some((b) => b.brand === 'Chromium') ?? false;

/** The video's controls, its timeline limited to the set the page shows; `light` on a light background, `over` over the
 * picture (full screen). With `onDrawn`, the switch of what is drawn on the video; with `onLayout`, full screen offers its
 * layouts; with `onQuality`, the pick of the copy that plays. */
export function VideoControls({
  light = false,
  over = false,
  drawn,
  onDrawn,
  layout,
  onLayout,
  quality,
  onQuality,
}: {
  light?: boolean;
  over?: boolean;
  drawn?: boolean;
  onDrawn?: () => void;
  layout?: Layout;
  onLayout?: (next: Layout) => void;
  quality?: Quality;
  onQuality?: (next: Quality) => void;
}) {
  const { t } = useTranslation();
  const { video, loop, setLoop, playlist } = usePlayer();
  // In a playlist, the clip playing and those after it.
  const clips = useRef<[number, number][] | null>(null);
  clips.current = playlist ? playlist.clips.slice(playlist.at).map((c): [number, number] => [c.start, c.end]) : null;
  const { set, rallies } = useSet();
  // In full screen, where the bar under the player is out of sight: previous and next, and the list of what plays.
  const { playing, entries, at, step } = useWatchList();
  const [listed, setListed] = useState(false);
  const span = useMemo(() => allowed(rallies, set === null, match.duration, every), [rallies, set]);
  // Tenths of a second: enough for the timeline, without a render per frame.
  const time = Math.min(
    span.end,
    Math.max(
      span.start,
      useVideoTime((now) => Math.round(now * 10) / 10),
    ),
  );
  const [state, setState] = useState({
    paused: true,
    muted: false,
    full: false,
  });
  const [slow, setSlow] = useState(savedSlow);
  const commentary = useCommentary();
  const [canSpeak] = useState(() => match.voice || speaks());
  const toggleSlow = () => {
    setSlow(!slow);
    try {
      localStorage.setItem(SLOW_KEY, slow ? '0' : '1');
    } catch {
      // Kept for this page only.
    }
  };
  // Slowed down only around each touch.
  useEffect(() => {
    if (!video || !slow) {
      return;
    }
    let frame = 0;
    const tick = () => {
      const rate = nearTouch(TOUCH_TIMES, video.currentTime) ? SLOW_RATE : 1;
      if (video.playbackRate !== rate) {
        video.playbackRate = rate;
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      video.playbackRate = 1;
    };
  }, [video, slow]);

  useEffect(() => {
    if (!video) {
      return;
    }
    const sync = () =>
      setState({
        paused: video.paused,
        muted: video.muted,
        full: document.fullscreenElement !== null,
      });
    // The video stays inside the allowed stretch: before it, it starts there; past it, it stops.
    const keep = () => {
      if (video.currentTime < span.start - 0.05) {
        video.currentTime = span.start;
      } else if (video.currentTime > span.end) {
        video.pause();
        video.currentTime = span.end;
      }
    };
    // Played from its end, the stretch starts over.
    const restart = () => {
      if (video.currentTime >= span.end - 0.05) {
        video.currentTime = span.start;
      }
    };
    const events = ['play', 'pause', 'volumechange'] as const;
    events.forEach((e) => video.addEventListener(e, sync));
    document.addEventListener('fullscreenchange', sync);
    video.addEventListener('timeupdate', keep);
    video.addEventListener('seeking', keep);
    video.addEventListener('play', restart);
    sync();
    keep();
    return () => {
      events.forEach((e) => video.removeEventListener(e, sync));
      document.removeEventListener('fullscreenchange', sync);
      video.removeEventListener('timeupdate', keep);
      video.removeEventListener('seeking', keep);
      video.removeEventListener('play', restart);
    };
  }, [video, span]);

  // What the browser holds of the video, drawn on the seek bar: it plays there without waiting.
  const [held, setHeld] = useState<[number, number][]>([]);
  useEffect(() => {
    if (!(video instanceof HTMLVideoElement)) {
      setHeld([]);
      return;
    }
    // The playlist's hidden copy's downloads, by where Chromium starts them, as last read back: they stay once it is
    // gone. And each copy's ranges at the last reading.
    const downloads = new Map<string, [number, number]>();
    const previous = new WeakMap<HTMLVideoElement, [number, number][]>();
    let src = '';
    // Polled, and at each jump: the hidden copy loads the next clips without this one saying so.
    const read = () => {
      if (video.currentSrc !== src) {
        src = video.currentSrc;
        downloads.clear();
      }
      const copies = [...(video.parentElement?.querySelectorAll('video') ?? [])].filter((v) => v.currentSrc === src);
      const index = CHROMIUM && src ? match.index[decodeURIComponent(new URL(src).pathname.split('/').pop() ?? '')] : undefined;
      const place = index && video.duration ? placer(video.duration, index) : null;
      const parts = copies.flatMap((v) => {
        const ranges = Array.from({ length: v.buffered.length }, (_, k): [number, number] => [v.buffered.start(k), v.buffered.end(k)]);
        if (!place) {
          return ranges;
        }
        if (v === video) {
          return unshifted(ranges, place, v.currentTime);
        }
        for (const range of ranges) {
          const key = range[0].toFixed(2);
          if (downloads.has(key) || isDownload(range, previous.get(v) ?? [], place, v.currentTime)) {
            downloads.set(key, [place(range[0]), place(range[1])]);
          }
        }
        previous.set(v, ranges);
        return [];
      });
      // In a playlist, only what is loaded of the clips to play: the browser loads well past each one (up to 70 s on a
      // fast network), which the player jumps over. Otherwise what is loaded from where the video stands.
      const loaded = merged([...parts, ...downloads.values()]);
      const shown = clips.current ? within(loaded, clips.current) : around(loaded, [video.currentTime]);
      setHeld((now) => (JSON.stringify(now) === JSON.stringify(shown) ? now : shown));
    };
    read();
    const timer = window.setInterval(read, HELD_MS);
    video.addEventListener('seeking', read);
    video.addEventListener('seeked', read);
    return () => {
      window.clearInterval(timer);
      video.removeEventListener('seeking', read);
      video.removeEventListener('seeked', read);
    };
  }, [video]);
  // The rallies on the line, as in the review's video: yellow, brighter where loaded.
  const bands = useMemo(() => rallies.map((r): [number, number] => [r.start, r.end]), [rallies]);
  const line = seekLine(
    time,
    span.start,
    span.end,
    held,
    {
      played: 'var(--primary)',
      heldColor: light ? 'color-mix(in oklab, var(--foreground) 35%, transparent)' : 'rgb(255 255 255 / 0.5)',
      rest: light ? 'color-mix(in oklab, var(--foreground) 15%, transparent)' : 'rgb(255 255 255 / 0.2)',
      bandColor: light ? 'color-mix(in oklab, var(--rally) 45%, transparent)' : 'rgb(255 212 0 / 0.45)',
      bandHeldColor: light ? 'var(--rally)' : '#ffd400',
    },
    bands,
  );

  // iPhones put only a video full screen, not the court's replay.
  const box = boxOf(video);
  const fullscreen = !!box?.requestFullscreen || (video !== null && 'webkitEnterFullscreen' in video);
  const toggleFullscreen = () => {
    if (document.fullscreenElement) {
      void document.exitFullscreen();
    } else if (box?.requestFullscreen) {
      // A phone turns to landscape, the court's shape, until full screen ends; iPhones cannot lock it.
      box
        .requestFullscreen()
        .then(() => {
          if (matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 600) {
            return (screen.orientation as ScreenOrientation & { lock?: (orientation: string) => Promise<void> }).lock?.('landscape');
          }
        })
        .catch(() => {});
    } else {
      // iPhone: only the video itself goes full screen, in the system's player.
      (video as (HTMLVideoElement & { webkitEnterFullscreen?: () => void }) | null)?.webkitEnterFullscreen?.();
    }
  };
  const skip = (by: number) => video && seek(video, Math.min(span.end, Math.max(span.start, video.currentTime + by)));
  // Full screen on a phone held upright: two rows of buttons under the timeline, moving through the list on the first.
  const stepped = state.full && entries.length > 0;
  const second = stepped && 'max-sm:order-2';
  const skipButton = (by: number) => (
    <VideoButton light={light} className={cn('relative', second)} label={t(by < 0 ? 'backVideo' : 'forwardVideo', { s: SKIP })} onClick={() => skip(by)}>
      <SkipIcon seconds={by} />
    </VideoButton>
  );

  return (
    // The timeline on its own row above the buttons, as wide as the video. Over the video zoomed, which runs past its box.
    <div className={cn('relative flex flex-wrap items-center gap-x-1 px-2 pb-1', light ? 'text-foreground' : cn('z-10 text-white', !over && 'bg-black'))}>
      {stepped && listed && <WatchPanel light={light} onClose={() => setListed(false)} />}
      <input
        type="range"
        min={span.start}
        max={span.end}
        step={0.1}
        value={time}
        onChange={(e) => {
          if (video) {
            seek(video, Number(e.target.value));
          }
        }}
        aria-label={t('seekVideo')}
        aria-valuetext={clock(time)}
        style={line}
        className={cn(
          'mx-2 h-7 min-w-0 basis-[calc(100%-1rem)] cursor-pointer appearance-none rounded-md bg-transparent outline-none focus-visible:ring-3',
          // The thumb's size is seekBar's THUMB_PX.
          '[&::-webkit-slider-thumb]:size-3.5 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-(--primary)',
          '[&::-moz-range-thumb]:size-3.5 [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-0 [&::-moz-range-thumb]:bg-(--primary) [&::-moz-range-track]:bg-transparent',
          light ? 'focus-visible:ring-ring/50' : 'focus-visible:ring-white/70',
        )}
      />
      {stepped && (
        <VideoButton light={light} label={t(playing ? 'prev' : 'prevRally')} disabled={at <= 0} onClick={() => step(-1)}>
          <SkipBack aria-hidden className="fill-current" />
        </VideoButton>
      )}
      <VideoButton light={light} label={t(state.paused ? 'playVideo' : 'pauseVideo')} onClick={() => togglePlay(video)}>
        {state.paused ? <Play aria-hidden className="fill-current" /> : <Pause aria-hidden className="fill-current" />}
      </VideoButton>
      {stepped && (
        <VideoButton light={light} label={t(playing ? 'next' : 'nextRally')} disabled={at < 0 || at >= entries.length - 1} onClick={() => step(1)}>
          <SkipForward aria-hidden className="fill-current" />
        </VideoButton>
      )}
      <span className="shrink-0 px-1 text-sm tabular-nums" aria-hidden>
        {clock(time)}
        {/* A phone's row has no room for it: the timeline shows where the video is. */}
        <span className={cn('max-sm:hidden', light ? 'text-muted-foreground' : 'text-white/75')}> / {clock(span.end)}</span>
      </span>
      {skipButton(-SKIP)}
      {skipButton(SKIP)}
      <span aria-hidden className="flex-1" />
      {canSpeak && (
        <VideoButton light={light} className={cn(second)} label={t('commentary')} pressed={commentary} onClick={() => setCommentary(!commentary)}>
          {commentary ? <MicVocal aria-hidden /> : <MicOff aria-hidden />}
        </VideoButton>
      )}
      {/* The court's replay has no sound. */}
      {match.video && (
        <VideoButton light={light} className={cn(second)} label={t(state.muted ? 'unmuteVideo' : 'muteVideo')} onClick={() => video && (video.muted = !video.muted)}>
          {state.muted ? <VolumeX aria-hidden /> : <Volume2 aria-hidden />}
        </VideoButton>
      )}
      <ViewMenu light={light} className={cn(second)}>
        {onDrawn && (
          <ViewItem checked={!!drawn} onChange={onDrawn} icon={Captions}>
            {t('videoOverlay')}
          </ViewItem>
        )}
        <ViewItem checked={slow} onChange={toggleSlow} icon={Snail}>
          {t('slowTouches')}
        </ViewItem>
        <ViewItem checked={loop} onChange={() => setLoop(!loop)} icon={Repeat1}>
          {t('loopVideo')}
        </ViewItem>
        {onQuality && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuGroup aria-label={t('videoQuality.label')}>
              <DropdownMenuLabel aria-hidden>{t('videoQuality.label')}</DropdownMenuLabel>
              {QUALITIES.map((value) => (
                <DropdownMenuCheckboxItem key={value} checked={quality === value} onCheckedChange={() => onQuality(value)} onSelect={(e) => e.preventDefault()}>
                  {t(`videoQuality.${value}`)}
                </DropdownMenuCheckboxItem>
              ))}
            </DropdownMenuGroup>
          </>
        )}
      </ViewMenu>
      {state.full && layout && onLayout && <LayoutMenu layout={layout} onLayout={onLayout} className={cn(second)} />}
      {stepped && <span aria-hidden className="hidden max-sm:order-1 max-sm:block max-sm:basis-full" />}
      {stepped && (
        <VideoButton light={light} label={t('watchList')} pressed={listed} onClick={() => setListed(!listed)}>
          <ListVideo aria-hidden />
        </VideoButton>
      )}
      {fullscreen && (
        <VideoButton light={light} label={t(state.full ? 'exitFullscreen' : 'fullscreen')} onClick={toggleFullscreen}>
          {state.full ? <Minimize aria-hidden /> : <Maximize aria-hidden />}
        </VideoButton>
      )}
    </div>
  );
}

/** The video's options, each named and ticked when on: what is drawn on it, slowing down, the loop, its quality. */
function ViewMenu({ light, className, children }: { light: boolean; className?: string; children: ReactNode }) {
  const { t } = useTranslation();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <VideoButton light={light} label={t('videoOptions')} className={className}>
          <Settings aria-hidden />
        </VideoButton>
      </DropdownMenuTrigger>
      {/* Inside the full-screen element: the page around it is hidden. */}
      <DropdownMenuContent side="top" align="end" container={document.fullscreenElement}>
        {children}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** An option of `ViewMenu`: the menu stays open, to change another. */
function ViewItem({ checked, onChange, icon: Icon, children }: { checked: boolean; onChange: () => void; icon: LucideIcon; children: ReactNode }) {
  return (
    <DropdownMenuCheckboxItem checked={checked} onCheckedChange={onChange} onSelect={(e) => e.preventDefault()}>
      <Icon aria-hidden />
      {children}
    </DropdownMenuCheckboxItem>
  );
}
