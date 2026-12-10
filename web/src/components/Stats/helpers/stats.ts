import type { Contact, Group, Person } from '@/lib/match';
import { isTouch, noBall, played, selfEnded } from '@/helpers/contacts';
import { playerKey } from '@/helpers/players';
import type { Drop } from '@/components/Stats/helpers/between';

/** What the table counts, each the touches it holds. */
export const STATS = [
  'touches',
  'serves',
  'aces',
  'serveFaults',
  'serveRated',
  'serveTough',
  'serveFair',
  'serveEasy',
  'receptions',
  'missed',
  'unattacked',
  'overReceptions',
  'rated',
  'perfect',
  'good',
  'poor',
  'attacks',
  'kills',
  'attackFaults',
  'defended',
  'attackRated',
  'attackNoCounter',
  'attackCountered',
  'attackBlocked',
  'relances',
  'relanceFaults',
  'blocks',
  'blockPoints',
  'blockFaults',
  'blockDefended',
  'digs',
  'digFaults',
  'unattackedDigs',
  'overDigs',
  'digRated',
  'digPerfect',
  'digGood',
  'digPoor',
  'sets',
  'setsAttacked',
  'setAssists',
  'setFaults',
  'points',
  'faults',
  'between',
] as const;
export type Stat = (typeof STATS)[number];
export type Stats = Record<Stat, Contact[]>;

/** A row of the table: a player (`id` the key in `match.people` of their identity with the most
 * touches), the touches of no identified player (`rest`) or the whole team (`total`). */
export interface Line {
  id: number | 'rest' | 'total';
  stats: Stats;
}

// The setter's target on the left half, 1 m off the net between zones 2 and 3; the right half's is
// its mirror.
const TARGET = { x: -1, y: 1.5 };
// A reception's next touch this near the target makes a perfect pass (3), this near a good one (2).
const PERFECT_M = 1.5;
const GOOD_M = 3;
// A next touch sooner than this after a reception is most often the reception seen twice.
const FLIGHT_S = 1;
// The stats of the grades 1 to 3; a 0 is a fault, in `missed`.
const GRADES = ['poor', 'good', 'perfect'] as const;

/** A reception's grade from where its team plays the next touch: 3 within PERFECT_M of the setter's
 * target, 2 within GOOD_M, 1 further or straight over the net, 0 for a fault. Null without a placed
 * next touch in the rally FLIGHT_S or more after it. */
export function rating(c: Contact, next: Contact | undefined): number | null {
  if (c.result === 'error') {
    return 0;
  }
  if (!next || next.rally !== c.rally || next.t - c.t < FLIGHT_S) {
    return null;
  }
  if (next.side !== c.side) {
    return 1;
  }
  if (next.x === null || next.y === null) {
    return null;
  }
  const mirror = c.side === 'left' ? 1 : -1;
  const d = Math.hypot(next.x - TARGET.x * mirror, next.y - TARGET.y * mirror);
  return d <= PERFECT_M ? 3 : d <= GOOD_M ? 2 : 1;
}

// The stats of a dig's grades 1 to 3 and of an attack's in play or blocked.
const DIG_GRADES = ['digPoor', 'digGood', 'digPerfect'] as const;
const ATTACK_GRADES = { 4: 'attackNoCounter', 2: 'attackCountered', 1: 'attackBlocked' } as const;

// The stats of a serve's grades 1 to 3 (4 an ace, 0 a fault): the reception's grade reversed.
const SERVE_GRADES = ['serveEasy', 'serveFair', 'serveTough'] as const;

/** A serve's grade from the other team's reception (`next`, its own next touch `after`): 4 an ace,
 * 0 a fault, 4 too when the reception is lost, else 4 less the reception's grade (`rating`); null
 * without a rated reception. */
export function serveRating(c: Contact, next: Contact | undefined, after: Contact | undefined): number | null {
  if (c.result === 'point') {
    return 4;
  }
  if (c.result === 'error') {
    return 0;
  }
  if (!next || next.rally !== c.rally || next.type !== 'pass') {
    return null;
  }
  const grade = rating(next, after);
  return grade === null ? null : grade === 0 ? 4 : 4 - grade;
}

/** Whether the `k`-th of `contacts` is an attack the other team blocked for a point. */
export function blockedAttack(contacts: Contact[], k: number): boolean {
  const c = contacts[k];
  const next = c.type === 'attack' && c.result === 'error' ? contacts[played(contacts, k)] : undefined;
  return next?.type === 'block' && next.result === 'point' && next.g !== c.g;
}

