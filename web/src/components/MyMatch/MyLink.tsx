import { useEffect, useState } from 'react';
import { Check, Link } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { ErrorNote } from '@/components/ErrorNote';
import { reviewPreview } from '@/lib/appServer';
import { copyText } from '@/lib/clipboard';
import { myLink } from '@/lib/me';

/** Copies the address opening this page on `player`'s "Mon match". Not in the review's preview nor from the disk: only
 * this machine opens those addresses. */
export function MyLink({ player }: { player: string }) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState<boolean | null>(null);
  useEffect(() => {
    if (!copied) {
      return;
    }
    const timer = setTimeout(() => setCopied(null), 2000);
    return () => clearTimeout(timer);
  }, [copied]);
  if (reviewPreview() || location.protocol === 'file:') {
    return null;
  }
  return (
    <>
      <Button
        variant="outline"
        onClick={() =>
          void copyText(myLink(player)).then(
            () => setCopied(true),
            () => setCopied(false),
          )
        }
      >
        {copied ? <Check aria-hidden /> : <Link aria-hidden />}
        <span role="status">{t(copied ? 'passwords.copied' : 'myMatch.link')}</span>
      </Button>
      {copied === false && <ErrorNote text={t('passwords.copyFailed')} className="basis-full" />}
    </>
  );
}
