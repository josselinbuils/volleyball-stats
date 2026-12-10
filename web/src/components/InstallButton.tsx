import { useEffect, useState } from 'react';
import { SquarePlus } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';

type InstallOffer = Event & { prompt: () => Promise<unknown> };

/** Installs the list on the home screen: shown once the browser offers it (a site with a manifest, not installed yet; never
 * Safari, which installs from its share menu), in place of the browser's own banner. */
export function InstallButton() {
  const { t } = useTranslation();
  const [offer, setOffer] = useState<InstallOffer | null>(null);
  useEffect(() => {
    const hold = (event: Event) => {
      event.preventDefault();
      setOffer(event as InstallOffer);
    };
    const done = () => setOffer(null);
    addEventListener('beforeinstallprompt', hold);
    addEventListener('appinstalled', done);
    return () => {
      removeEventListener('beforeinstallprompt', hold);
      removeEventListener('appinstalled', done);
    };
  }, []);
  // An offer asks once: the browser sends another if the viewer said no.
  const install = () => {
    void offer?.prompt();
    setOffer(null);
  };
  return (
    offer && (
      <Button variant="outline" size="sm" className="shrink-0 bg-card" onClick={install}>
        <SquarePlus aria-hidden data-icon="inline-start" />
        {t('matches.install')}
      </Button>
    )
  );
}
