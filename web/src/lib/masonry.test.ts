import { describe, expect, it } from 'vitest';
import { pack } from './masonry';

describe('pack', () => {
  it('makes the tallest column as short as it can', () => {
    // In the shortest column so far, the 600 would go under the 460: 1444 high instead of 1294.
    expect(pack([400, 450, 460, 420, 170, 600], 2, 12)).toEqual({
      places: [
        { column: 0, top: 0 },
        { column: 0, top: 412 },
        { column: 1, top: 0 },
        { column: 0, top: 874 },
        { column: 1, top: 472 },
        { column: 1, top: 654 },
      ],
      height: 1294,
    });
  });

  it('keeps the earliest items on the left on a tie', () => {
    expect(pack([100, 100], 2, 10).places).toEqual([
      { column: 0, top: 0 },
      { column: 1, top: 0 },
    ]);
  });

  it('keeps one column in order', () => {
    expect(pack([50, 60], 1, 12)).toEqual({
      places: [
        { column: 0, top: 0 },
        { column: 0, top: 62 },
      ],
      height: 122,
    });
  });

  it('is empty without items', () => {
    expect(pack([], 2, 12)).toEqual({ places: [], height: 0 });
  });
});
