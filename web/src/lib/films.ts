/** The key, among `keys`, of the film of the player `name` of `team`: the name, with its team ("2:Thomas") when both teams have it (`web.film_keys`). */
export function filmKey(keys: readonly string[], name: string | undefined | null, team: number | undefined | null): string | undefined {
  if (!name) {
    return undefined;
  }
  return [`${team}:${name}`, name].find((k) => keys.includes(k));
}
