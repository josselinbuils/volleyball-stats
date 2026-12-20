import type { Group } from '@/lib/match';
import { allMarked, type Named, type Suggestion } from '@/lib/review';

type Who = { team: Group; identity: number };
export type NameOf = (team: Group, identity: number) => string | null;

export const fold = (name: string) => name.trim().toLocaleLowerCase();
export const keyOf = (p: Who) => `${p.team}:${p.identity}`;

/** Whether two players of a team carry the same name: one player once applied. */
export function sameName(a: Who, b: Who, nameOf: NameOf): boolean {
  const x = nameOf(a.team, a.identity);
  const y = nameOf(b.team, b.identity);
  return a.team === b.team && !!x && !!y && fold(x) === fold(y);
}

/** The players a list offers: one per name, the first in `players`' order (longest on court first)
 * with pictures left; none for `exclude` and its namesakes, nor those whose every picture is marked
 * as someone else, unless chosen. `value` comes back as the entry standing for it. */
export function playerOptions(players: Named[], nameOf: NameOf, exclude: Who | undefined, value: string): { options: Named[]; value: string } {
  const options: Named[] = [];
  let shown = value;
  for (const p of players) {
    if (exclude && (keyOf(p) === keyOf(exclude) || sameName(p, exclude, nameOf))) {
      continue;
    }
    const twin = options.find((o) => sameName(o, p, nameOf));
    if (twin) {
      if (keyOf(p) === value) {
        shown = keyOf(twin);
      }
      continue;
    }
    if (!allMarked(p) || keyOf(p) === value) {
      options.push(p);
    }
  }
  return { options, value: shown };
}

/** A named player's picture: the match page's one (`people`), else the first of their card. */
export function pictureOf(p: Named, nameOf: NameOf, people: { team: number | null; number: number | null; photo?: string }[]): string | undefined {
  if (!nameOf(p.team, p.identity)) {
    return undefined;
  }
  return people.find((x) => x.team === p.team && x.number === p.identity)?.photo ?? p.crops[0];
}

/** The names a card of team `g` offers: its team's roster, then the other team's, each once, `other`
 * telling those of the other team. `named` holds the names given in this match, by team. */
export function offeredNames(roster: Suggestion[][], named: Suggestion[][], g: Group): (Suggestion & { other: boolean })[] {
  const out = new Map<string, Suggestion & { other: boolean }>();
  const add = (list: Suggestion[], other: boolean) => {
    for (const s of list) {
      if (!out.has(fold(s.name))) {
        out.set(fold(s.name), { ...s, other });
      }
    }
  };
  add([...roster[g - 1], ...named[g - 1]], false);
  add([...roster[2 - g], ...named[2 - g]], true);
  return [...out.values()];
}

/** The name a card renamed from `before` to `after` leaves absent from the match, as the server's `name_absent` does: the
 * one emptied, or the one replaced by another card's player (two cards one person: a card was another player's, 5 Dec),
 * unless one of the `others` cards of its team still holds it. */
export function goneName(before: string, after: string, others: string[]): string | null {
  const held = (name: string) => others.some((o) => fold(o) === fold(name));
  const old = before.trim();
  return old && fold(old) !== fold(after) && (!after.trim() || held(after)) && !held(old) ? old : null;
}

/** The players without a name first, keeping their order. */
export function unnamedFirst(players: Named[]): Named[] {
  return [...players.filter((p) => !p.name), ...players.filter((p) => p.name)];
}

/** A player's jersey number: the one given, on them or a namesake, else the one read. */
export function jerseyOf(p: Named, players: Named[], nameOf: NameOf): number | null {
  const same = players.filter((o) => o === p || sameName(o, p, nameOf));
  return p.jersey ?? same.find((o) => o.jersey !== null)?.jersey ?? p.read ?? same.find((o) => o.read !== null)?.read ?? null;
}

/** Folds a text for matching: no accents, no case, no outer spaces. */
const plain = (text: string) =>
  text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .trim()
    .toLocaleLowerCase();

/** The entries whose label holds `text` (no accents, no case), the one it spells first, then those
 * wearing it, ranked on the label's part before " · " (the player, not their team); all of them for no text. */
export function matching<T extends { label: string; jersey?: number | null }>(entries: T[], text: string): T[] {
  const typed = plain(text);
  // What it spells, the jersey it gives, then a whole word or number ("5" in "Joueur 5", before "Joueur 15"), then a word's
  // start, then the rest.
  const sought = typed.trim();
  const inWord = (c: string | undefined) => c !== undefined && /[\p{L}\p{N}]/u.test(c);
  const rank = (e: T) => {
    // The player's part only: a team's name ("BLANQUEFORT 2") would put all its players level with "Joueur 2".
    const label = plain(e.label.split(' · ')[0]);
    if (plain(e.label) === typed || label === typed) {
      return 0;
    }
    if (e.jersey != null && String(e.jersey) === sought) {
      return 1;
    }
    let best = 4;
    for (let at = sought ? label.indexOf(sought) : -1; at >= 0; at = label.indexOf(sought, at + 1)) {
      if (!inWord(label[at - 1])) {
        best = Math.min(best, inWord(label[at + sought.length]) ? 3 : 2);
      }
    }
    return best;
  };
  return entries.filter((e) => plain(e.label).includes(typed)).sort((a, b) => rank(a) - rank(b));
}