/** An attack's grade from what follows in its rally (`after`): 5 winning, 4 in play with no attack of the other team before
 * its own next touch, 2 with one, 1 blocked for a point, 0 another fault; null with no touch after in play. */
export function attackRating(c: Contact, after: Contact[]): number | null {
  if (c.result === 'point') {
    return 5;
  }
  const touches = after.filter((n) => n.rally === c.rally && isTouch(n));
  if (c.result === 'error') {
    return touches[0]?.type === 'block' && touches[0].result === 'point' && touches[0].g !== c.g ? 1 : 0;
  }
  const back = touches.findIndex((n, k) => n.g === c.g && k > 0 && touches[k - 1].g !== c.g);
  const theirs = touches.slice(0, back < 0 ? undefined : back).filter((n) => n.g !== c.g);
  return !theirs.length ? null : theirs.some((n) => n.type === 'attack') ? 2 : 4;
}

/** Every rating reads out of this: the serves' 0 to 4 and the receptions' 0 to 3 grades scaled to it. */
export const OUT_OF = 5;

/** The mean of the rated serves of `s`, out of OUT_OF: 5 for an ace or a reception lost (the rated serves neither
 * graded 1 to 3 nor faults), 4, 3 and 2 for the grades 3, 2 and 1, 0 for a fault: a serve in play is worth something. */
export function meanServeRating(s: Stats): number | null {
  const n = s.serveRated.length;
  const top = n - s.serveTough.length - s.serveFair.length - s.serveEasy.length - s.serveFaults.length;
  return n ? (5 * top + 4 * s.serveTough.length + 3 * s.serveFair.length + 2 * s.serveEasy.length) / n : null;
}

/** The mean grade of the rated attacks of `s`, out of OUT_OF (`attackRating`), null without any. */
export function meanAttackRating(s: Stats): number | null {
  const n = s.attackRated.length;
  return n ? (5 * s.kills.length + 4 * s.attackNoCounter.length + 2 * s.attackCountered.length + s.attackBlocked.length) / n : null;
}

/** The mean grade of the rated digs of `s`, out of OUT_OF, as for receptions (`rating`), null without any. */
export function meanDigRating(s: Stats): number | null {
  return s.digRated.length ? (((3 * s.digPerfect.length + 2 * s.digGood.length + s.digPoor.length) / s.digRated.length) * OUT_OF) / 3 : null;
}

/** The mean grade of the rated receptions of `s`, out of OUT_OF, null without any. */
export function meanRating(s: Stats): number | null {
  return s.rated.length ? (((3 * s.perfect.length + 2 * s.good.length + s.poor.length) / s.rated.length) * OUT_OF) / 3 : null;
}

/** Whether a reception's or a dig's team did not attack after it: it sent the ball back or the
 * rally ended before any attack of its team. Unknown, so false, for a fault or without a next touch
 * in the rally. */
export function unattacked(c: Contact, after: Contact[]): boolean {
  const next = after.filter((n) => n.rally === c.rally);
  if ((c.type !== 'pass' && c.type !== 'dig') || c.result !== 'play' || !next.length) {
    return false;
  }
  const crossed = next.findIndex((n) => n.side !== c.side);
  return !next.slice(0, crossed < 0 ? undefined : crossed).some((n) => n.type === 'attack');
}

/** Whether a reception or a dig in play sent the ball straight to the other team: the next touch
 * of the rally is theirs. */
export function over(c: Contact, after: Contact[]): boolean {
  if ((c.type !== 'pass' && c.type !== 'dig') || c.result !== 'play') {
    return false;
  }
  const next = after.find((n) => n.rally === c.rally && isTouch(n));
  return !!next && (next.team != null && c.team != null ? next.team !== c.team : next.side !== c.side);
}

/** The frames of the touches a teammate's fault is put on (`cause`, said in the review). */
export function blamed(contacts: Contact[]): Set<number> {
  return new Set(contacts.flatMap((c) => (c.result === 'error' && c.cause != null ? [c.cause] : [])));
}

/** The stats of the touches `mine` holds; `missedAce` holds the aces counted against them, as
 * receptions and faults, but those a reception touched or the review says a player let fall: that one counts. A fault put
 * on a teammate's touch (`cause`) is that touch's, graded 0, and no longer its own touch's, which is left ungraded. A ball
 * let fall (`missed`) is a fault, a missed reception after the other team's serve, a missed dig after their other touches.
 * `shares` holds the faults shared with them (`partner`): a ball let fall counts for them as for its player, another fault
 * as a fault alone. */
