import { useEffect, useState } from 'react';
import { likeliest, nearestPlayers, pieceKey, type Question } from '@/lib/review';

/** Who a question's player field lists first: for a piece, the players it looks like with their chance (`likeliest`); for a
 * touch, the players nearest the ball then (`nearestPlayers`). Nothing while they come: the list keeps its order. */
export function useWhoFirst(question: Question | null | undefined): { likely?: string[]; chances?: Record<string, number> } {
  const [found, setFound] = useState<{ id: string; likely: string[]; chances?: Record<string, number> } | null>(null);
  const id = question?.id;
  useEffect(() => {
    if (!question || !id) {
      return;
    }
    let mounted = true;
    const { piece } = question;
    // A touch's frame, or for an ace where the ball lands: a reception's player is near it then.
    const frame = question.landing ?? Number(id.match(/^touch:(\d+)$/)?.[1] ?? NaN);
    const asked: Promise<{ likely: string[]; chances?: Record<string, number> } | null> =
      question.kind === 'piece' && piece
        ? likeliest({ team: question.team, identity: null }, [piece]).then((all) => {
            const chances = all[pieceKey(piece)] ?? [];
            return { likely: chances.map(([who]) => who), chances: Object.fromEntries(chances) };
          })
        : question.kind === 'touch' && question.action && Number.isFinite(frame)
          ? nearestPlayers(frame, question.landing === undefined ? question.action : 'dig').then((likely) => ({ likely }))
          : Promise.resolve(null);
    asked.then((got) => mounted && got && setFound({ id, ...got })).catch(() => undefined);
    return () => {
      mounted = false;
    };
    // The question by its id: a new object each load.
  }, [id]);
  return found && found.id === id ? { likely: found.likely, chances: found.chances } : {};
}
