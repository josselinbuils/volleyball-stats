import type { Contact, Group, Rally } from '@/lib/match';
import { isTouch, noBall } from '@/helpers/contacts';
import { endsSet, scoringTouch } from '@/helpers/plays';

/** A set's final score (team 1, team 2), `final` when the user gave it, else estimated; `over` unless the recording cuts it short. */
export interface SetScore {
  set: number;
  score: [number, number];
  final: boolean;
  over: boolean;
}

/** Each set's final score in set order: from `given` ("25-21", by set) when known, the sets not filmed too, else its last
 * scored rally's (`points.set_scores`). Sets without either are left out. */
export function setScores(rallies: Pick<Rally, 'set' | 'score'>[], given: (string | null)[]): SetScore[] {
  const sets = [...new Set([...rallies.map((r) => r.set), ...given.flatMap((s, k) => (s ? [k + 1] : []))])].sort((a, b) => a - b);
  return sets.flatMap((set): SetScore[] => {
    const final = given[set - 1]?.match(/^(\d+)-(\d+)$/);
    if (final) {
      return [{ set, score: [Number(final[1]), Number(final[2])], final: true, over: true }];
    }
    const last = rallies.filter((r) => r.set === set && r.score).at(-1);
    return last?.score ? [{ set, score: last.score, final: false, over: rallies.at(-1)?.set !== set || endsSet([last], 0) }] : [];
  });
}

/** The sets each team won (team 1, team 2), none of those cut short (`points.won_sets`). */
export function setsWon(scores: SetScore[]): [number, number] {
  const over = scores.filter((s) => s.over);
  return [over.filter((s) => s.score[0] > s.score[1]).length, over.filter((s) => s.score[1] > s.score[0]).length];
}

/** The rallies of `rallies` team `g` won: the touches that scored them (`direct`) and the other team's last
 * touches, its faults (`faults`): a playing fault or a ball let fall included. */
export function pointSplit(rallies: Rally[], g: Group): { direct: Contact[]; faults: Contact[] } {
  const out = { direct: [] as Contact[], faults: [] as Contact[] };
  for (const r of rallies) {
    if (r.winner !== g) {
      continue;
    }
    const scored = scoringTouch(r);
    const last = r.contacts.filter((c) => isTouch(c) || noBall(c)).at(-1);
    if (scored?.g === g) {
      out.direct.push(scored);
    } else if (last && last.g !== g && last.result === 'error') {
      out.faults.push(last);
    }
  }
  return out;
}