export function stats(contacts: Contact[], mine: (c: Contact) => boolean, missedAce: (c: Contact) => boolean, shares: (c: Contact) => boolean = () => false): Stats {
  const out = Object.fromEntries(STATS.map((s) => [s, [] as Contact[]])) as Stats;
  const charged = blamed(contacts);
  for (const [k, c] of contacts.entries()) {
    const excused = c.result === 'error' && c.cause != null;
    const taken = c.f != null && charged.has(c.f);
    // A blocked attack lost the point to the other team's play: no fault of its player (the owner's call, 7 Dec).
    const stopped = blockedAttack(contacts, k);
    const fault = (c.result === 'error' && !excused && !stopped) || taken;
    const play = c.result === 'play' && !taken;
    const graded = (grade: number | null) => (excused ? null : taken ? 0 : grade);
    const ace = c.type === 'serve' && c.result === 'point';
    // A reception touched and missed counts as its own fault, even after the ball hit the net.
    const touched = ace && contacts.slice(k + 1).some((n) => n.rally === c.rally && (isTouch(n) || n.type === 'missed'));
    if (ace && !touched && missedAce(c)) {
      out.receptions.push(c);
      out.missed.push(c);
      out.faults.push(c);
      out.rated.push(c);
    }
    const shared = c.result === 'error' && !mine(c) && shares(c);
    if (c.type === 'missed' && (mine(c) || shared)) {
      out.faults.push(c);
      const before = contacts.slice(0, k).findLast((n) => n.rally === c.rally && isTouch(n));
      if (before && before.g !== c.g) {
        const [stats, faults, rated] = before.type === 'serve' ? (['receptions', 'missed', 'rated'] as const) : (['digs', 'digFaults', 'digRated'] as const);
        out[stats].push(c);
        out[faults].push(c);
        out[rated].push(c);
      }
      continue;
    }
    // A playing fault is a fault of its player, no touch of the ball; a fault shared with them too.
    if ((c.type === 'fault' && mine(c)) || shared) {
      if (fault || shared) {
        out.faults.push(c);
      }
      continue;
    }
    if (noBall(c) || !isTouch(c) || !mine(c)) {
      continue;
    }
    out.touches.push(c);
    const add = (stat: Stat, point: Stat | null, faulty: Stat | null, played: Stat | null = null) => {
      out[stat].push(c);
      if (point && c.result === 'point') {
        out[point].push(c);
      }
      if (faulty && fault) {
        out[faulty].push(c);
      }
      if (played && play) {
        out[played].push(c);
      }
    };
    if (c.type === 'serve') {
      add('serves', 'aces', 'serveFaults');
      const next = played(contacts, k);
      const grade = graded(serveRating(c, contacts[next], next < 0 ? undefined : contacts[played(contacts, next)]));
      if (grade !== null) {
        out.serveRated.push(c);
        if (grade > 0 && grade < 4) {
          out[SERVE_GRADES[grade - 1]].push(c);
        }
      }
    } else if (c.type === 'pass') {
      add('receptions', null, 'missed');
      // A rally holds a handful of touches.
      if (play && unattacked(c, contacts.slice(k + 1, k + 8))) {
        out.unattacked.push(c);
      }
      if (play && over(c, contacts.slice(k + 1, k + 8))) {
        out.overReceptions.push(c);
      }
      const grade = graded(rating(c, contacts[played(contacts, k)]));
      if (grade !== null) {
        out.rated.push(c);
        if (grade > 0) {
          out[GRADES[grade - 1]].push(c);
        }
      }
    } else if (c.type === 'attack') {
      // Not defended when its own team's fault ended the rally, the other team never touching it.
      add('attacks', 'kills', 'attackFaults', selfEnded(contacts, k) ? null : 'defended');
      const grade = graded(attackRating(c, contacts.slice(k + 1, k + 8)));
      if (grade !== null) {
        out.attackRated.push(c);
        if (grade === 4 || grade === 2 || grade === 1) {
          out[ATTACK_GRADES[grade]].push(c);
        }
      }
    } else if (c.type === 'relance') {
      add('relances', null, 'relanceFaults');
    } else if (c.type === 'block') {
      add('blocks', 'blockPoints', 'blockFaults', 'blockDefended');
    } else if (c.type === 'dig') {
      add('digs', null, 'digFaults');
      const grade = graded(rating(c, contacts[played(contacts, k)]));
      if (grade !== null) {
        out.digRated.push(c);
        if (grade > 0) {
          out[DIG_GRADES[grade - 1]].push(c);
        }
      }
      if (play && unattacked(c, contacts.slice(k + 1, k + 8))) {
        out.unattackedDigs.push(c);
      }
      if (play && over(c, contacts.slice(k + 1, k + 8))) {
        out.overDigs.push(c);
      }
    } else if (c.type === 'set') {
      add('sets', null, 'setFaults');
      const next = contacts[played(contacts, k)];
      if (next?.type === 'attack' && next.g === c.g) {
        out.setsAttacked.push(c);
        // A player's own attack after their set assists no one.
        if (next.result === 'point' && next.person !== c.person) {
          out.setAssists.push(next);
        }
      }
    }
    if (c.result === 'point') {
      out.points.push(c);
    } else if (fault) {
      out.faults.push(c);
    }
  }
  return out;
}

