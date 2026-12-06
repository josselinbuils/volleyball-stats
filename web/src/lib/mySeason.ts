// Who the viewer said they are, for their season: the match list has no match data (lib/match).
const SEASON = 'volleyball-stats-me-season';

/** The player of `playerKey` as the season follows them (`buildSeason`'s key: by name, else jersey); null for neither. */
export function seasonKey(key: string): string | null {
  const found = key.replace(/^[^:]*:/, '');
  return /^(name|jersey) /.test(found) ? found : null;
}

/** The player the viewer said they are, for their season (by `seasonKey`). */
export function rememberedSeason(): string | null {
  try {
    return localStorage.getItem(SEASON);
  } catch {
    return null;
  }
}

export function rememberSeason(key: string) {
  try {
    localStorage.setItem(SEASON, key);
  } catch {
    // Storage blocked: the choice lasts until the page closes.
  }
}
