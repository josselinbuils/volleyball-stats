import { describe, expect, it } from 'vitest';
import type { Contact, Rally } from '@/lib/match';
import type { TFunction } from 'i18next';
import type { Format } from '@/lib/format';
import { clipLabel, contactClips, matchTime, rallyAt, rallyClips, rallyNear, rallyReported, seekable } from '@/lib/playlist';

describe('contactClips', () => {
  // The player's key is their number here.
  const touch = (t: number, type: string, g: number, rally = 0, player: number | null = null, result = 'play') => ({ t, type, g, rally, player, person: player, name: null, result }) as Contact;

  it('plays from 2 s before each touch to 1.5 s after, within the video', () => {
    const clips = contactClips([touch(1, 'serve', 1), touch(50, 'serve', 1, 3), touch(59, 'serve', 1, 4)], 60, []);
    expect(clips.map((c) => [c.start, c.end, c.rally, c.time])).toEqual([
      [0, 2.5, 0, 1],
      [48, 51.5, 3, 50],
      [57, 60, 4, 59],
    ]);
  });

  it('names the action, the team and the player only when the playlist mixes them', () => {
    expect(contactClips([touch(5, 'serve', 1), touch(9, 'serve', 1)], 60, [])[0]).toMatchObject({ type: undefined, team: undefined, player: undefined });
    expect(contactClips([touch(5, 'serve', 1), touch(9, 'attack', 1)], 60, [])[1]).toMatchObject({ type: 'attack', team: undefined });
    expect(contactClips([touch(5, 'serve', 1), touch(9, 'serve', 2, 0, 3)], 60, [])[1]).toMatchObject({ type: undefined, team: 2, player: 3 });
  });

  it('names how a touch ended when the playlist mixes the outcomes, with its action', () => {
    const t = ((key: string, o?: { n: number }) => `${key}${o?.n !== undefined ? ` ${o.n}` : ''}`) as TFunction;
    const clips = contactClips([touch(5, 'attack', 1, 0, 3, 'point'), touch(9, 'attack', 1, 1, 3)], 60, []);
    expect(clips[1]).toMatchObject({ type: 'attack', result: 'play' });
    expect(clipLabel(clips[1], t, {} as Format, (g) => `Team ${g}`)).toBe('actions.attack.play · rallyLower 2 · 0:09');
  });

  it("plays a serve's or an attack's clip past the other team's answer, whole", () => {
    const every = [touch(10, 'set', 1), touch(11, 'attack', 1), touch(12, 'dig', 2), touch(13.4, 'set', 2), touch(14, 'set', 1, 1)].map((c, i) => ({ ...c, i }));
    const clips = contactClips([every[0], every[1], every[4]], 60, every);
    expect(clips.map((c) => c.end)).toEqual([11.5, 13.5, 15.5]);
  });

  it("shows an attack its own team's fault ended as an attack alone, not defended", () => {
    const every = [touch(11, 'attack', 1), touch(11.8, 'fault', 1), touch(20, 'attack', 1, 1, null, 'point')].map((c, i) => ({ ...c, i }));
    const clips = contactClips([every[0], every[2]], 60, every);
    expect(clips.map((c) => [c.result, c.end])).toEqual([
      [undefined, 12.5],
      ['point', 21.5],
    ]);
  });

  it('names the player when the user named them', () => {
    const t = ((key: string, o?: { n: number }) => `${key}${o?.n !== undefined ? ` ${o.n}` : ''}`) as TFunction;
    const clip = contactClips([touch(1, 'serve', 1, 0, 3), { ...touch(5, 'serve', 1, 0, 4), name: 'Julie' }], 60, [])[1];
    expect(clipLabel(clip, t, {} as Format, (g) => `Team ${g}`)).toBe('Julie · rallyLower 1 · 0:05');
  });

  it('labels a touch with its action, team, player, rally and time', () => {
    const t = ((key: string, o?: { n: number }) => `${key}${o?.n !== undefined ? ` ${o.n}` : ''}`) as TFunction;
    const clip = contactClips([touch(5, 'serve', 1), touch(65, 'attack', 2, 3, 4)], 70, [])[1];
    expect(clipLabel(clip, t, {} as Format, (g) => `Team ${g}`)).toBe('types.attack · Team 2 · player 4 · rallyLower 4 · 1:05');
  });
});

describe('rallyClips', () => {
  const rallies = [
    { i: 0, start: 0.5, end: 4, contacts: [] },
    { i: 7, start: 20, end: 29.5, contacts: [] },
  ] as unknown as Rally[];

  it('plays each rally with a second around it, within the video, keeping its number', () => {
    expect(rallyClips(rallies, 30)).toEqual([
      { start: 0, end: 5, rally: 0, time: 0.5, length: 3.5 },
      { start: 19, end: 30, rally: 7, time: 20, length: 9.5 },
    ]);
  });

  it('finds the rally whose clip holds a time', () => {
    expect(rallyAt(rallies, 4.9)?.i).toBe(0);
    expect(rallyAt(rallies, 19.2)?.i).toBe(7);
    expect(rallyAt(rallies, 10)).toBeUndefined();
  });

  describe('rallyNear', () => {
    const rallies = [
      { i: 0, start: 10, end: 15 },
      { i: 1, start: 30, end: 40 },
    ];

    it('takes the rally being played, else the next one, else the last', () => {
      expect(rallyNear(rallies, 12)?.i).toBe(0);
      expect(rallyNear(rallies, 0)?.i).toBe(0);
      expect(rallyNear(rallies, 20)?.i).toBe(1);
      expect(rallyNear(rallies, 90)?.i).toBe(1);
      expect(rallyNear([], 5)).toBeUndefined();
    });
  });
});

describe('matchTime', () => {
  it("gives a shorter video's moment on the match's own time, by its rally", () => {
    const rallies = [
      { start: 10, end: 20, real: [100, 112] as [number, number] },
      { start: 22, end: 30, real: [200, 208] as [number, number] },
    ];
    expect(matchTime(rallies, 13)).toBe(103);
    expect(matchTime(rallies, 25)).toBe(203);
    // Slowed down: never past its rally's end.
    expect(matchTime([{ start: 10, end: 30, real: [100, 112] }], 29)).toBe(112);
    expect(matchTime([{ start: 10, end: 20 }], 13)).toBe(13);
  });
});

describe('rallyReported', () => {
  // Rally 54 of the Avia match ends at 29:09, rally 55 starts at 29:29.
  const rallies = [
    { i: 53, start: 1740, end: 1749 },
    { i: 54, start: 1769, end: 1780 },
  ];
  it('files a report between rallies as the review does', () => {
    expect(rallyReported(rallies, 1745)?.i).toBe(53);
    // 7 s after the first ends: still it, not the next.
    expect(rallyReported(rallies, 1756)?.i).toBe(53);
    expect(rallyReported(rallies, 1767)?.i).toBe(54);
    expect(rallyReported(rallies, 1760)).toBeUndefined();
  });
});

describe('seekable', () => {
  it('never sends a video to its very start: one with nothing loaded would make no seek', () => {
    expect(seekable(0)).toBeGreaterThan(0);
    expect(seekable(0)).toBeLessThan(0.02);
    expect(seekable(12.5)).toBe(12.5);
  });
});
