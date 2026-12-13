import { describe, expect, it } from 'vitest';
import { listedAt, railAt, scrolledTo, shiftOf, tickStep, viewAt, zoomed } from '@/components/Review/helpers/timeline';

describe('tickStep', () => {
  it('spaces the labels at least 64 px apart, the longest step past it', () => {
    expect(tickStep(0.2)).toBe(600);
    expect(tickStep(1)).toBe(120);
    expect(tickStep(40)).toBe(2);
    expect(tickStep(0.01)).toBe(900);
  });
});

describe('shiftOf', () => {
  it('measures the move of the first row listed on both sides', () => {
    const before = new Map([
      ['r1', 0],
      ['r2', 450],
      ['t5', 490],
    ]);

    const seen = { top: 0, bottom: 600 };
    const after = new Map([
      ['r2', 0],
      ['t5', 40],
      ['r3', 90],
    ]);

    expect(shiftOf(before, after, seen)).toBe(-450);
    expect(shiftOf(before, new Map([['r9', 0]]), seen)).toBe(0);
  });

  it('holds what was seen in place, the rally just opened first', () => {
    const before = new Map([
      ['r1', 0],
      ['r2', 300],
      ['r3', 360],
    ]);
    const after = new Map([
      ['r1', 0],
      ['r2', 60],
      ['r3', 130],
    ]);

    expect(shiftOf(before, after, { top: 200, bottom: 800 })).toBe(-240);
    expect(shiftOf(before, after, { top: 200, bottom: 800 }, 'r3')).toBe(-230);
    expect(shiftOf(before, after, { top: 200, bottom: 350 }, 'r3')).toBe(-240);
    expect(shiftOf(before, after, { top: 900, bottom: 1200 })).toBe(0);
  });
});

describe('zoomed', () => {
  it('stays between the whole match and the closest zoom', () => {
    expect(zoomed(1, 2, 0.5, 40)).toBe(2);
    expect(zoomed(1, 0.1, 0.5, 40)).toBe(0.5);
    expect(zoomed(30, 2, 0.5, 40)).toBe(40);
  });

  it("reaches a row's top at its time", () => {
    const rows = [
      { at: 10, top: 0, bottom: 20 },
      { at: 20, top: 40, bottom: 60 },
    ];

    expect(railAt([], 5)).toBe(0);
    expect(railAt(rows, 5)).toBe(0);
    expect(railAt(rows, 10)).toBe(0);
    expect(railAt(rows, 15)).toBe(20);
    expect(railAt(rows, 20)).toBe(60);
    expect(railAt(rows, 25)).toBe(60);
  });

  it("passes a row whose time comes after the next row's", () => {
    const rows = [
      { at: 0, top: 0, bottom: 20 },
      { at: 12, top: 100, bottom: 120 },
      { at: 10, top: 140, bottom: 160 },
      { at: 20, top: 240, bottom: 260 },
    ];

    expect(railAt(rows, 5)).toBe(50);
    expect(railAt(rows, 10)).toBe(140);
    expect(railAt(rows, 15)).toBe(190);
  });
});

describe('viewAt', () => {
  const rows = [
    { at: 10, top: 0, bottom: 40 },
    { at: 20, top: 100, bottom: 140 },
    { at: 60, top: 200, bottom: 240 },
  ];

  it('gives the moments at the top and the bottom of what is seen, as the rail places them', () => {
    expect(viewAt(rows, 50, 150)).toEqual({ from: 15, to: 40 });
    expect(railAt(rows, 15)).toBe(50);
    expect(railAt(rows, 40)).toBe(150);
  });

  it('stops at the first and last rows', () => {
    expect(viewAt(rows, -20, 900)).toEqual({ from: 10, to: 60 });
    expect(viewAt([], 0, 100)).toBeNull();
  });
});

describe('scrolledTo', () => {
  it('moves the bar no further than needed', () => {
    expect(scrolledTo(100, 600, 200, 300)).toBe(100);
    expect(scrolledTo(100, 600, 50, 150)).toBe(34);
    expect(scrolledTo(100, 600, 700, 800)).toBe(216);
  });

  it('centres on a part wider than the bar', () => {
    expect(scrolledTo(0, 600, 1000, 3000)).toBe(1700);
  });
});

describe('listedAt', () => {
  const groups = (first: number, last: number, height = 500) => Array.from({ length: last - first + 1 }, (_, i) => ({ k: first + i, top: i * height, bottom: (i + 1) * height }));

  it('lists more rallies at the edge come near, up to the match ends', () => {
    expect(listedAt(groups(50, 54), 1000, 1800, 120)).toEqual({ first: 50, last: 66 });
    expect(listedAt(groups(50, 54), 700, 1400, 120)).toEqual({ first: 38, last: 54 });
    expect(listedAt(groups(0, 4), 0, 700, 5)).toBeUndefined();
    expect(listedAt(groups(2, 9), 0, 700, 120)).toEqual({ first: 0, last: 8 });
  });

  it('drops those far from what is seen, never near enough to list them again', () => {
    expect(listedAt(groups(10, 29), 100, 800, 120)).toEqual({ first: 0, last: 16 });
    expect(listedAt(groups(6, 16), 2100, 2800, 120)).toBeUndefined();
  });

  it('changes nothing far from both edges', () => {
    expect(listedAt(groups(10, 29), 4000, 4700, 120)).toBeUndefined();
    expect(listedAt([], 0, 700, 120)).toBeUndefined();
  });
});