// The MVP played at least this share of the longest time on the court of the players.
const MVP_SHARE = 0.5;

/** The best player of `found`'s (both teams' lines), `seconds` each one's time on the court: the
 * best balance of points won minus faults per minute played, among those on the court at least
 * MVP_SHARE of the longest time (the balance alone without times), then the most points, then the
 * most touches; null when no one's balance is above 0. */
export function mvp(found: Line[], seconds: (person: number) => number): number | null {
  const balance = (l: Line) => l.stats.points.length - l.stats.faults.length;
  const players = found.filter((l): l is Line & { id: number } => typeof l.id === 'number');
  const longest = Math.max(0, ...players.map((l) => seconds(l.id)));
  const rate = (l: Line & { id: number }) => (longest ? balance(l) / seconds(l.id) : balance(l));
  const kept = players.filter((l) => balance(l) > 0 && (!longest || seconds(l.id) >= MVP_SHARE * longest));
  kept.sort((a, b) => rate(b) - rate(a) || b.stats.points.length - a.stats.points.length || b.stats.touches.length - a.stats.touches.length);
  return kept[0]?.id ?? null;
}

/** The table of team `g`: its identified players who touched the ball, missed an ace or made a fault, most touches
 * first, then the touches of no identified player and the whole team. A player is the identities
 * sharing their `playerKey`. A touch is a player's when they play for the touch's team: a track
 * swapping players across the net can lend it the other's. A ball of `dropped` counts for each of
 * its two players, once for the team. */
export function lines(contacts: Contact[], people: Record<string, Person>, g: Group, dropped: Drop[] = []): Line[] {
  const owner = (person: number | null | undefined, team: Group) => (person != null && people[person]?.team === team ? playerKey(person, people) : null);
  const between = (keep: (key: string | null) => boolean) => dropped.filter((d) => d.landing.g === g && d.pair.some((q) => keep(owner(q, g)))).map((d) => d.landing);
  const touched = (p: number) => contacts.filter((c) => c.g === g && c.person === p).length;
  const shown = new Map<string, number>();
  for (const p of Object.keys(people).map(Number)) {
    const key = owner(p, g);
    if (key !== null && (!shown.has(key) || touched(p) > touched(shown.get(key) as number))) {
      shown.set(key, p);
    }
  }
  const players = [...shown]
    .map(([key, p]) => ({
      id: p,
      stats: {
        ...stats(
          contacts,
          (c) => c.g === g && owner(c.person, g) === key,
          (c) => owner(c.receiver, g) === key,
          (c) => c.g === g && owner(c.partner, g) === key,
        ),
        between: between((k) => k === key),
      },
    }))
    .filter((line) => line.stats.touches.length || line.stats.faults.length)
    .sort((a, b) => b.stats.touches.length - a.stats.touches.length);
  const rest = {
    ...stats(
      contacts,
      (c) => c.g === g && owner(c.person, g) === null,
      (c) => c.g !== g && c.receiver !== null && owner(c.receiver, g) === null,
    ),
    between: between((k) => k === null),
  };
  const total = {
    ...stats(
      contacts,
      (c) => c.g === g,
      (c) => c.g !== g,
    ),
    between: between(() => true),
  };
  return [...players, ...(rest.touches.length || rest.faults.length ? [{ id: 'rest' as const, stats: rest }] : []), { id: 'total', stats: total }];
}
