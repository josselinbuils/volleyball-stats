import type { Contact } from '@/lib/match';

const TOUCHES = new Set(['serve', 'pass', 'set', 'attack', 'relance', 'block', 'dig']);

/** Whether a player touched the ball: floor and net contacts are the ball's, not a player's. */
export const isTouch = (c: Contact) => TOUCHES.has(c.type);

/** The ball's own contacts, the floor and the net: no one played it. */
export const ballOnly = (c: Contact) => c.type === 'floor' || c.type === 'net';

/** The index of the contact after the `k`-th (before it with `step` -1) in its rally, the ball's net or floor contacts
 * between skipped (a serve brushing the net, a bounce): -1 when none. */
export function played(contacts: Contact[], k: number, step: 1 | -1 = 1): number {
  for (let j = k + step; j >= 0 && j < contacts.length && contacts[j].rally === contacts[k].rally; j += step) {
    if (!ballOnly(contacts[j])) {
      return j;
    }
  }
  return -1;
}

/** What the review adds without a touch of the ball, a fault of its player each (`web.NO_BALL`): a playing fault and a
 * ball let fall. */
export const NO_BALL: readonly string[] = ['fault', 'missed'];
export const noBall = (c: { type: string }) => NO_BALL.includes(c.type);

/** What a touch holds for the review, before the statistics' reading. */
export const labelled = (c: Contact) => c.label ?? c.result;
