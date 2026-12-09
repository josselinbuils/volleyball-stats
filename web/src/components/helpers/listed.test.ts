import { describe, expect, it } from 'vitest';
import { folderTeams, setScores } from './listed';

describe('setScores', () => {
  it('counts the sets each team won, team 1 first', () => {
    expect(setScores(['29-27', '22-25', '25-17'], 3)).toEqual({
      points: [
        [29, 27],
        [22, 25],
        [25, 17],
      ],
      won: [2, 1],
    });
  });

  it('tells no winner from part of the sets', () => {
    expect(setScores(['25-20', null], 2)).toBeNull();
    expect(setScores(['25-20'], 2)).toBeNull();
    expect(setScores([], 0)).toBeNull();
    expect(setScores(null, 0)).toBeNull();
    expect(setScores(['25'], 1)).toBeNull();
  });
});

describe('folderTeams', () => {
  it('names the two teams of a folder, a known one as it is written', () => {
    expect(folderTeams('2026-12-07-gradignan-2-vs-aspom-2', ['ASPOM 1', 'ASPOM 2'])).toEqual(['Gradignan 2', 'ASPOM 2']);
    expect(folderTeams('2026-12-03-begles-vs-le-haillan-1', ['Bègles'])).toEqual(['Bègles', 'Le Haillan 1']);
  });

  it('gives the words of a folder without two teams', () => {
    expect(folderTeams('2026-12-07-tournoi-de-noel')).toEqual(['Tournoi De Noel']);
    expect(folderTeams('2026-12-07')).toEqual(['2026 12 07']);
    expect(folderTeams('a-vs-b-vs-c')).toEqual(['A Vs B Vs C']);
  });
});
