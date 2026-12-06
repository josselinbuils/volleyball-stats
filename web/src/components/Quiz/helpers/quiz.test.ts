import { describe, expect, it, vi } from 'vitest';
import type { Contact, Person, Rally } from '@/lib/match';
vi.mock('@/lib/match', () => ({ match: { defense: null } }));

import { attacksOf, onCourt, points, roundOf } from '@/components/Quiz/helpers/quiz';

describe('quiz', () => {
  const people: Record<string, Person> = {
    1: { team: 1, number: 1, jersey: null, name: null },
    2: { team: 1, number: 2, jersey: null, name: null },
    5: { team: 2, number: 5, jersey: null, name: null },
    6: { team: 2, number: 6, jersey: null, name: null },
    7: { team: 2, number: 7, jersey: null, name: null },
  };

  const touch = (t: number, type: Contact['type'], person: number, extra: Partial<Contact> = {}): Contact => {
    const g = people[person].team;
    return { i: 0, t, type, g, team: g, side: g === 1 ? 'left' : 'right', rally: 0, set: 1, x: 0, y: 0, zone: null, result: 'play', person, player: null, name: null, ...extra };
  };
  // Team 2's defenders: 5 in 6 and 6 in 1 at the back, 7 in 3 at the net.
  const defense = [5, 7, 0.4, 6, 6, 6, 2.5, 1, 7, 0.5, 0, 3];
  const attack = (t: number) => touch(t, 'attack', 2, { hit: [-2, 3], block: 2, defense });
  const rally = (i: number, contacts: Contact[]) => ({ i, start: 0, end: 9, set: 1, left: 1, flipped: false, winner: 1, contacts }) as Rally;

  it('puts a place of the defenders on their half of the court', () => {
    expect(onCourt([7, 1], 1)).toEqual({ x: 7, y: -1 });
    expect(onCourt([7, 1], -1)).toEqual({ x: -7, y: 1 });
  });

  it('asks the attacks after their own team set, with the back row', () => {
    const found = attacksOf([rally(0, [touch(1, 'pass', 1), touch(2, 'set', 1), attack(3)])], people);
    expect(found).toHaveLength(1);
    expect(found[0]).toMatchObject({ g: 2, s: 1, side: 'right', block: 2 });
    expect(found[0].choices).toEqual([
      { position: 6, person: 5, played: { x: 7, y: -0.4 } },
      { position: 1, person: 6, played: { x: 6, y: -2.5 } },
    ]);
    // No set before it, or one too long before.
    expect(attacksOf([rally(0, [touch(1, 'pass', 1), attack(2)])], people)).toEqual([]);
    expect(attacksOf([rally(0, [touch(1, 'set', 1), attack(5)])], people)).toEqual([]);
  });

  it('takes one attack per rally, in match order, the system placing its defender', () => {
    const attacks = attacksOf([rally(0, [touch(1, 'set', 1), attack(2), touch(3, 'set', 1), attack(4)]), rally(1, [touch(11, 'set', 1), attack(12)])], people);
    const round = roundOf(
      attacks,
      10,
      (_side, _block, position) => (position === 6 ? [7, 0] : [6, 2.5]),
      () => 0,
    );
    expect(round.map((q) => q.rally.i)).toEqual([0, 1]);
    expect(round[0]).toMatchObject({ position: 6, person: 5, advised: { x: 7, y: -0 } });
    expect(roundOf(attacks, 1, () => [7, 0])).toHaveLength(1);
    expect(roundOf(attacks, 10, () => null)).toEqual([]);
  });

  it('gives fewer points farther from the spot', () => {
    expect([0.5, 1.5, 2.5, 4].map(points)).toEqual([100, 60, 30, 0]);
  });
});
