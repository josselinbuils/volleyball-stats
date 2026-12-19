import { describe, expect, it } from 'vitest';
import fr from '@/locales/fr.json';
import en from '@/locales/en.json';
import { frameAt, HUDDLE, placeAt, pointAt } from '@/components/Game/helpers/play';
import { callPose, REFEREE_S, replayAt, touchCounted, type Signal } from '@/components/Game/helpers/referee';
import { GOOD_M, LEVELS, QUESTIONS, reached, rounds, type Round, type Text } from '@/components/Game/helpers/scenes';
import { multiplier, roundPoints, spotPoints, stars } from '@/components/Game/helpers/score';
import { distance, overlap, perimeter, RECEPTION, type Spot } from '@/components/Game/helpers/spots';

/** A seeded random, the same games at every run. */
function seeded(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const lookup = (locale: unknown, key: string) => key.split('.').reduce<unknown>((at, part) => (at as Record<string, unknown> | undefined)?.[part], (locale as { game: unknown }).game);

/** Every text a round shows. */
const texts = (round: Round): Text[] => [round.question, round.why, ...(round.kind === 'choice' ? round.choices : [])];

/** Many games of every theme. */
const games = LEVELS.flatMap((level) => Array.from({ length: 30 }, (_, seed) => rounds(level, seeded(seed + 1))));

describe('spots', () => {
  it('mirror the defence for an attack on the other side', () => {
    const right = perimeter(3, true);
    const left = perimeter(-3, true);
    expect(left.get(4)).toEqual([right.get(2)![0], -right.get(2)![1]]);
    expect(left.get(5)).toEqual([right.get(1)![0], -right.get(1)![1]]);
    expect(left.get(6)).toEqual(right.get(6));
  });

  it('find the overlaps at a serve', () => {
    expect(overlap(RECEPTION)).toBeNull();
    expect(overlap({ ...RECEPTION, 4: [6.5, -3] })).toEqual(['depth', 4, 5]);
    expect(overlap({ ...RECEPTION, 3: [1.5, 2.5] as Spot })).toEqual(['side', 3, 4, 2]);
  });
});

describe('rounds', () => {
  it('make a match of QUESTIONS points and a deciding one', () => {
    for (const game of games) {
      expect(game).toHaveLength(QUESTIONS + 1);
    }
  });

  it('only show texts both locales have', () => {
    for (const round of games.flat()) {
      for (const [key] of texts(round)) {
        expect(typeof lookup(fr, key), key).toBe('string');
        expect(typeof lookup(en, key), key).toBe('string');
      }
    }
  });

  it('give each rule an answer among its choices, and the overlaps the rule finds', () => {
    for (const round of games.flat()) {
      if (round.kind === 'choice') {
        expect(round.right).toBeGreaterThanOrEqual(0);
        expect(round.right).toBeLessThan(round.choices.length);
        if (round.question[0] === 'ask.overlap') {
          expect(round.why[0] === 'why.overlap_ok').toBe(round.right === 1);
        }
      }
    }
  });

  it('ask every rules topic before one comes back, never one twice in a row', () => {
    for (const game of games.filter((g) => g[0].level === 'rules')) {
      const topics = game.map((r) => r.question[0]);
      expect(new Set(topics.slice(0, 5)).size).toBe(5);
      expect(topics.every((t, i) => t !== topics[i - 1])).toBe(true);
    }
  });

  it('play each placement about once before one comes back, never the same player twice in a row', () => {
    for (const level of LEVELS.filter((l) => l !== 'rules')) {
      const levelGames = games.filter((g) => g[0].level === level);
      const key = (r: Round) => (r.kind === 'spot' ? `${r.me}:${r.spot.x.toFixed(1)},${r.spot.y.toFixed(1)}` : '');
      const all = new Set(levelGames.flat().map(key)).size;
      for (const game of levelGames) {
        // One may come back early when the last unseen is the player who just answered.
        expect(new Set(game.map(key)).size).toBeGreaterThanOrEqual(Math.min(QUESTIONS, all) - 1);
        const players = game.map((r) => (r.kind === 'spot' ? r.me : 0));
        expect(players.every((p, i) => p !== players[i - 1])).toBe(true);
      }
    }
  });

  it("put the spot on the team's half, the question coming before the ball is hit, the hit before it gets there", () => {
    for (const round of games.flat()) {
      if (round.kind === 'spot') {
        expect(round.spot.x).toBeGreaterThan(0);
        expect(round.spot.x).toBeLessThan(9);
        expect(Math.abs(round.spot.y)).toBeLessThan(4.5);
        expect(round.ask).toBeLessThan(round.hit);
        expect(round.hit).toBeLessThan(round.land);
        // The slow motion plays up to the hit: the clip goes that far.
        expect(round.clip(null).contacts.some((c) => Math.abs(c.t - round.hit) < 1e-6)).toBe(true);
      }
    }
  });

  it('start the player far enough from the spot that staying put never answers', () => {
    for (const round of games.flat()) {
      if (round.kind === 'spot') {
        const me = round.clip(null).movers.find((m) => m.key === round.me)!;
        expect(distance(placeAt(me, round.ask), round.spot)).toBeGreaterThan(GOOD_M);
      }
    }
  });

  it('send the ball to the textbook spot from a right answer, and go on from where the player stood', () => {
    for (const round of games.flat()) {
      if (round.kind === 'spot') {
        const before = round.clip(null);
        const from = placeAt(
          before.movers.find((m) => m.key === round.me)!,
          round.hit,
        );
        const clip = round.clip({ pick: round.spot, from, good: true });
        const me = clip.movers.find((m) => m.key === round.me)!;
        expect(distance(placeAt(me, round.hit + 0.001), from)).toBeLessThan(0.05);
        const place = reached(from, round.spot, round.land - round.hit);
        // The setter or the hitter may already be off to their next touch.
        expect(distance(placeAt(me, round.land), place)).toBeLessThan(GOOD_M);
        expect(clip.end).toBeGreaterThan(round.land);
      }
    }
  });
});

describe('frameAt', () => {
  it('shows every figure and the ball', () => {
    for (const round of games.flat().slice(0, 40)) {
      const clip = round.kind === 'spot' ? round.clip(null) : round.clip;
      for (const t of [0, round.ask, clip.end]) {
        const frame = frameAt(clip, t);
        expect(frame.players).toHaveLength(clip.movers.length);
        expect(frame.players.every((p) => Number.isFinite(p.x) && Number.isFinite(p.y))).toBe(true);
        expect(frame.ball).not.toBeNull();
      }
    }
  });

  it('turns the team on the player who let the ball fall, once it fell, the winners cheering', () => {
    for (const round of games.map((game) => game[0])) {
      if (round.kind === 'spot') {
        const from = placeAt(
          round.clip(null).movers.find((m) => m.key === round.me)!,
          round.ask,
        );
        const missed = round.clip({ pick: from, from, good: false });
        const players = frameAt(missed, missed.end).players;
        const me = players.find((p) => p.key === round.me)!;
        expect(me.mood).toBe('sorry');
        for (const p of players.filter((p) => p !== me)) {
          expect(p.mood).toBe(p.team === me.team ? 'angry' : undefined);
          expect(p.faces).toEqual(p.team === me.team ? { x: me.x, y: me.y } : HUDDLE[2]);
        }
        expect(frameAt(missed, round.ask).players.some((p) => p.mood)).toBe(false);
        const played = round.clip({ pick: round.spot, from, good: true });
        const won = frameAt(played, played.end).players;
        expect(won.some((p) => p.mood)).toBe(false);
        for (const p of won) {
          expect(p.faces).toEqual(p.team === me.team ? HUDDLE[1] : undefined);
        }
        expect(frameAt(played, pointAt(played)! - 0.1).players.some((p) => p.faces)).toBe(false);
      }
    }
  });
});

describe('a rules answer', () => {
  const choices = games.flat().filter((r) => r.kind === 'choice');

  it('shows the referee, then the moment again up to its end', () => {
    for (const round of choices) {
      expect(replayAt(round, 0)).toEqual({ t: round.ask, again: false });
      expect(replayAt(round, REFEREE_S).t).toBeCloseTo(round.replay.from);
      expect(replayAt(round, 60)).toEqual({ t: round.replay.to, again: true });
      expect(round.replay.to).toBeLessThanOrEqual(round.clip.end);
    }
  });

  it('gives every signal finite arms', () => {
    expect(new Set(choices.map((r) => r.call.signal))).toEqual(new Set<Signal>(['in', 'out', 'touched', 'four', 'down', 'rotate', 'go']));
    for (const { call } of choices) {
      for (const s of [0, 0.5, 1, 2, 5]) {
        expect(callPose(call, s).arms.every((a) => Object.values(a).every(Number.isFinite))).toBe(true);
      }
    }
  });

  it('counts our touches, the block aside', () => {
    for (const round of choices.filter((r) => r.replay.counted)) {
      const counted = Number(touchCounted(round.clip, round.replay.to)?.text);
      expect(counted).toBe(round.call.signal === 'four' ? 4 : 3);
    }
  });
});

describe('score', () => {
  it('counts a spot by its distance, and nothing far off', () => {
    expect(spotPoints(0.5)).toBe(100);
    expect(spotPoints(GOOD_M)).toBe(70);
    expect(spotPoints(2)).toBe(30);
    expect(spotPoints(4)).toBe(0);
  });

  it('adds the speed bonus and the streak multiplier', () => {
    expect(roundPoints(100, 10, 10, 1)).toBe(150);
    expect(roundPoints(100, 0, 10, 1)).toBe(100);
    expect(roundPoints(100, 5, 10, 3)).toBe(250);
    expect(roundPoints(0, 10, 10, 5)).toBe(0);
    expect(multiplier(5)).toBe(3);
  });

  it('gives stars by right answers', () => {
    expect(stars(QUESTIONS)).toBe(3);
    expect(stars(QUESTIONS - 2)).toBe(2);
    expect(stars(QUESTIONS / 2 + 1)).toBe(1);
    expect(stars(QUESTIONS / 2)).toBe(0);
    expect(stars(1)).toBe(0);
  });
});
