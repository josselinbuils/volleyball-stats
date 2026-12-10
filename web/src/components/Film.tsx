import { useEffect, useRef, useState } from 'react';
import { Clapperboard, Download, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { Buffering } from '@/components/Buffering';
import { ErrorNote } from '@/components/ErrorNote';
import { VideoError } from '@/components/VideoError';
import { fileName, saveLink } from '@/helpers/saveFile';
import { useRunning } from '@/hooks/useRunning';
import { filmKey } from '@/lib/films';
import { match } from '@/lib/match';
import { usePlayer } from '@/lib/player';
import { cn } from '@/lib/utils';

/** An upright film's box: a phone's width, no taller than most of a screen (80svh). */
const TALL = 'aspect-[9/16] w-[min(100%,24rem,45svh)]';

/** The film `name` (of `team`'s player, none for the match's) of the match, on a page that has the video: its button among those
 * around it, the film on a line of its own below them (`wide`: 16/9, else upright), closed again from there, saved under a name
 * saying whose and of which match (a phone's share sheet takes it). */
export function Film({ name, team, label, wide = false }: { name: string | undefined; team?: number; label: string; wide?: boolean }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [running, run] = useRunning<'save'>();
  const [failed, setFailed] = useState(false);
  const { video: main } = usePlayer();
  const film = useRef<HTMLVideoElement>(null);
  // One sound at a time: the match's video pauses the film as it plays.
  useEffect(() => {
    const pause = () => film.current?.pause();
    main?.addEventListener('play', pause);
    return () => main?.removeEventListener('play', pause);
  }, [main]);
  const key = team === undefined ? name : filmKey(Object.keys(match.films ?? {}), name, team);
  const src = key ? match.films?.[key] : undefined;
  if (!src) {
    return null;
  }
  const file = `${fileName(`${team === undefined ? label : name} ${match.name}`)}.mp4`;
  const save = () => {
    setFailed(false);
    void run('save', () => saveLink(src, file, 'video/mp4')).catch(() => setFailed(true));
  };
  return (
    <>
      {!open && (
        <Button variant="outline" onClick={() => setOpen(true)}>
          <Clapperboard aria-hidden />
          {label}
        </Button>
      )}
      {open && (
        <div className="grid w-full justify-items-start gap-2">
          <div className={cn('relative overflow-hidden rounded-lg bg-black', wide ? 'aspect-video w-full max-w-2xl' : TALL)}>
            <video ref={film} src={src} controls autoPlay playsInline onPlay={() => main?.pause()} className="size-full" />
            <Buffering video={film} />
            <VideoError video={film} />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" busy={running === 'save'} onClick={save}>
              <Download aria-hidden />
              {t('film.save')}
            </Button>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              <X aria-hidden />
              {t('film.close')}
            </Button>
          </div>
          {failed && <ErrorNote className="text-sm" />}
        </div>
      )}
    </>
  );
}
