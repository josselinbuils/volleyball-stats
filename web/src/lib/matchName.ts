import type { TFunction } from 'i18next';

type Team = string | null | { name: string | null };

/** A match of a list by its title, else its teams ("Équipe 1" for one without a name), else its folder's name. */
export function matchName(t: TFunction, m: { name: string; title?: string | null; teams?: readonly Team[] | null }): string {
  if (m.title) {
    return m.title;
  }
  const [one, two] = (m.teams ?? []).map((team, k) => (typeof team === 'string' ? team : team?.name) || t('team', { n: k + 1 }));
  return two ? t('matchTitle', { one, two }) : m.name;
}
