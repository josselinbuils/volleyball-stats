import { useState } from 'react';
import { CircleCheck, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Button } from '@/components/ui/button';
import { useRunning } from '@/hooks/useRunning';
import { call } from '@/lib/app';
import { explain, type Explained } from '@/lib/errors';

/** The cards and disks an import is done with that are still in (`app.free_cards`): free to take out, told until they are, or
 * hidden. */
export function FreeCards({ cards, onChange }: { cards: string[]; onChange: () => Promise<void> }) {
  const { t } = useTranslation();
  const [hiding, run] = useRunning();
  const [error, setError] = useState<Explained | null>(null);
  const hide = (name: string) =>
    run(name, async () => {
      setError(null);
      const r = await call('card/hide', { name });
      if (!r.ok) {
        setError(explain(t, r.error));
      }
      await onChange();
    });

  return (
    cards.length > 0 && (
      <div className="grid gap-1 px-1">
        {cards.map((name) => (
          <p key={name} className="flex items-center gap-1.5 text-sm">
            <CircleCheck aria-hidden className="size-4 shrink-0 text-emerald-700 dark:text-emerald-400" />
            <span className="min-w-0 [overflow-wrap:anywhere]">{t('app.card.free', { card: name })}</span>
            <Button variant="ghost" size="icon-xs" aria-label={t('app.card.hide')} busy={hiding === name} disabled={!!hiding} onClick={() => void hide(name)}>
              <X aria-hidden />
            </Button>
          </p>
        ))}
        {error && <ErrorNote {...error} />}
      </div>
    )
  );
}
