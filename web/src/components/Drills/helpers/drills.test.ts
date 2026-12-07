import { describe, expect, it } from 'vitest';
import { CAUSES } from '@/components/Coach/helpers/coach';
import { DRILLS, drillsOf, skillOf } from '@/components/Drills/helpers/drills';
import en from '@/locales/en.json';
import fr from '@/locales/fr.json';

describe('drills', () => {
  it('has two drills or more for every cause of the coach', () => {
    for (const cause of CAUSES) {
      expect(drillsOf(cause).length, cause).toBeGreaterThanOrEqual(2);
    }
  });

  it('names and explains every drill in both languages', () => {
    for (const items of [fr.drills.items, en.drills.items] as Record<string, Record<string, string>>[]) {
      expect(Object.keys(items).sort()).toEqual(DRILLS.map((d) => d.id).sort());
      for (const d of DRILLS) {
        expect(Object.keys(items[d.id]).sort(), d.id).toEqual(['how', 'key', 'name']);
      }
    }
  });

  it('keeps every diagram on the court and its run-off', () => {
    for (const { id, diagram } of DRILLS) {
      if (!diagram) {
        continue;
      }
      const points = [...diagram.players, ...(diagram.feeders ?? []), ...[...(diagram.balls ?? []), ...(diagram.runs ?? [])].flat()];
      for (const [x, y] of points) {
        expect(Math.abs(x) <= 10.5 && Math.abs(y) <= 5, id).toBe(true);
      }
    }
  });

  it("trains a match page's thing to work on, never a strength", () => {
    expect(skillOf({ key: 'poorPasses' })).toBe('reception');
    expect(skillOf({ key: 'digOver' })).toBe('defense');
    expect(skillOf({ key: 'topScorer' })).toBeNull();
  });
});
