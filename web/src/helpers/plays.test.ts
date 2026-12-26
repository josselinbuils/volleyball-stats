import { describe, expect, it } from 'vitest';
import cases from '../../../tests/set_ends.json';
import type { Contact, Group, Person, Rally } from '@/lib/match';
import { duos, endsSet, longestRally, scoringTouch, serveRun, setWon, targetOf } from '@/helpers/plays';

describe('plays', () => {
  const people: Record<string, Person> = {
    1: { team: 1, number: 1, jersey: null, name: 'Alex' },
    2: { team: 1, number: 2, jersey: null, name: 'Sam' },
    // A second identity of the same player.
    3: { team: 1, number: 3, jersey: null, name: 'Alex' },
    4: { team: 2, number: 4, jersey: null, name: 'Noa' },
  };
  const ALEX = '1:name Alex';

  function touch(rally: number, type: Contact['type'], person: number | null, result: Contact['result'] = 'play', g: Group = 1): Contact {
    return { i: 0, t: rally * 10, type, g, team: g, side: 'left', rally, set: 1, x: null, y: null, zone: null, result, person, player: null, name: null };
  }

  function rally(i: number, contacts: Contact[], score: [number, number], winner: Group = 1, set = 1): Rally {
    return { i, start: i * 10, end: i * 10 + 5, set, left: 1, flipped: false, winner, score, contacts };
  }

  describe('duos', () => {
    it('finds who set whom, whatever the identity, most attacks first', () => {
      const contacts = [touch(0, 'set', 2), touch(0, 'attack', 1, 'point'), touch(1, 'set', 2), touch(1, 'attack', 3), touch(2, 'set', 1), touch(2, 'attack', 2)];
      expect(duos(contacts, ALEX, people)).toEqual([{ person: 2, fromThem: [contacts[1], contacts[3]], fromMe: [contacts[5]] }]);
    });

    it('needs the set right before the attack, in the rally and the team', () => {
      const contacts = [touch(0, 'set', 2), touch(1, 'attack', 1), touch(2, 'set', 4, 'play', 2), touch(2, 'attack', 1), touch(3, 'dig', 2), touch(3, 'attack', 1)];
      expect(duos(contacts, ALEX, people)).toEqual([]);
    });

    it('reads past the ball brushing the net between the set and the attack', () => {
      const contacts = [touch(0, 'set', 2), touch(0, 'net', null), touch(0, 'attack', 1)];
      expect(duos(contacts, ALEX, people)).toEqual([{ person: 2, fromThem: [contacts[2]], fromMe: [] }]);
    });

    it('leaves out setting oneself', () => {
      expect(duos([touch(0, 'set', 1), touch(0, 'attack', 3)], ALEX, people)).toEqual([]);
    });
  });

  describe('serveRun', () => {
    it("finds the longest run, its scores the server's team first", () => {
      const rallies = [
        rally(0, [touch(0, 'serve', 1)], [1, 0]),
        rally(1, [touch(1, 'serve', 1)], [2, 0]),
        rally(2, [touch(2, 'serve', 1)], [2, 1], 2),
        rally(3, [touch(3, 'serve', 3)], [3, 1]),
        rally(4, [touch(4, 'serve', 3)], [4, 1]),
        rally(5, [touch(5, 'serve', 1)], [5, 1]),
      ];
      expect(serveRun(rallies, ALEX, people)).toEqual({ rallies: [3, 4, 5], from: [2, 1], to: [5, 1] });
    });

    it('goes through a rally to replay', () => {
      const rallies = [rally(0, [touch(0, 'serve', 1)], [1, 0]), { ...rally(1, [touch(1, 'serve', 1)], [1, 0]), redo: true }, rally(2, [touch(2, 'serve', 1)], [2, 0])];
      expect(serveRun(rallies, ALEX, people)?.rallies).toEqual([0, 2]);
    });

    it('needs 2 points', () => {
      expect(serveRun([rally(0, [touch(0, 'serve', 1)], [1, 0])], ALEX, people)).toBeNull();
    });

    it('ends with its set', () => {
      const rallies = [rally(0, [touch(0, 'serve', 1)], [24, 22]), rally(1, [touch(1, 'serve', 1)], [25, 22]), { ...rally(2, [touch(2, 'serve', 1)], [1, 0]), set: 2 }];
      expect(serveRun(rallies, ALEX, people)).toEqual({ rallies: [0, 1], from: [0, 0], to: [25, 22] });
    });
  });

  describe('scoringTouch', () => {
    it('takes a last touch scoring, or an attack the other team then lost', () => {
      const ace = touch(0, 'serve', 1, 'point');
      expect(scoringTouch(rally(0, [ace], [1, 0]))).toBe(ace);
      const attack = touch(1, 'attack', 1, 'point');
      expect(scoringTouch(rally(1, [attack, touch(1, 'dig', 4, 'error', 2)], [1, 0]))).toBe(attack);
    });

    it('takes none for a plain fault', () => {
      expect(scoringTouch(rally(0, [touch(0, 'attack', 1), touch(0, 'dig', 4, 'error', 2)], [1, 0]))).toBeUndefined();
    });
  });

  describe('longestRally', () => {
    it('takes the most touches, then the longest', () => {
      const short = rally(0, [touch(0, 'serve', 1), touch(0, 'pass', 2)], [1, 0]);
      const long = { ...rally(1, [touch(1, 'serve', 1), touch(1, 'pass', 2)], [2, 0]), end: 99 };
      expect(longestRally([short, long, rally(2, [touch(2, 'serve', 1)], [3, 0])])).toBe(long);
    });

    it('leaves out a rally with no score', () => {
      expect(longestRally([{ ...rally(0, [touch(0, 'serve', 1)], [1, 0]), score: null }])).toBeUndefined();
    });
  });
});

describe('the end of a set', () => {
  // The same cases as the films and the voice (test_points.py).
  it.each(cases as { set: number; given: string | null; score: [number, number]; target: number; ends: boolean }[])('is the same here as in Python: %j', ({ set, given, score, target, ends }) => {
    const scores = [...Array<null>(set - 1).fill(null), given];
    expect(targetOf(set, given)).toBe(target);
    expect(endsSet([{ set, score }], 0, scores)).toBe(ends);
  });

  it('is told by the next set', () => {
    expect(endsSet([{ set: 1, score: [24, 22] }, { set: 2, score: [1, 0] }], 0)).toBe(true);
  });

  // The same cases as the voice's (test_points.py).
  it('gives the set to who won it on the given score, whoever took the last point', () => {
    const next = { set: 2, score: [1, 0] as [number, number], winner: 1 as const };
    const last = { set: 1, score: [12, 26] as [number, number], winner: 2 as const };
    expect(setWon([last, next], 0, ['25-12'])).toEqual({ winner: 1, score: [25, 12] });
    expect(setWon([last, next], 0)).toEqual({ winner: 2, score: [12, 26] });
    expect(setWon([last, next], 1, ['25-12'])).toBeNull();
    expect(setWon([{ ...last, winner: 1 }, next], 0)).toBeNull();
  });
});
