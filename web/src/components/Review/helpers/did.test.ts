import { describe, expect, it } from 'vitest';
import { SINCE_MAX_S, tracker } from '@/components/Review/helpers/did';

describe('tracker', () => {
  it('says what each fix cost since the last fix or pause, by the input used', () => {
    const d = tracker();
    d.input('key', 1_000_000);
    d.video('pause', 12.345, undefined, 1_000_000);
    d.fix('type', 341, { frame: 1200, was: 'attack', to: 'relance' }, 1_004_000);
    d.input('mouse', 1_009_000);
    d.fix('player', null, { was: '' }, 1_010_500);
    d.fix('add', 400, {}, 1_010_500 + (SINCE_MAX_S + 50) * 1000);
    expect(d.take(2_000_000)).toEqual([
      { t: 1000, act: 'video', what: 'pause', at: 12.35 },
      { t: 1004, act: 'fix', what: 'type', by: 'key', frame: 1200, was: 'attack', to: 'relance', since: 4, rally: 341 },
      { t: 1010.5, act: 'fix', what: 'player', by: 'mouse', since: 6.5 },
      { t: 1360.5, act: 'fix', what: 'add', by: 'mouse', since: SINCE_MAX_S, rally: 400 },
    ]);
    expect(d.take(2_000_000)).toEqual([]);
  });

  it('merges a burst of seeks into one, kept until it ends', () => {
    const d = tracker();
    d.input('key', 1000);
    d.seek(10, 10.02, 1000);
    d.seek(10.02, 10.04, 1400);
    d.seek(10.04, 10.06, 2000);
    expect(d.take(2500)).toEqual([]);
    expect(d.take(3000)).toEqual([{ t: 1, act: 'video', what: 'seek', from: 10, at: 10.06, n: 3 }]);
    d.input('mouse', 10_000);
    d.seek(20, 5, 10_000);
    d.video('play', 5, undefined, 10_200);
    expect(d.take(10_300).map((x) => x.what)).toEqual(['seek', 'play']);
    d.seek(5, 8, 11_000);
    expect(d.take(11_100, true)).toEqual([{ t: 11, act: 'video', what: 'seek', from: 5, at: 8 }]);
  });

  it('leaves out what the page does by itself', () => {
    const d = tracker();
    d.input('mouse', 0);
    d.video('rate', 3, 0.5, 5000);
    d.seek(9, 2, 6000);
    d.video('play', 2, undefined, 7000);
    expect(d.take(8000, true)).toEqual([]);
    d.input('mouse', 9000);
    d.video('rate', 3, 0.5, 9000);
    d.video('rate', 3, 0.5, 9000);
    expect(d.take(9500).length).toBe(1);
  });
});
