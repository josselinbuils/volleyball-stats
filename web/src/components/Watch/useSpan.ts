import { useMemo } from 'react';
import { match, rallies as every } from '@/lib/match';
import { useSet } from '@/lib/sets';
import { span } from '@/components/Watch/helpers/span';

/** The stretch of video the page's set allows (`span`), with a time held `within` it. */
export function useSpan() {
  const { set, rallies } = useSet();
  return useMemo(() => {
    const { start, end } = span(rallies, set === null, match.duration, every);
    return { start, end, within: (time: number) => Math.min(end, Math.max(start, time)) };
  }, [rallies, set]);
}
