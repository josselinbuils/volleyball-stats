import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import type { TFunction } from 'i18next';
import type { Clock } from '@/lib/clock';
import { rallies, type Rally } from '@/lib/match';
import { nextFrame } from '@/lib/frames';
import { usePhone } from '@/lib/phone';
import { PAD, rallyAt, type Clip } from '@/lib/playlist';

/** What plays the moments: the video, or the clock replaying the court when the page has none. */
export type Media = HTMLVideoElement | Clock;

/** Clips played one after another, each stopping at its end. */
export interface Playlist {
  title: (t: TFunction) => string;
  clips: Clip[];
  at: number;
}

interface Player {
  playlist: Playlist | null;
  /** Starts at once from the player's own controls (`now`); from elsewhere on the page it waits at its start for a tap. */
  play: (title: Playlist['title'], clips: Clip[], at?: number, now?: boolean) => void;
  /** A playlist stands at its start, waiting for a tap to play. */
  waiting: boolean;
  go: (at: number) => void;
  /** Leaves the playlist and pauses the video. */
  stop: () => void;
  /** Replays the clip playing, or the rally the video is in, instead of moving on past its end. */
  loop: boolean;
  setLoop: (loop: boolean) => void;
  video: Media | null;
  setVideo: (video: Media | null) => void;
  /** The player is out of sight where something was played: it comes up over the page, in a sheet on a phone. */
  sheet: boolean;
  /** That sheet on a wider screen: a small player in a corner, the page still in use; scrolled back to, it returns to its place. */
  mini: boolean;
  /** Stops and closes the sheet, the page where it was. */
  closeSheet: () => void;
}

const PlayerContext = createContext<Player | null>(null);

/** Seconds the video fades through black, picture and sound, out before and in after each jump of ours: the next clip, a loop's start. */
const FADE_S = 0.3;

// ponytail: one video per page, so its time lives in a module-level store.
let now = 0;
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** A value derived from the video time, re-rendering when it changes; `select` returns a primitive. */
export function useVideoTime<T>(select: (time: number) => T): T {
  return useSyncExternalStore(subscribe, () => select(now));
}

/** Moves `media` to `time`. A video loads nothing before it is first played or moved; from then it
 * buffers ahead of where it stands, even paused, so playing starts at once. */
export function seek(media: Media, time: number): void {
  if (media instanceof HTMLVideoElement) {
    media.preload = 'auto';
  }
  media.currentTime = time;
}

/** The share in sight of what stands `height` tall, `top` from the window's. */
function seen(top: number, height: number): number {
  return (Math.min(top + height, innerHeight) - Math.max(top, 0)) / height;
}

/** The box holding `media` and its controls, the one going full screen: the video's `[data-player]` ancestor. */
export function boxOf(media: Media | null): HTMLElement | null {
  return (media instanceof HTMLVideoElement && media.closest<HTMLElement>('[data-player]')) || (media?.parentElement ?? null);
}

/** Plays the video if paused, else pauses it. */
export function togglePlay(video: Media | null): void {
  if (video?.paused) {
    video.play().catch(() => {});
  } else {
    video?.pause();
  }
}

export function usePlayer(): Player {
  const player = useContext(PlayerContext);
  if (!player) {
    throw new Error('usePlayer needs a PlayerProvider');
  }
  return player;
}

// The share of its volume the video plays at under the commentary's voice (`Commentary`).
let under = 1;
export function setUnder(share: number) {
  under = share;
}

