import { useState, type FormEvent } from 'react';
import { Lock } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { fingerprint, keyOpens, setVideoKey } from '@/lib/videoPassword';

/** On the list, for a viewer without the videos' password: a button asking it, named after what it opens (`label`: the
 * season, the teams; the owner's rule). The key is kept for the whole site, as a match page keeps it; `onOpen` hears it
 * opened the videos of `folders`. */
export function ListUnlock({ label, folders, onOpen }: { label: string; folders: string[]; onOpen: () => void }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState('');
  const [state, setState] = useState<'idle' | 'checking' | 'wrong' | 'unreached' | 'failed'>('idle');
  const site = location.pathname.replace(/[^/]*$/, '');
  const enter = async (event: FormEvent) => {
    event.preventDefault();
    // The spaces around dropped, as the app drops them: a phone's keyboard adds one after a word.
    if (!password.trim()) {
      return;
    }
    setState('checking');
    try {
      setVideoKey(await fingerprint(password.trim()), site);
    } catch {
      setState('failed');
      return;
    }
    const opens = await keyOpens(folders);
    if (opens) {
      setOpen(false);
      onOpen();
      return;
    }
    setVideoKey(null, site);
    // No answer is no wrong password.
    setState(opens === null ? 'unreached' : 'wrong');
  };
  return (
    <>
      <Button variant="outline" size="sm" className="shrink-0 bg-card" onClick={() => setOpen(true)}>
        <Lock aria-hidden data-icon="inline-start" />
        {label}
      </Button>
      <Dialog
        open={open}
        onOpenChange={(next) => {
          setOpen(next);
          setState('idle');
        }}
      >
        <DialogContent className="sm:max-w-sm">
          <form onSubmit={(e) => void enter(e)} className="grid gap-4">
            <DialogHeader>
              <DialogTitle>{label}</DialogTitle>
              <DialogDescription>{t('season.unlock')}</DialogDescription>
            </DialogHeader>
            <label className="grid gap-1 text-sm font-medium">
              {t('videoChoice.password')}
              <Input type="password" autoComplete="current-password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
            </label>
            {(state === 'wrong' || state === 'unreached') && <ErrorNote text={t(`videoChoice.${state}`)} className="text-sm" />}
            {state === 'failed' && <ErrorNote className="text-sm" />}
            <Button type="submit" busy={state === 'checking'} disabled={!password.trim()}>
              {t('season.open')}
            </Button>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
