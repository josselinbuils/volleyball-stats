/** A listed match's sets, each one's points with team 1 first, and how many each team won; null unless each of its `sets`
 * has its score: a winner is never told from part of them. */
export function setScores(scores: (string | null)[] | null, sets: number): { points: number[][]; won: [number, number] } | null {
  const points = (scores ?? []).map((score) => score?.split('-').map(Number) ?? []);
  if (!points.length || points.length < sets || points.some((p) => p.length !== 2 || !p.every(Number.isInteger))) {
    return null;
  }
  return { points, won: [points.filter(([a, b]) => a > b).length, points.filter(([a, b]) => b > a).length] };
}

/** The teams a match's folder names ("2026-12-07-gradignan-2-vs-aspom-2": "Gradignan 2", "ASPOM 2"), else its words alone:
 * its date dropped, a team among `known` as written there, any other word with a capital. */
export function folderTeams(folder: string, known: readonly string[] = []): string[] {
  const slug = (name: string) =>
    name
      .normalize('NFKD')
      .replace(/[̀-ͯ]/g, '')
      .toLowerCase()
      .match(/[a-z0-9]+/g)
      ?.join('-');
  const named = (side: string) => known.find((name) => slug(name) === side) ?? side.replace(/-/g, ' ').replace(/(^| )\p{L}/gu, (c) => c.toUpperCase());
  const rest = folder.replace(/^\d{4}-\d{2}-\d{2}-?/, '') || folder;
  const sides = rest.split('-vs-');
  return sides.length === 2 ? sides.map(named) : [named(rest)];
}
