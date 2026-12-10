import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { refusal, type Explained } from '@/lib/errors';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useFormat } from '@/lib/format';
import { restarted } from '@/lib/openMatch';
import { post, type Claim } from '@/lib/review';
import { copyFacts, type CopyFacts } from '@/components/Review/helpers/copies';

/** The match changed here and on another machine since this one's copy: the owner keeps one, the other stays saved. Each
 * copy says when it last changed and what it holds that the other lacks; the one that alone holds more is the one put forward. */
export function Elsewhere({ claim, onKept }: { claim: Claim; onKept: () => void }) {
  const { t, i18n } = useTranslation();
  const f = useFormat();
  // The copy being kept: its button shows a loader, the other waits.
  const [working, setWorking] = useState<'take' | 'keep' | null>(null);
  const [failed, setFailed] = useState<Explained | null>(null);
  const keep = async (which: 'take' | 'keep') => {
    setWorking(which);
    setFailed(null);
    try {
      await post(`sync/${which}`);
      if (which === 'take') {
        // The review opens again on the other machine's copy.
        await restarted();
      } else {
        onKept();
        setWorking(null);
      }
    } catch (thrown) {
      setFailed(refusal(t, thrown));
      setWorking(null);
    }
  };
  const { mine, theirs, best } = copyFacts(claim.differs);
  const list = new Intl.ListFormat(i18n.language, { type: 'conjunction' });
  const said = (facts: CopyFacts) => [
    ...(facts.checked === null ? [] : [t('sync.checked', { count: facts.checked })]),
    ...(facts.changes === null ? [] : [facts.changes ? t('sync.more', { count: facts.changes }) : t('sync.noMore')]),
    ...(facts.names.length ? [t('sync.names', { names: list.format(facts.names) })] : []),
  ];
  const copies = [
    { which: 'keep', title: t('sync.here'), at: claim.mine, lines: said(mine) },
    { which: 'take', title: claim.machine, at: claim.theirs, lines: said(theirs) },
  ] as const;

  return (
    <Dialog open>
      <DialogContent className="sm:max-w-lg" showCloseButton={false} container={document.fullscreenElement} onEscapeKeyDown={(e) => e.preventDefault()} onInteractOutside={(e) => e.preventDefault()}>
        <DialogHeader>
          <DialogTitle>{t('sync.conflict', { machine: claim.machine })}</DialogTitle>
          <DialogDescription>{t('sync.which')}</DialogDescription>
        </DialogHeader>
        {failed && <ErrorNote className="text-sm" {...failed} />}
        <div className="grid gap-2 sm:grid-cols-2">
          {copies.map(({ which, title, at, lines }) => (
            <section key={which} className="flex flex-col gap-2 rounded-lg border p-3">
              <div>
                <h3 className="font-medium">{title}</h3>
                {at && <p className="text-muted-foreground">{f.when(at)}</p>}
              </div>
              {lines.length > 0 && (
                <ul className="grid gap-0.5">
                  {lines.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              )}
              <Button
                className="mt-auto"
                variant={(best ?? 'keep') === which ? 'default' : 'outline'}
                aria-label={`${t('sync.keep')} : ${title}`}
                busy={working === which}
                disabled={!!working}
                onClick={() => void keep(which)}
              >
                {t('sync.keep')}
              </Button>
            </section>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}
