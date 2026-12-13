/** A part of the match, in seconds. */
export type View = { from: number; to: number };

/** The moment each row is reached: a rally's first touch can light up before its header, reached by the time the next row is. */
function reached(rows: { at: number }[]): number[] {
  const ats = rows.map((r) => r.at);
  for (let i = ats.length - 2; i >= 0; i--) {
    ats[i] = Math.min(ats[i], ats[i + 1]);
  }
  return ats;
}

/** Where `now` falls on a list's rail, in pixels: it reaches a row's top at `at`, the moment the row
 * becomes active (in order), and the last row's bottom past it. */
export function railAt(rows: { at: number; top: number; bottom: number }[], now: number): number {
  if (!rows.length) {
    return 0;
  }
  const ats = reached(rows);
  const next = ats.findIndex((at) => at > now);
  if (next === 0) {
    return rows[0].top;
  }
  if (next < 0) {
    return rows[rows.length - 1].bottom;
  }
  const [a, b] = [rows[next - 1], rows[next]];
  return a.top + ((b.top - a.top) * (now - ats[next - 1])) / (ats[next] - ats[next - 1]);
}

/** The part of the match a list shows from `top` to `bottom`, in pixels: the rail's moments there (`railAt` the other way round). */
export function viewAt(rows: { at: number; top: number }[], top: number, bottom: number): View | null {
  if (!rows.length) {
    return null;
  }
  const ats = reached(rows);
  const timeAt = (y: number) => {
    const next = rows.findIndex((r) => r.top > y);
    if (next <= 0) {
      return next ? ats[ats.length - 1] : ats[0];
    }
    const [a, b] = [rows[next - 1], rows[next]];
    return ats[next - 1] + ((ats[next] - ats[next - 1]) * (y - a.top)) / (b.top - a.top);
  };
  return { from: timeAt(top), to: timeAt(bottom) };
}

/** Where a bar `width` wide scrolled to `left` goes to show `from` to `to`, in pixels: no further than needed, centred on one wider than it. */
export function scrolledTo(left: number, width: number, from: number, to: number, margin = 16): number {
  if (to - from + 2 * margin > width) {
    return (from + to - width) / 2;
  }
  return Math.min(from - margin, Math.max(to + margin - width, left));
}

/** A row's place in its list: a stuck rally header's offsetTop follows the scroll, so its own comes from the row after it. */
export function topOf(row: HTMLElement): number {
  const next = row.nextElementSibling as HTMLElement | null;
  if (!next || !row.classList.contains('sticky')) {
    return row.offsetTop;
  }
  return topOf(next) - parseFloat(getComputedStyle(row.parentElement!).rowGap) - row.offsetHeight;
}

/** How far the rows listed both `before` and `after` (their tops by key) moved, as one `seen` did (what the list showed
 * before): `opened` first, the rally just opened, else the first of them, else the first still listed; 0 with none. */
export function shiftOf(before: Map<string, number>, after: Map<string, number>, seen: { top: number; bottom: number }, opened?: string): number {
  const still = [...after.keys()].filter((key) => before.has(key));
  const inView = still.filter((key) => before.get(key)! >= seen.top && before.get(key)! < seen.bottom);
  const key = opened !== undefined && inView.includes(opened) ? opened : (inView[0] ?? still[0]);
  return key === undefined ? 0 : after.get(key)! - before.get(key)!;
}

/** The steps between the time labels, in seconds. */
const STEPS = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900];

/** The shortest step putting `gap` pixels or more between two labels at `scale` pixels a second. */
export function tickStep(scale: number, gap = 64): number {
  return STEPS.find((s) => s * scale >= gap) ?? STEPS[STEPS.length - 1];
}

/** `scale` times `factor`, within `fit` (the whole match in view) and `max` pixels a second. */
export function zoomed(scale: number, factor: number, fit: number, max: number): number {
  return Math.min(max, Math.max(fit, scale * factor));
}

// The list's edge nearer than this to what is seen lists more rallies, those further than that leave it, in pixels.
const MORE_PX = 800;
const KEEP_PX = 2400;
const MORE_RALLIES = 12;

/** The rallies to list as the user scrolls: of those listed (`groups`, in order, at their place), the ones near what is
 * seen (`top` to `bottom`), and more at an edge come near, of the match's `count`; undefined with nothing to add. */
export function listedAt(groups: { k: number; top: number; bottom: number }[], top: number, bottom: number, count: number): { first: number; last: number } | undefined {
  const near = groups.filter((g) => g.bottom >= top - KEEP_PX && g.top <= bottom + KEEP_PX);
  if (!near.length) {
    return undefined;
  }
  const [a, b] = [near[0], near[near.length - 1]];
  const up = a.k > 0 && a.top > top - MORE_PX;
  const down = b.k < count - 1 && b.bottom < bottom + MORE_PX;
  return up || down ? { first: Math.max(0, a.k - (up ? MORE_RALLIES : 0)), last: Math.min(count - 1, b.k + (down ? MORE_RALLIES : 0)) } : undefined;
}
