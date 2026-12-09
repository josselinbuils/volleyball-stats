import { describe, expect, it } from 'vitest';
import { initials, playerKey, playerMarks, playersAt } from '@/helpers/players';

describe('playersAt', () => {
  const players = { step: 3, samples: [[], [4, 1, 2], [4, 3, 4, 9, 5, 6]] };

  it('takes the sample at its time, and the nearest for a player only in one of those around it', () => {
    // Sample 2 is frame 6, 0.2 s at 30 fps.
    expect(playersAt(players, 30, 0.2)).toEqual([
      { person: 4, x: 3, y: 4 },
      { person: 9, x: 5, y: 6 },
    ]);
    expect(playersAt(players, 30, 0.1)).toEqual([{ person: 4, x: 1, y: 2 }]);
    expect(playersAt(players, 30, 0.19).find((d) => d.person === 9)).toEqual({ person: 9, x: 5, y: 6 });
  });

  it('moves a player between samples, at an even speed', () => {
    const running = {
      step: 3,
      samples: [
        [4, 0, 0],
        [4, 1, 2],
        [4, 2, 4],
        [4, 3, 6],
      ],
    };
    const [dot] = playersAt(running, 30, 0.15);
    expect(dot.x).toBeCloseTo(1.5);
    expect(dot.y).toBeCloseTo(3);
  });

  it('keeps a player missing from the last samples at their last place for half a second', () => {
    // At 30 fps every 3 frames, half a second is 5 samples.
    const gappy = { step: 3, samples: [[4, 1, 2], [], [9, 5, 6], [9, 5, 6], [9, 5, 6], [9, 5, 6], [9, 5, 6]] };
    expect(playersAt(gappy, 30, 0.2)).toEqual([
      { person: 9, x: 5, y: 6 },
      { person: 4, x: 1, y: 2 },
    ]);
    expect(playersAt(gappy, 30, 0.6)).toEqual([{ person: 9, x: 5, y: 6 }]);
  });

  it('has no players past the samples', () => {
    expect(playersAt(players, 30, 0)).toEqual([]);
    expect(playersAt(players, 30, 5)).toEqual([]);
  });
});

describe('playerKey', () => {
  const people = {
    1: { team: 1 as const, number: 1, jersey: 9, name: 'Lou' },
    2: { team: 1 as const, number: 2, jersey: null, name: 'Lou' },
    3: { team: 1 as const, number: 3, jersey: 11 },
    4: { team: 1 as const, number: 4, jersey: 11 },
    5: { team: 1 as const, number: 11, jersey: null },
    6: { team: 2 as const, number: 1, jersey: 11 },
    7: { team: 1 as const, number: null, jersey: null },
  };

  it('gives one key to the identities of a team sharing a name or a jersey number', () => {
    expect(playerKey(1, people)).toBe(playerKey(2, people));
    expect(playerKey(3, people)).toBe(playerKey(4, people));
  });

  it('never matches a jersey number with a number for the match or another team', () => {
    expect(playerKey(5, people)).not.toBe(playerKey(3, people));
    expect(playerKey(6, people)).not.toBe(playerKey(3, people));
  });

  it('has none for a track without identity', () => {
    expect([playerKey(7, people), playerKey(null, people), playerKey(99, people)]).toEqual([null, null, null]);
  });
});

describe('initials', () => {
  it('takes a letter a word', () => {
    expect(initials(['Simon', 'jean-luc', 'Anne Marie Dupont'])).toEqual(
      new Map([
        ['Simon', 'S'],
        ['jean-luc', 'JL'],
        ['Anne Marie Dupont', 'AMD'],
      ]),
    );
  });

  it('parts names sharing them with more letters, only as many as they need', () => {
    expect(initials(['Mathis', 'Mila', 'Marie', 'Paul'])).toEqual(
      new Map([
        ['Mathis', 'Mat'],
        ['Mila', 'Mi'],
        ['Marie', 'Mar'],
        ['Paul', 'P'],
      ]),
    );
  });

  it('takes them from the word that parts the names, never a whole first word they share', () => {
    expect(initials(['Jean Dupont', 'Jean Durand', 'Paul Martin', 'Pierre Martin'])).toEqual(
      new Map([
        ['Jean Dupont', 'JDup'],
        ['Jean Durand', 'JDur'],
        ['Paul Martin', 'PaM'],
        ['Pierre Martin', 'PiM'],
      ]),
    );
  });

  it('leaves its plain initials to a name another one starts with', () => {
    expect(initials(['Marie L', 'Marie Lou', 'Jo', 'Joe'])).toEqual(
      new Map([
        ['Marie L', 'ML'],
        ['Marie Lou', 'MLo'],
        ['Jo', 'J'],
        ['Joe', 'Joe'],
      ]),
    );
  });

  it('gives a name repeated one mark, keeps its accents and skips an empty one', () => {
    expect(initials(['Élodie', 'Élodie', ' '])).toEqual(new Map([['Élodie', 'É']]));
  });
});

describe('playerMarks', () => {
  const player = (team: 1 | 2, number: number | null, name: string | null, jersey: number | null = null) => ({ team, number, name, jersey });

  it('shows the jersey, else initials, else the number for the match', () => {
    const marks = playerMarks({ 0: player(1, 1, 'Noé', 10), 1: player(1, 2, 'Simon'), 2: player(1, 3, null), 3: player(1, null, null), 4: player(1, 4, null, 7) });
    expect(marks).toEqual({ 0: '10', 1: 'S', 2: '3', 3: null, 4: '7' });
  });

  it('shows the number of a name made of one, which parts no initials', () => {
    const marks = playerMarks({
      0: player(1, 1, 'Joueur 1'),
      1: player(1, 10, 'Joueur 10'),
      2: player(1, 14, 'Joueur 14'),
      3: player(1, 6, 'Joueur 6'),
      4: player(1, 2, 'Jules'),
      5: player(1, 3, 'Joueur 7', 9),
    });
    expect(marks).toEqual({ 0: '1', 1: '10', 2: '14', 3: '6', 4: 'J', 5: '9' });
  });

  it('parts initials within a team only, and not from a player with a jersey', () => {
    const marks = playerMarks({ 0: player(1, 1, 'Lison'), 1: player(1, 2, 'Lohan'), 2: player(2, 3, 'Lea'), 3: player(1, 4, 'Lucie', 5) });
    expect(marks).toEqual({ 0: 'Li', 1: 'Lo', 2: 'L', 3: '5' });
  });
});
