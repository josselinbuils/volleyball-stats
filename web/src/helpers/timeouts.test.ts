import { expect, it } from 'vitest';
import { shownTimeouts } from '@/helpers/timeouts';

const rallies = [
  { start: 2, end: 10 },
  { start: 14, end: 20 },
];

it('shows a timeout cut out of a copy between the rallies around it', () => {
  expect(shownTimeouts([{ start: 12, end: 12, team: 1 }], rallies)).toEqual([{ start: 10, end: 14, team: 1 }]);
});

it('leaves a whole timeout, and one no rally follows', () => {
  const whole = [
    { start: 11, end: 41, team: 2 as const },
    { start: 21, end: 21, team: null },
  ];
  expect(shownTimeouts(whole, rallies)).toEqual(whole);
});
