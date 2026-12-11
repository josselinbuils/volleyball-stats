/** Which of the video's copies plays: the player's own pick, the 1440p one or the 720p one. */
export const QUALITIES = ['auto', 'high', 'low'] as const;
export type Quality = (typeof QUALITIES)[number];

/** The copy that plays, of the 1440p `big` one and the 720p `small` one, if any: the one picked, else by itself the small
 * one while the player is small and the big one once it is `large` (full screen, or wide). Copies not `cut` by the zoom
 * are zoomed by the page, which takes the big one's pixels. */
export function copyFor(quality: Quality, big: string | null, small: string | null, cut: boolean, large: boolean): string | null {
  if (!small || quality === 'high') {
    return big;
  }
  if (quality === 'low') {
    return small;
  }
  return cut && !large ? small : big;
}