export function PlayerProvider({ children }: { children: ReactNode }) {
  const [video, setVideo] = useState<Media | null>(null);
  const [playlist, setPlaylist] = useState<Playlist | null>(null);
  const [loop, setLoop] = useState(false);
  const [sheet, setSheet] = useState(false);
  const phone = usePhone();
  const mini = sheet && !phone;
  // Where the player stood in the page when it left for the sheet.
  const place = useRef({ top: 0, height: 0 });
  const [waiting, setWaiting] = useState(false);
  // The next seek of a clip's start leaves the video paused (`waiting`).
  const hold = useRef(false);
  const looping = useRef(false);
  // The playlist for the loop and the event handlers, ahead of the next render.
  const current = useRef<Playlist | null>(null);
  // A seek of ours is pending: clip ends and user seeks are ignored until it lands.
  const seeking = useRef(false);
  // Where our last seek landed, the video fading in from there.
  const landed = useRef(-Infinity);

  const update = useCallback((next: Playlist | null) => {
    current.current = next;
    seeking.current = next !== null;
    setPlaylist(next);
    if (!next) {
      hold.current = false;
      setWaiting(false);
    }
  }, []);

  const play = useCallback<Player['play']>(
    (title, clips, at = 0, now = false) => {
      if (!clips.length) {
        return;
      }
      hold.current = !now;
      setWaiting(!now);
      if (!now) {
        video?.pause();
      }
      update({ title, clips, at });
      // The box holding the video and its controls, not the video, scaled by the zoom past that box.
      const box = boxOf(video)?.getBoundingClientRect();
      if (!box) {
        return;
      }
      if (seen(box.top, box.height) < 0.5) {
        place.current = { top: scrollY + box.top, height: box.height };
        setSheet(true);
      } else if (box.top < 0 || box.bottom > innerHeight) {
        // Only the page scrolls: scrollIntoView would also scroll that box's hidden overflow, moving the controls inside it.
        const smooth = !matchMedia('(prefers-reduced-motion: reduce)').matches;
        scrollTo({ top: scrollY + box.top + (box.height - innerHeight) / 2, behavior: smooth ? 'smooth' : 'auto' });
      }
    },
    [video, update],
  );
  const go = useCallback(
    (at: number) => {
      if (current.current) {
        hold.current = false;
        update({ ...current.current, at });
      }
    },
    [update],
  );
  const stop = useCallback(() => {
    video?.pause();
    update(null);
  }, [video, update]);
  const closeSheet = useCallback(() => {
    stop();
    setSheet(false);
  }, [stop]);

  // The page scrolled back to the player's place: the small player returns there, playing on.
  useEffect(() => {
    if (!mini) {
      return;
    }
    const onScroll = () => {
      if (seen(place.current.top - scrollY, place.current.height) >= 0.5) {
        setSheet(false);
      }
    };
    addEventListener('scroll', onScroll, { passive: true });
    return () => removeEventListener('scroll', onScroll);
  }, [mini]);

  useEffect(() => {
    looping.current = loop;
  }, [loop]);

  // Every new playlist or clip seeks to the clip's start, and plays unless it waits for a tap.
  useEffect(() => {
    if (video && playlist) {
      seek(video, playlist.clips[playlist.at].start);
      if (!hold.current) {
        video.play().catch(() => {});
      }
    }
  }, [video, playlist]);

  // Played by any means (a tap on the cue or the video, the controls, a key), it waits no more.
  useEffect(() => {
    const played = () => {
      hold.current = false;
      setWaiting(false);
    };
    video?.addEventListener('play', played);
    return () => video?.removeEventListener('play', played);
  }, [video]);

  useEffect(() => {
    if (!video) {
      return;
    }
    // The rally the video was in at the last frame.
    let held: Rally | undefined;
    const onSeeked = () => {
      const p = current.current;
      // The user's own seek outside the clip leaves the playlist.
      if (!seeking.current && p) {
        const clip = p.clips[p.at];
        if (video.currentTime < clip.start - 0.5 || video.currentTime > clip.end) {
          update(null);
        }
      }
      // Left paused there, the picture shows at once: no fade in.
      if (seeking.current) {
        landed.current = video.paused ? -Infinity : video.currentTime;
      }
      seeking.current = false;
      held = rallyAt(rallies, video.currentTime);
    };
    let cancel = () => {};
    // One loop ends the clips and publishes the video time.
    const tick = () => {
      const p = current.current;
      const time = video.currentTime;
      const playing = !video.seeking && !video.paused;
      // A seek past the clip's end is the user's, left to onSeeked.
      if (p && !seeking.current && playing && time >= p.clips[p.at].end) {
        if (looping.current) {
          update({ ...p });
        } else if (p.at + 1 < p.clips.length) {
          update({ ...p, at: p.at + 1 });
        } else {
          video.pause();
          update(null);
        }
      }
      if (!p && looping.current && playing && held && time > held.end + PAD) {
        seeking.current = true;
        video.currentTime = Math.max(0, held.start - PAD);
      } else {
        held = rallyAt(rallies, time);
      }
      if (video instanceof HTMLVideoElement) {
        const q = current.current;
        const jump = q ? (looping.current || q.at + 1 < q.clips.length ? q.clips[q.at].end : Infinity) : looping.current && held ? held.end + PAD : Infinity;
        const fadeOut = time <= jump ? (jump - time) / FADE_S : 1;
        const fadeIn = time >= landed.current ? (time - landed.current) / FADE_S : 1;
        const shown = seeking.current ? 0 : Math.min(1, fadeOut, fadeIn);
        video.style.opacity = shown < 1 ? String(shown) : '';
        const volume = shown * under;
        if (video.volume !== volume) {
          video.volume = volume;
        }
      }
      if (time !== now) {
        now = time;
        listeners.forEach((listener) => listener());
      }
      cancel = nextFrame(tick);
    };
    video.addEventListener('seeked', onSeeked);
    tick();
    return () => {
      video.removeEventListener('seeked', onSeeked);
      cancel();
    };
  }, [video, update]);

  const value = useMemo(
    () => ({ playlist, play, waiting, go, stop, loop, setLoop, video, setVideo, sheet, mini, closeSheet }),
    [playlist, play, waiting, go, stop, loop, video, sheet, mini, closeSheet],
  );
  return <PlayerContext.Provider value={value}>{children}</PlayerContext.Provider>;
}
