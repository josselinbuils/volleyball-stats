import { describe, expect, it } from 'vitest';
import { filmKey } from './films';

describe('filmKey', () => {
  it('tells apart two players of the same name on both teams', () => {
    expect(filmKey(['1:Tom', '2:Tom', 'Ana'], 'Tom', 2)).toBe('2:Tom');
    expect(filmKey(['1:Tom', '2:Tom', 'Ana'], 'Ana', 1)).toBe('Ana');
    expect(filmKey(['Ana'], 'Bob', 1)).toBeUndefined();
  });
});
