import { describe, expect, it, vi } from 'vitest';
import { linked, myLink } from '@/lib/me';

vi.mock('@/lib/match', () => ({ match: {} }));

describe('myLink', () => {
  it("names the player in the page's address, on their section, and is read back", () => {
    const link = myLink('2:name Léa Martin', 'https://club.example/stats/avia-vs-aspom/?v=3#video');

    expect(link).toBe('https://club.example/stats/avia-vs-aspom/?v=3&me=2%3Aname+L%C3%A9a+Martin#mine');
    expect(linked(new URL(link).search)).toBe('2:name Léa Martin');
  });

  it('replaces the player a link already names', () => {
    expect(linked(new URL(myLink('1:jersey 7', 'https://club.example/m/?me=2%3Aname+L%C3%A9a')).search)).toBe('1:jersey 7');
  });

  it('names no one in a plain address', () => {
    expect(linked('?v=3')).toBeNull();
  });
});
