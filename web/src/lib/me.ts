import { useState, useSyncExternalStore } from 'react';
import { roster } from '@/helpers/roster';
import { match, type Group } from '@/lib/match';
import { rememberSeason, rememberedSeason, seasonKey } from '@/lib/mySeason';

const storageKey = (name: string = match.name) => `volleyball-stats-me:${name}`;
const LINK = 'me';
// Kept for a viewer who said they are no one: not asked again.
const NOBODY = 'none';

/** Who the viewer says they are, for the whole page: `key` a player's `playerKey` or their team alone ("1", "2"), null
 * for no one; its `team`, and its `player` when it names one. */
export interface Me {
  key: string | null;
  team: Group | null;
  player: string | null;
}

/** The player a personal link names (`myLink`), by `playerKey`; null without one. */
export function linked(search: string = location.search): string | null {
  return new URLSearchParams(search).get(LINK);
}

/** The page's address opening on `key`'s "Mon match": theirs to keep, or to be sent to them. That of the page without the
 * video, which goes on to its copy with it: that copy sends away whoever has no password, without their name. */
export function myLink(key: string, href: string = location.href): string {
  const url = new URL(href);
  url.pathname = url.pathname.replace(/\/video\/(index\.html)?$/, '/');
  url.searchParams.set(LINK, key);
  url.hash = 'mine';
  return url.href;
}

/** The team a viewer's `key` starts with; null for none. */
export function teamOf(key: string | null): Group | null {
  const team = Number(key?.split(':')[0]);
  return team === 1 || team === 2 ? team : null;
}

/** Who the viewer is among `known` (the match's players, by key): the player their link names, else who they said they
 * are on this device (`kept`: a team alone too, or no one), else the one player bearing the name they gave on another
 * match (`season`); null for no one. A player the match has no more counts for nothing. */
export function recognise(known: string[], link: string | null, kept: string | null, season: string | null): string | null {
  const here = (key: string | null) => key !== null && (known.includes(key) || (!key.includes(':') && teamOf(key) !== null));
  if (link !== null && known.includes(link)) {
    return link;
  }
  if (kept === NOBODY) {
    return null;
  }
  if (here(kept)) {
    return kept;
  }
  // A jersey number says too little: the other team has it too.
  const same = season?.startsWith('name ') ? known.filter((key) => seasonKey(key) === season) : [];
  return same.length === 1 ? same[0] : null;
}

/** What the viewer said on this device for this match (a key, or that they are no one); null when never asked. */
function kept(): string | null {
  try {
    // Chosen under a name the match had before, the choice stays.
    return [match.name, ...(match.aliases ?? [])].map((name) => localStorage.getItem(storageKey(name))).find(Boolean) ?? null;
  } catch {
    return null;
  }
}

function keep(key: string | null) {
  const season = key && seasonKey(key);
  if (season) {
    rememberSeason(season);
  }
  try {
    localStorage.setItem(storageKey(), key ?? NOBODY);
  } catch {
    // Storage blocked: the choice lasts until the page closes.
  }
}

// One viewer per page: who they are and whether the page asks them, in a module-level store.
let state: { me: Me; asking: boolean } | undefined;
const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};
const toMe = (key: string | null): Me => ({ key, team: teamOf(key), player: key?.includes(':') ? key : null });

function read() {
  if (!state) {
    const link = linked();
    const before = kept();
    const key = recognise(
      roster().flatMap((team) => team.players.map((p) => p.key)),
      link,
      before,
      rememberedSeason(),
    );
    // A link's player stays on a device that had no one.
    if (key !== null && key === link && before === null) {
      keep(key);
    }
    state = { me: toMe(key), asking: false };
  }
  return state;
}

function write(next: { me: Me; asking: boolean }) {
  state = next;
  listeners.forEach((listener) => listener());
}

/** Who the viewer is, re-rendering when they say so. */
export function useMe(): Me {
  return useSyncExternalStore(subscribe, () => read().me);
}

/** Whether the page asks the viewer who they are (`MePicker`). */
export function useAsking(): boolean {
  return useSyncExternalStore(subscribe, () => read().asking);
}

/** Whether the viewer was never asked on this device, nor known otherwise: the page may ask as it opens. */
export function unasked(): boolean {
  return read().me.key === null && kept() === null;
}

/** Opens or closes the question; closed with no one picked, the viewer is not asked again. */
export function askMe(asking: boolean) {
  if (!asking && read().me.key === null) {
    keep(null);
  }
  write({ ...read(), asking });
}

/** The viewer says who they are (`key`, null for no one), kept on the device; every section follows. */
export function pickMe(key: string | null) {
  keep(key);
  write({ me: toMe(key), asking: false });
}

/** A section's own choice, opening on `given` (the viewer's team or player) and back on it when it changes or the viewer
 * says who they are; made by hand, it stays until then. */
export function useFollowing<T>(given: T): [T, (value: T) => void] {
  const by = useMe().key;
  const [own, setOwn] = useState({ given, by, value: given });
  const kept = own.given === given && own.by === by;
  if (!kept) {
    setOwn({ given, by, value: given });
  }
  return [kept ? own.value : given, (value) => setOwn({ given, by, value })];
}
