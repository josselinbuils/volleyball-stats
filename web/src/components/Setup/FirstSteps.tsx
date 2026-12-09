import { ArrowRight, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Tip } from '@/components/Tip';
import { STEPS, type FirstState, type FirstStep } from './helpers/setup';

/** The guided first run on the list, from the club to a shared match: the next step alone, its number among them, its
 * words and its button (`onStep`). */
export function FirstSteps({
  first,
  onStep,
  onHide,
  hiding,
  opening,
  reviewable,
}: {
  first: FirstState;
  onStep: (step: FirstStep) => void;
  onHide: () => void;
  hiding: boolean;
  /** The review opening for its step. */
  opening: boolean;
  /** A match to review is here. */
  reviewable: boolean;
}) {
  const { t } = useTranslation();
  const k = STEPS.findIndex((s) => !first.done.includes(s));
  const step = STEPS[k];
  return (
    <Card className="gap-1 px-4 py-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium text-muted-foreground tabular-nums">
          {t('app.first.title')} · {k + 1}/{STEPS.length}
        </span>
        <Tip label={t('app.first.hide')}>
          <Button variant="ghost" size="icon-sm" className="-my-1 -mr-1.5" aria-label={t('app.first.hide')} busy={hiding} onClick={onHide}>
            <X aria-hidden />
          </Button>
        </Tip>
      </div>
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
        <div className="grid min-w-0 gap-0.5">
          <h2 className="text-base leading-snug font-semibold">{t(`app.first.${step}`)}</h2>
          <p className="text-sm text-muted-foreground">{t(`app.first.${step}Text`)}</p>
        </div>
        {step !== 'analysis' && (step !== 'review' || reviewable) && (
          <Button size="sm" busy={step === 'review' && opening} onClick={() => onStep(step)}>
            {t(step === 'review' ? 'app.first.openMatch' : 'app.first.open')}
            <ArrowRight aria-hidden />
          </Button>
        )}
      </div>
    </Card>
  );
}
