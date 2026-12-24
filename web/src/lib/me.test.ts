import { describe, expect, it, vi } from 'vitest';
import { linked, myLink, recognise, teamOf } from '@/lib/me';

vi.mock('@/lib/match', () => ({ match: {} }));
vi.mock('@/helpers/roster', () => ({ roster: () => [] }));

describe('myLink', () => {
  it("names the player in the page's address, on their section, and is read back", () => {
    const link = myLink('2:name Léa Martin', 'https://club.example/stats/avia-vs-aspom/?v=3#video');

    expect(link).toBe('https://club.example/stats/avia-vs-aspom/?v=3&me=2%3Aname+L%C3%A9a+Martin#mine');
    expect(linked(new URL(link).search)).toBe('2:name Léa Martin');
  });

  it('replaces the player a link already names', () => {
    expect(linked(new URL(myLink('1:jersey 7', 'https://club.example/m/?me=2%3Aname+L%C3%A9a')).search)).toBe('1:jersey 7');
  });

  it('is the page without the video, from its copy with it too', () => {
    expect(myLink('1:jersey 7', 'https://club.example/m/video/?v=3#stats')).toBe('https://club.example/m/?v=3&me=1%3Ajersey+7#mine');
  });

  it('names no one in a plain address', () => {
    expect(linked('?v=3')).toBeNull();
  });
});

describe('teamOf', () => {
  it("is a player's team, or the team a viewer picked alone", () => {
    expect([teamOf('2:name Léa'), teamOf('1'), teamOf('none'), teamOf(null)]).toEqual([2, 1, null, null]);
  });
});

describe('recognise', () => {
  const known = ['1:name Léa', '1:jersey 7', '2:name Tom', '2:jersey 7'];

  it("takes the link's player first, then who the device kept", () => {
    expect(recognise(known, '2:name Tom', '1:name Léa', null)).toBe('2:name Tom');
    expect(recognise(known, null, '1:name Léa', 'name Tom')).toBe('1:name Léa');
  });

  it('keeps a team picked alone', () => {
    expect(recognise(known, null, '2', null)).toBe('2');
  });

  it('counts a player the match has no more for nothing', () => {
    expect(recognise(known, '1:name Gone', '2:name Gone', null)).toBeNull();
    expect(recognise(known, '1:name Gone', '1:name Léa', null)).toBe('1:name Léa');
  });

  it('knows a viewer by the name they gave on another match, when one player bears it', () => {
    expect(recognise(known, null, null, 'name Tom')).toBe('2:name Tom');
    // A jersey number is the other team's too, and two players of a name are either.
    expect(recognise(known, null, null, 'jersey 7')).toBeNull();
    expect(recognise([...known, '1:name Tom'], null, null, 'name Tom')).toBeNull();
  });

  it('leaves alone a viewer who said they are no one', () => {
    expect(recognise(known, null, 'none', 'name Tom')).toBeNull();
    expect(recognise(known, '2:name Tom', 'none', null)).toBe('2:name Tom');
  });
});
