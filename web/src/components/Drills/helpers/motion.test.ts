import { describe, expect, it } from 'vitest';
import { DRILLS } from '@/components/Drills/helpers/drills';
import { beats } from '@/components/Drills/helpers/motion';

const order = (id: string) => beats(DRILLS.find((d) => d.id === id)!.diagram!).map((b) => [b.balls, b.runs]);

describe('beats', () => {
  it('plays every ball and every run once', () => {
    for (const { diagram } of DRILLS.filter((d) => d.diagram)) {
      const all = beats(diagram!);
      expect(all.flatMap((b) => b.balls).sort()).toEqual((diagram!.balls ?? []).map((_, k) => k));
      expect(all.flatMap((b) => b.runs).sort()).toEqual((diagram!.runs ?? []).map((_, k) => k));
      expect(all.every((b) => b.seconds > 0)).toBe(true);
    }
  });

  it('runs a player to the ball as it comes', () => {
    expect(order('setMoving')).toEqual([
      [[0], [0]],
      [[1], []],
    ]);
    expect(order('callIt')).toEqual([[[0], [0]]]);
  });

  it('runs the hitter in before the attacks', () => {
    expect(order('attackAim')).toEqual([
      [[], [0]],
      [[0], []],
      [[1], []],
      [[2], []],
    ]);
  });

  it('plays the other runs after the balls, a player one way then the other', () => {
    expect(order('passFootwork')).toEqual([
      [[0], [0]],
      [[1], []],
      [[], [1]],
    ]);
    expect(order('blockMove')).toEqual([
      [[], [0]],
      [[], [1]],
    ]);
    expect(order('rotations')).toEqual([[[], [0, 1]]]);
  });

  it('has nothing to play for a still drill', () => {
    expect(order('blockHeld')).toEqual([]);
  });
});
