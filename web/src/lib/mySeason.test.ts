import { describe, expect, it } from 'vitest';
import { seasonKey } from '@/lib/mySeason';

describe('seasonKey', () => {
  it("follows a match's player by name, else jersey, without their team's side", () => {
    expect(seasonKey('1:name Léa')).toBe('name Léa');
    expect(seasonKey('2:jersey 7')).toBe('jersey 7');
    expect(seasonKey('1:number 3')).toBeNull();
  });
});
