import type { TFunction } from 'i18next';
import { expect, it } from 'vitest';
import { matchName } from '@/lib/matchName';

const t = ((key: string, o: Record<string, unknown>) => (key === 'team' ? `Équipe ${o.n}` : `Match ${o.one} vs ${o.two}`)) as unknown as TFunction;

it('says a match by its title, its teams, then its folder', () => {
  const teams = ['Bleus', null];
  expect(matchName(t, { name: 'a', title: 'Finale', teams })).toBe('Finale');
  expect(matchName(t, { name: 'a', title: null, teams })).toBe('Match Bleus vs Équipe 2');
  expect(matchName(t, { name: 'a', teams: [{ name: null }, { name: 'Verts' }] })).toBe('Match Équipe 1 vs Verts');
  expect(matchName(t, { name: 'a', teams: null })).toBe('a');
});
