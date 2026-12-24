import { useEffect, useState, type FormEvent } from 'react';
import { Lock } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { match } from '@/lib/match';
import { fingerprint, hasVideoKey, linkedKey, setVideoKey } from '@/lib/videoPassword';

// The copy with the video opens to the cookie holding the videos' password's fingerprint (`fingerprint`): the server keeps
// the same fingerprint, never the password, and sends the visitor back with ?video=denied without it. Kept for every match
// of the site, on the list's folder above this match's.
const SKIPPED = 'video-skipped';
const ASK = 'video-choice';

const folder = () => location.pathname.replace(/index\.html$/, '');
const site = () => folder().replace(/[^/]+\/$/, '');
// The copy opens where this address does: a player's own link (`myLink`), a section.
const here = (page: string) => page + location.search + location.hash;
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
  location.replace(here(page));
  return true;
}

/** Opens the choice, from a link to the copy with the video. */
export function askVideo(): void {
  window.dispatchEvent(new Event(ASK));
}

/** On the page without the video, the choice between it and the copy with the video behind a password,
 * asked on arrival unless the viewer chose to stay this visit or this browser holds the password already
 * (`leaveForVideo` went there). `onOpenChange` is told whether it asks. */
export function VideoChoice({ onOpenChange }: { onOpenChange: (open: boolean) => void }) {
  const { t } = useTranslation();
  const page = match.videoPage;
  const denied = new URLSearchParams(location.search).get('video') === 'denied';
  const [open, setOpen] = useState(() => {
    if (page) {
      arrive();
    }
    return !!page && (denied || (!hasVideoKey() && sessionStorageGet(SKIPPED) !== folder()));
  });
  const [password, setPassword] = useState('');
  const [state, setState] = useState<'idle' | 'checking' | 'wrong' | 'changed' | 'unreached' | 'failed'>(() => (denied && hasVideoKey() ? 'changed' : 'idle'));
  useEffect(() => onOpenChange(!!page && open), [onOpenChange, page, open]);
  useEffect(() => {
    if (!page) {
      return;
    }
    if (denied) {
      // A key the server refused: the password changed.
      setKey(null);
      const address = new URL(location.href);
      address.searchParams.delete('video');
      history.replaceState(null, '', address);
    }
    const ask = () => setOpen(true);
    window.addEventListener(ASK, ask);
    return () => window.removeEventListener(ASK, ask);
  }, [page, denied]);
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
      location.href = here(page);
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
    // Escape stays without the video; a click beside the dialog does nothing.
    <Dialog open onOpenChange={(next) => !next && stay()}>
      <DialogContent showCloseButton={false} className="sm:max-w-sm" onInteractOutside={(event) => event.preventDefault()}>
        <form onSubmit={(e) => void enter(e)} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{t('videoChoice.title')}</DialogTitle>
            <DialogDescription>{t('videoChoice.text')}</DialogDescription>
          </DialogHeader>
          <label className="grid gap-1 text-sm font-medium">
            {t('videoChoice.password')}
            <Input type="password" autoComplete="current-password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          {(state === 'wrong' || state === 'changed' || state === 'unreached') && <ErrorNote text={t(`videoChoice.${state}`)} className="text-sm" />}
          {state === 'failed' && <ErrorNote className="text-sm" />}
          <div className="grid gap-2">
            <Button type="submit" busy={state === 'checking'} disabled={!password}>
              <Lock aria-hidden />
              {t('videoChoice.video')}
            </Button>
            <Button type="button" variant="outline" onClick={stay}>
              {t('videoChoice.without')}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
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
