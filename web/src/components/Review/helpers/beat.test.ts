import { describe, expect, it } from 'vitest';
import { BEAT_S, IDLE_S, workedRally, WAIT_IDLE_S, worked } from '@/components/Review/helpers/beat';

describe('worked', () => {
  it('counts a visible page with recent input or a video playing', () => {
    expect(worked(BEAT_S, true, 5, false, false)).toBe(BEAT_S);
    expect(worked(BEAT_S, true, IDLE_S + 1, true, false)).toBe(BEAT_S);
  });
  it('counts nothing hidden or idle', () => {
    expect(worked(BEAT_S, false, 0, true, false)).toBe(0);
    expect(worked(BEAT_S, true, IDLE_S + 1, false, false)).toBe(0);
  });
  it('counts a video looping on with no input only until the owner has gone', () => {
    expect(worked(BEAT_S, true, WAIT_IDLE_S + 1, true, false)).toBe(0);
  });
  it('counts an apply waited on, not once the owner has gone', () => {
    expect(worked(BEAT_S, true, IDLE_S + 1, false, true)).toBe(BEAT_S);
    expect(worked(BEAT_S, true, WAIT_IDLE_S + 1, false, true)).toBe(0);
  });
  it('counts a late beat (a page asleep) as three at most', () => {
    expect(worked(3600, true, 0, false, false)).toBe(3 * BEAT_S);
  });
});

describe('workedRally', () => {
  const spans = [
    { key: 100, end: 20 },
    { key: 900, end: 50 },
  ];
  it('gives the rally playing, else the next one', () => {
    expect(workedRally(spans, 5)).toBe(100);
    expect(workedRally(spans, 20.5)).toBe(100);
    expect(workedRally(spans, 30)).toBe(900);
    expect(workedRally(spans, 60)).toBeNull();
  });
});
