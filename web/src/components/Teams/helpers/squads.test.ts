import { expect, test } from 'vitest';
import { otherTeams, pictureUrl, withTeam, type Squad } from '@/components/Teams/helpers/squads';

const squad = (name: string, club: boolean): Squad => ({ name, club, matches: 1, players: [] });
const squads = [squad('A 1', true), squad('A 2', true), squad('B', false)];

test('a picture of a match, one chosen and a new one each have their address', () => {
  expect(pictureUrl({ file: 'players/1.webp', match: 'm & n' })).toBe('/app/teams/picture?file=players%2F1.webp&match=m+%26+n');
  expect(pictureUrl({ file: 'player-1.webp' })).toBe('/app/teams/picture?file=player-1.webp');
  expect(pictureUrl('data:image/webp;base64,AA')).toBe('data:image/webp;base64,AA');
});

test("the team asked is there without a player named yet, and only the club's teams share players", () => {
  expect(withTeam(squads, 'C').map((s) => s.name)).toEqual(['A 1', 'A 2', 'B', 'C']);
  expect(withTeam(squads, 'B')).toBe(squads);
  expect(otherTeams(squads, squads[0])).toEqual(['A 2']);
  expect(otherTeams(squads, squads[2])).toEqual([]);
});
