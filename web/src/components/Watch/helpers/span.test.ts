import { describe, expect, it } from 'vitest';
import type { Rally } from '@/lib/match';
import { broadcastClips } from '@/components/Watch/helpers/director';
import { span } from '@/components/Watch/helpers/span';

describe('span', () => {
  const rally = (start: number, end: number) => ({ start, end }) as Rally;

  it('allows the whole video with every set', () => {
    expect(span([rally(10, 20)], true, 600)).toEqual({ start: 0, end: 600 });
  });

  it('allows a set from a touch clip before its first serve to its last score told and replayed', () => {
    expect(span([rally(100, 110), rally(300, 320)], false, 600)).toEqual({ start: 98, end: 332.5 });
    expect(span([rally(1, 5), rally(595, 599)], false, 600)).toEqual({ start: 0, end: 600 });
  });

  it('stops before the next set’s first rally when the breaks were cut, and starts after the last one before', () => {
    const every = [rally(90, 95), rally(100, 110), rally(300, 320), rally(326, 330)];
    expect(span(every.slice(1, 3), false, 600, every)).toEqual({ start: 98, end: 325 });
    expect(span(every.slice(1, 3), false, 600, [rally(97, 99), ...every.slice(1)])).toEqual({ start: 99, end: 325 });
  });

  it('holds the whole broadcast of a set, which ends by itself', () => {
    const every = [rally(100, 110), rally(300, 320), rally(326, 330)].map((r, i) => ({ ...r, i, set: i < 2 ? 1 : 2, contacts: [] }) as unknown as Rally);
    const shown = every.slice(0, 2);
    const { end } = span(shown, false, 600, every);
    expect(broadcastClips(shown, new Map(), 600, [], every).every((c) => c.end <= end)).toBe(true);
  });
});
