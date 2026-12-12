import { useState, type FormEvent } from 'react';
import { Pencil } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { teams, type Group } from '@/lib/match';
import { reachedMatch } from '@/lib/openMatch';
import { post } from '@/lib/review';
import { Tip } from '@/components/Tip';
import { ColourInput } from '@/components/ColourInput';
import { InputGroup, InputGroupAddon, InputGroupInput } from '@/components/ui/input-group';

/** A team's name and colour, saved to teams.json; the pages are rebuilt with them, then reloaded. */
export function TeamEditor({ g, onError }: { g: Group; onError: (thrown: unknown) => void }) {
  const { t } = useTranslation();
  const team = teams?.[g - 1];
  const [name, setName] = useState(team?.name ?? '');
  const [colour, setColour] = useState(team?.colour ?? '#000000');
  const [saving, setSaving] = useState(false);
  if (!team) {
    return null;
  }
  const changed = name.trim() !== (team.name ?? '') || colour !== team.colour;
  const save = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const saved = await post('team', { team: g, name: name.trim() || null, colour });
      if (saved.renamed) {
        await reachedMatch(saved.renamed);
      } else {
        location.reload();
      }
    } catch (thrown) {
      setSaving(false);
      onError(thrown);
    }
  };

  return (
    <form onSubmit={(event) => void save(event)} className="flex min-w-0 flex-wrap items-center gap-2">
      <Tip label={t('review.teamColour')}>
        <ColourInput dot value={colour} onChange={(event) => setColour(event.target.value)} aria-label={t('review.teamColour')} />
      </Tip>
      {/* The name reads as a title: its field shows under the pointer and while typed in, the pencil says it can be. */}
      <InputGroup className="h-9 w-fit max-w-full border-transparent hover:border-input dark:bg-transparent">
        <InputGroupInput
          value={name}
          // Where the field does not size itself to its text.
          size={Math.max(name.length, 4)}
          onChange={(event) => setName(event.target.value)}
          placeholder={t('team', { n: g })}
          aria-label={t('review.teamName')}
          className="field-sizing-content w-auto min-w-16 flex-none pr-1 pl-2 text-lg font-semibold md:text-lg"
        />
        <InputGroupAddon align="inline-end">
          <Pencil aria-hidden />
        </InputGroupAddon>
      </InputGroup>
      {changed && (
        <Button type="submit" size="sm" busy={saving}>
          {t('review.saveTeam')}
        </Button>
      )}
    </form>
  );
}
