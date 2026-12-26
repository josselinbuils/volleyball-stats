import type { Contact } from '@/lib/match';
import { median } from '@/helpers/median';
import type { Stats } from '@/components/Stats/helpers/stats';

// A player's usual serve speed is told from this many serves, the rest from this many attacks (an attack's speed swings
// more than a serve's: spikes and tips).
const SERVES_FROM = 3;
const ATTACKS_FROM = 5;

/** What a player's next match repeats, most often (docs/match-page.md, "Statistics"): the ratings and the gaps with the rest
 * of the team shown before did not. */
export const MEASURES = ['winRate', 'serveSpeed', 'reach', 'jump', 'timing'] as const;
export type Measure = (typeof MEASURES)[number];

/** The touches of `from` measured (`value` known), and the usual one from `least` of them, to the nearest 1/`per`. */
function usual(from: Contact[], value: (c: Contact) => number | undefined, least: number, per = 1) {
  const on = from.filter((c) => value(c) !== undefined);
  return { on, value: on.length >= least ? Math.round(median(on.map((c) => value(c) as number)) * per) / per : null };
}

const most = (on: Contact[], value: (c: Contact) => number | undefined): Contact | null =>
  on.reduce<Contact | null>((best, c) => (best && (value(best) as number) >= (value(c) as number) ? best : c), null);

/** What `s`'s serves and attacks measure, each from enough tries, with the touches (`on`) it rests on: the share of attacks
 * won in percent (`on` those won), the usual speeds in km/h, hitting height to the decimetre, jump in centimetres and hit in
 * ms after the jump's top (negative before it); then the fastest serve and attack. */
export function measures(s: Pick<Stats, 'serves' | 'attacks' | 'kills'>) {
  const serveSpeed = usual(s.serves, (c) => c.speed, SERVES_FROM);
  const attackSpeed = usual(s.attacks, (c) => c.attackSpeed, ATTACKS_FROM);
  return {
    winRate: { on: s.kills, value: s.attacks.length >= ATTACKS_FROM ? Math.round((100 * s.kills.length) / s.attacks.length) : null },
    serveSpeed,
    attackSpeed,
    reach: usual(s.attacks, (c) => c.reach, ATTACKS_FROM, 10),
    jump: usual(s.attacks, (c) => (c.jump === undefined ? undefined : c.jump * 100), ATTACKS_FROM),
    timing: usual(s.attacks, (c) => c.late, ATTACKS_FROM),
    fastest: most(serveSpeed.on, (c) => c.speed),
    fastestAttack: most(attackSpeed.on, (c) => c.attackSpeed),
  };
}
