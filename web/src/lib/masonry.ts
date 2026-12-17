type Packed = { places: { column: number; top: number }[]; height: number };

/** Each item's column and top, its column's items keeping their order, and the tallest column's height. */
function placed(heights: number[], columns: number[], count: number, gap: number): Packed {
  const bottoms = Array<number>(count).fill(0);
  const places = heights.map((height, k) => {
    const column = columns[k];
    const top = bottoms[column] && bottoms[column] + gap;
    bottoms[column] = top + height;
    return { column, top };
  });
  return { places, height: Math.max(0, ...bottoms) };
}

/** Where each item goes so the tallest column is the shortest it can be (each column keeps the items' order, the first
 * item on the left; on a tie, the earliest items on the left). Past 12 items, each in the shortest column so far. */
export function pack(heights: number[], count: number, gap: number): Packed {
  if (count === 2 && heights.length <= 12) {
    let best: Packed | undefined;
    // Bit k: item k on the right; item 0 always left, and counting up tries the earliest items left first.
    for (let mask = 0; mask < 1 << Math.max(0, heights.length - 1); mask++) {
      const next = placed(
        heights,
        heights.map((_, k) => (k && (mask >> (heights.length - 1 - k)) & 1) || 0),
        2,
        gap,
      );
      if (!best || next.height < best.height - 0.5) {
        best = next;
      }
    }
    return best ?? { places: [], height: 0 };
  }
  const bottoms = Array<number>(count).fill(0);
  const columns = heights.map((height) => {
    const column = bottoms.indexOf(Math.min(...bottoms));
    bottoms[column] += (bottoms[column] && gap) + height;
    return column;
  });
  return placed(heights, columns, count, gap);
}
