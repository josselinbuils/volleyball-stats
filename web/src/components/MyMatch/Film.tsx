import { useEffect, useRef, useState } from 'react';
import { Clapperboard, Download } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { VideoError } from '@/components/VideoError';
import { filmKey } from '@/lib/films';
import { match } from '@/lib/match';
import { usePlayer } from '@/lib/player';

/** The film `name` (of `team`'s player, none for the match's) of the match, on a page that has the video: its button among those around it, the film on a line of its own below them. */
export function Film({ name, team, label, wide = false }: { name: string | undefined; team?: number; label: string; wide?: boolean }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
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
  const file = src.split('?')[0].split('/').pop();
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
          <div className={wide ? 'relative w-full max-w-2xl' : 'relative w-56'}>
            <video ref={film} src={src} controls autoPlay playsInline onPlay={() => main?.pause()} className="w-full rounded-lg bg-black" />
            <VideoError video={film} />
          </div>
          <Button variant="outline" asChild>
            <a href={src} download={file}>
              <Download aria-hidden />
              {t('myMatch.film.save')}
            </a>
          </Button>
        </div>
      )}
    </>
  );
}
