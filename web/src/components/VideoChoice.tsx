import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { Lock } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { useFocusTrap } from '@/lib/focusTrap';
import { match } from '@/lib/match';
import { fingerprint, hasVideoKey, linkedKey, setVideoKey } from '@/lib/videoPassword';

// The copy with the video opens to the cookie holding the videos' password's fingerprint (`fingerprint`): the server keeps
// the same fingerprint, never the password, and sends the visitor back with ?video=denied without it. Kept for every match
// of the site, on the list's folder above this match's.
const SKIPPED = 'video-skipped';
const ASK = 'video-choice';

const folder = () => location.pathname.replace(/index\.html$/, '');
const site = () => folder().replace(/[^/]+\/$/, '');
const setKey = (key: string | null) => {
  // Each match had its own password, on its own folder, until 19 Nov.
  setVideoKey(null, folder());
  setVideoKey(key, site());
};

let arrived = false;
/** On arrival, once: a shared link's key kept, a match's own former one dropped. */
function arrive(): void {
  if (arrived) {
    return;
  }
  arrived = true;
  const linked = linkedKey();
  setVideoKey(null, folder());
  if (linked) {
    setVideoKey(linked, site());
  }
}

/** On the page without the video, before it shows: whether it goes to the copy with the video at once, this browser holding
 * its password (a refused one excepted). */
export function leaveForVideo(): boolean {
  const page = match.videoPage;
  if (!page || new URLSearchParams(location.search).get('video') === 'denied') {
    return false;
  }
  arrive();
  if (!hasVideoKey()) {
    return false;
  }
  location.replace(page + location.hash);
  return true;
}

/** Opens the choice, from a link to the copy with the video. */
export function askVideo(): void {
  window.dispatchEvent(new Event(ASK));
}

/** On the page without the video, the choice between it and the copy with the video behind a password,
 * asked on arrival unless the viewer chose to stay this visit, this browser holds the password already
 * (`leaveForVideo` went there) or the quiz opens. */
export function VideoChoice() {
  const { t } = useTranslation();
  const title = useId();
  const page = match.videoPage;
  const denied = new URLSearchParams(location.search).get('video') === 'denied';
  const [open, setOpen] = useState(() => {
    if (page) {
      arrive();
    }
    // The quiz, which needs no video, is not kept waiting: the figures take real looks with the password only.
    return !!page && (denied || (!hasVideoKey() && sessionStorageGet(SKIPPED) !== folder() && location.hash !== '#quiz'));
  });
  const [password, setPassword] = useState('');
  const box = useRef<HTMLFormElement>(null);
  useFocusTrap(box, !!page && open);
  const [state, setState] = useState<'idle' | 'checking' | 'wrong' | 'changed' | 'unreached' | 'failed'>(() => (denied && hasVideoKey() ? 'changed' : 'idle'));
  useEffect(() => {
    if (!page) {
      return;
    }
    if (denied) {
      // A key the server refused: the password changed.
      setKey(null);
      history.replaceState(null, '', folder());
    }
    const ask = () => setOpen(true);
    window.addEventListener(ASK, ask);
    return () => window.removeEventListener(ASK, ask);
  }, [page, denied]);
  useEffect(() => {
    if (!open) {
      return;
    }
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && stay();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);
  const stay = () => {
    sessionStorageSet(SKIPPED, folder());
    setOpen(false);
  };
  const enter = async (event: FormEvent) => {
    event.preventDefault();
    // The spaces around dropped, as the app drops them: a phone's keyboard adds one after a word.
    if (!page || !password.trim()) {
      return;
    }
    setState('checking');
    try {
      setKey(await fingerprint(password.trim()));
    } catch {
      setState('failed');
      return;
    }
    const found = await fetch(page, { method: 'HEAD', cache: 'no-store', redirect: 'manual' }).catch(() => null);
    if (found?.ok) {
      location.href = page + location.hash;
      return;
    }
    setKey(null);
    // No answer is no wrong password.
    setState(found ? 'wrong' : 'unreached');
  };
  if (!page || !open) {
    return null;
  }

  return (
    <div role="dialog" aria-modal="true" aria-labelledby={title} className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-4">
      <form ref={box} onSubmit={(e) => void enter(e)} className="grid w-full max-w-sm gap-4 rounded-xl border bg-card p-5 text-card-foreground shadow-xl">
        <h2 id={title} className="m-0 text-lg font-semibold">
          {t('videoChoice.title')}
        </h2>
        <p className="m-0 text-sm text-muted-foreground">{t('videoChoice.text')}</p>
        <label className="grid gap-1 text-sm font-medium">
          {t('videoChoice.password')}
          <input
            type="password"
            autoComplete="current-password"
            autoFocus
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="h-9 rounded-md border border-input bg-transparent px-2.5 text-base font-normal shadow-xs outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
          />
        </label>
        {(state === 'wrong' || state === 'changed' || state === 'unreached') && <ErrorNote text={t(`videoChoice.${state}`)} className="text-sm" />}
        {state === 'failed' && <ErrorNote className="text-sm" />}
        <div className="grid gap-2">
          <Button type="submit" busy={state === 'checking'} disabled={!password}>
            <Lock aria-hidden />
            {t('videoChoice.video')}
          </Button>
          <Button type="button" variant="outline" className="bg-card" onClick={stay}>
            {t('videoChoice.without')}
          </Button>
        </div>
      </form>
    </div>
  );
}

function sessionStorageGet(key: string): string | null {
  try {
    return sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function sessionStorageSet(key: string, value: string): void {
  try {
    sessionStorage.setItem(key, value);
  } catch {
    // The choice is asked again on the next visit.
  }
}
