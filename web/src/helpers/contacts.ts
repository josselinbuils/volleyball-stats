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

/** The other team's touch that answers the `k`-th of `contacts`: the next contact of its rally (the ball's own skipped),
 * when theirs. */
export function answer(contacts: Contact[], k: number): Contact | undefined {
  const next = contacts[played(contacts, k)];
  return next && isTouch(next) && next.g !== contacts[k].g ? next : undefined;
}

/** Whether the `k`-th of `contacts` is an attack in play its own team's fault followed, the other team never touching
 * it (a net touch on landing): not defended. */
export function selfEnded(contacts: Contact[], k: number): boolean {
  const c = contacts[k];
  const next = c.type === 'attack' && c.result === 'play' ? contacts[played(contacts, k)] : undefined;
  return !!next && noBall(next) && next.g === c.g;
}

/** What a touch's result is shown as: none for an attack its own team's fault ended (`selfEnded`), an attack alone. */
export const shownResult = (contacts: Contact[], k: number): Contact['result'] | undefined => (selfEnded(contacts, k) ? undefined : contacts[k].result);
