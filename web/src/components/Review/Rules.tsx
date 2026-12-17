import { useTranslation } from 'react-i18next';
import { Masonry } from '@/components/Masonry';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';

// The owner's labelling rules (docs/review.md, "The statistics' reading" and the Match tab), each with its reason.
const SECTIONS = [
  ['type', ['oneHand', 'first', 'second', 'third', 'fault', 'missed']],
  ['result', ['asPlayed', 'last', 'blocked', 'redo', 'referee']],
  ['faults', ['cause', 'shared']],
  ['who', ['anyone']],
] as const;

/** How to label a touch, and why. */
export function Rules() {
  const { t } = useTranslation();
  return (
    <Masonry className="gap-6">
      {SECTIONS.map(([section, rules]) => (
        <Card key={section}>
          <CardHeader>
            <CardTitle>
              <h2 className="text-lg font-semibold">{t(`review.rules.${section}.title`)}</h2>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid gap-4">
              {rules.map((rule) => (
                <div key={rule} className="grid gap-1">
                  <dt className="font-semibold">{t(`review.rules.${section}.${rule}.term`)}</dt>
                  <dd>{t(`review.rules.${section}.${rule}.text`)}</dd>
                  <dd className="text-sm text-muted-foreground">{t(`review.rules.${section}.${rule}.why`)}</dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>
      ))}
    </Masonry>
  );
}
