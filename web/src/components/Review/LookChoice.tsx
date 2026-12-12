import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Tip } from '@/components/Tip';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { Spinner } from '@/components/ui/spinner';
import { match } from '@/lib/match';
import { FIGURES, HAIRS, SKINS, type HairColour, type Look } from '@/lib/looks';
import { post, type Named } from '@/lib/review';

/** The player's 3D figure, a man's or a woman's, and their hair colour over the one guessed, or bald: each saved at once by their
 * name (their next matches take it too), the page's figure following. */
export function LookChoice({ player, onError }: { player: Named; onError: (thrown: unknown) => void }) {
  const { t } = useTranslation();
  const person = Object.values(match.people).find((x) => x.team === player.team && x.number === player.identity);
  // Without a look, the figure's own: a man's, short black hair (scene.ts).
  const [look, setLook] = useState<Required<Pick<Look, 'figure' | 'hair'>>>({ figure: person?.look?.figure ?? 'man', hair: person?.look?.hair ?? 'black' });
  const [saving, setSaving] = useState<string | null>(null);
  if (!person) {
    return null;
  }
  const pick = async (field: 'figure' | 'hair', value: string) => {
    const before = look;
    setLook({ ...look, [field]: value });
    setSaving(value);
    try {
      await post('look', { team: player.team, identity: player.identity, field, value });
      person.look = { ...person.look, [field]: value };
    } catch (thrown) {
      setLook(before);
      onError(thrown);
    } finally {
      setSaving(null);
    }
  };
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-2">
      <div className="grid gap-1 text-sm font-medium">
        {t('review.figure')}
        <ToggleGroup type="single" variant="outline" size="sm" spacing={1.5} aria-label={t('review.figure')} value={look.figure} disabled={!!saving} onValueChange={(f) => f && void pick('figure', f)}>
          {FIGURES.map((f) => (
            <ToggleGroupItem key={f} value={f} className="bg-card data-[state=on]:bg-primary data-[state=on]:text-primary-foreground">
              {saving === f && <Spinner />}
              {t(`review.figures.${f}`)}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
      <div className="grid gap-1 text-sm font-medium">
        {t('review.hair')}
        <ToggleGroup type="single" variant="outline" size="sm" spacing={1.5} aria-label={t('review.hair')} value={look.hair} disabled={!!saving} onValueChange={(h) => h && void pick('hair', h)}>
          {[...(Object.keys(HAIRS) as HairColour[]), 'bald' as const].map((h) => (
            <Tip key={h} label={t(`review.hairs.${h}`)}>
              <ToggleGroupItem
                value={h}
                aria-label={t(`review.hairs.${h}`)}
                className="bg-card px-0 data-[state=on]:border-primary data-[state=on]:bg-card data-[state=on]:ring-2 data-[state=on]:ring-primary/50"
              >
                {saving === h ? (
                  <Spinner />
                ) : (
                  <span aria-hidden className="size-4 rounded-full border border-black/10" style={{ background: h === 'bald' ? SKINS[(person.look?.skin ?? 2) - 1] : HAIRS[h] }} />
                )}
              </ToggleGroupItem>
            </Tip>
          ))}
        </ToggleGroup>
      </div>
    </div>
  );
}
