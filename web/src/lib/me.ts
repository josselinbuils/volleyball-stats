import { match } from '@/lib/match';
import { rememberSeason, seasonKey } from '@/lib/mySeason';

const storageKey = (name: string = match.name) => `volleyball-stats-me:${name}`;
const LINK = 'me';

/** The player a personal link names (`myLink`), by `playerKey`; null without one. */
export function linked(search: string = location.search): string | null {
  return new URLSearchParams(search).get(LINK);
}

/** The page's address opening on `key`'s "Mon match": theirs to keep, or to be sent to them. */
export function myLink(key: string, href: string = location.href): string {
  const url = new URL(href);
  url.searchParams.set(LINK, key);
  url.hash = 'mine';
  return url.href;
}

/** The player the viewer said they are on this device, by `playerKey`; else the one their link names. */
export function remembered(): string | null {
  try {
    // Chosen under a name the match had before, the choice stays.
    return [match.name, ...(match.aliases ?? [])].map((name) => localStorage.getItem(storageKey(name))).find(Boolean) ?? linked();
  } catch {
    return linked();
  }
}

export function remember(key: string) {
  const season = seasonKey(key);
  if (season) {
    rememberSeason(season);
  }
  try {
    localStorage.setItem(storageKey(), key);
  } catch {
    // Storage blocked: the choice lasts until the page closes.
  }
}
