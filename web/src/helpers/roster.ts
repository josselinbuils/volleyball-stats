import { lines } from '@/components/Stats/helpers/stats';
import { playerKey } from '@/helpers/players';
import { contacts, GROUPS, match, type Group } from '@/lib/match';

/** A team's identified players, each by their `playerKey` and the identity their row of the players' table bears. */
export interface Listed {
  g: Group;
  players: { key: string; person: number }[];
}

let found: Listed[] | undefined;

/** Every identified player who touched the ball in the match, by team: who a viewer can be. */
export function roster(): Listed[] {
  found ??= GROUPS.map((g) => ({
    g,
    players: lines(contacts, match.people, g).flatMap((l) => {
      const key = typeof l.id === 'number' ? playerKey(l.id, match.people) : null;
      return key !== null && typeof l.id === 'number' ? [{ key, person: l.id }] : [];
    }),
  }));
  return found;
}
