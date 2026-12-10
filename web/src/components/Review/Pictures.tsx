import { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';
import type { Group } from '@/lib/match';
import { likeliest, marked, pieceKey, post, type Named, type Piece, type Saved } from '@/lib/review';
import { PlayerSelect } from '@/components/Review/PlayerSelect';
import { Tip } from '@/components/Tip';

/** The pictures of `owner`, an identity; clicking one marks it as someone else than the others, and
 * a list under it says who, among `players` (`nameOf` their names). Saved at once and applied with
 * the answers; `onSaved` gets what the server tells after saving, `onAllMarked` once every picture is marked, `onGone`
 * whether every one is, at each click. `hinted`: what a click does is said above them. */
export function Pictures({
  crops,
  pieces,
  owner,
  players,
  nameOf,
  hinted = false,
  onSaved,
  onAllMarked,
  onGone,
  onError,
}: {
  crops: string[];
  pieces: Piece[];
  owner: { team: Group; identity: number };
  players: Named[];
  nameOf: (team: Group, identity: number) => string | null;
  hinted?: boolean;
  onSaved: (saved: Saved) => void;
  onAllMarked?: () => void;
  onGone?: (gone: boolean) => void;
  onError: () => void;
}) {
  const { t } = useTranslation();
  const [odd, setOdd] = useState(() => new Map(pieces.map(pieceKey).flatMap((k) => (marked.has(k) ? [[k, marked.get(k) ?? null] as const] : []))));

  // What the clicks asked for, shown at once, and what the server last saved: the saves go one at a time, each sending
  // the latest marks, so a click while another saves keeps it (a name picked then lost to the next mark's save).
  const latest = useRef(odd);
  const confirmed = useRef(odd);
  const queue = useRef(Promise.resolve());
  const send = async (act: object) => {
    const next = latest.current;
    if (next === confirmed.current) {
      return;
    }
    const back = () => {
      latest.current = confirmed.current;
      setOdd(confirmed.current);
    };
    const out = pieces.filter((p) => next.has(pieceKey(p)));
    const to = out.map((p) => {
      const who = next.get(pieceKey(p));
      return who === 'not_player' ? who : who ? { team: Number(who.split(':')[0]), identity: Number(who.split(':')[1]) } : null;
    });
    try {
      const saved = await post('odd', { odd: out, rest: pieces.filter((p) => !next.has(pieceKey(p))), to, owner: { team: owner.team, identity: owner.identity }, ...act });
      if (saved.cancelled) {
        back();
        return;
      }
      pieces.forEach((p) => marked.delete(pieceKey(p)));
      next.forEach((who, k) => marked.set(k, who));
      const all = (marks: Map<string, unknown>) => pieces.length > 0 && pieces.every((p) => marks.has(pieceKey(p)));
      const now = all(next) && !all(confirmed.current);
      confirmed.current = next;
      onSaved(saved);
      if (now) {
        onAllMarked?.();
      }
    } catch {
      back();
      onError();
    }
  };
  // `act` says what the click did, for the measures (`review_time.py`).
  const save = (change: (marks: Map<string, string | null>) => void, act: object) => {
    const next = new Map(latest.current);
    change(next);
    latest.current = next;
    setOdd(next);
    queue.current = queue.current.then(() => send(act));
  };
  const gone = pieces.length > 0 && pieces.every((p) => odd.has(pieceKey(p)));
  useEffect(() => onGone?.(gone), [gone, onGone]);
  // Who each picture likely shows, first in its list: without, the list keeps its order.
  const [likely, setLikely] = useState<Record<string, [string, number][]>>({});
  const keys = pieces.map(pieceKey).join(',');
  useEffect(() => {
    let mounted = true;
    likeliest(owner, pieces)
      .then((found) => mounted && setLikely(found))
      .catch(() => undefined);
    return () => {
      mounted = false;
    };
    // The pieces by their keys, the owner by its numbers: new arrays and objects each render.
  }, [keys, owner.team, owner.identity]);
  // The field of a picture just marked takes the cursor, to type who it is.
  const [typing, setTyping] = useState<string | null>(null);
  const buttons = useRef(new Map<string, HTMLButtonElement>());
  const toggle = (piece: Piece) => {
    const key = pieceKey(piece);
    const marking = !latest.current.has(key);
    save(
      (next) => {
        if (!next.delete(key)) {
          next.set(key, null);
          setTyping(key);
        }
      },
      { act: marking ? 'mark' : 'unmark' },
    );
  };
  // The player picked's rank in the list (-1: not in it, typed), with the chance it showed.
  const picked = (key: string, who: string) => {
    const rank = likely[key]?.findIndex(([w]) => w === who) ?? -1;
    return !who ? { act: 'clear' } : { act: 'pick', rank, ...(rank >= 0 ? { chance: likely[key][rank][1] } : {}) };
  };

  return (
    <div className="grid gap-1.5">
      <div className="flex gap-1.5 overflow-x-auto p-1">
        {crops.map((src, k) => {
          const key = pieceKey(pieces[k]);
          const isOdd = odd.has(key);
          return (
            <div key={src} className="grid shrink-0 content-start gap-1">
              <Tip label={t('review.oddMark')}>
                <button
                  ref={(b) => {
                    if (b) {
                      buttons.current.set(key, b);
                    }
                  }}
                  data-picture
                  type="button"
                  aria-pressed={isOdd}
                  aria-label={t('review.oddMark')}
                  onClick={() => toggle(pieces[k])}
                  className={cn('relative rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50', isOdd && 'ring-2 ring-destructive')}
                >
                  <img src={src} alt="" loading="lazy" className={cn('h-64 max-w-none rounded-md bg-muted sm:h-80', isOdd && 'opacity-40')} />
                  {isOdd && <X aria-hidden className="absolute inset-0 m-auto size-10 text-destructive" />}
                </button>
              </Tip>
              {isOdd && (
                <PlayerSelect
                  players={players}
                  nameOf={nameOf}
                  exclude={owner}
                  likely={likely[key]?.map(([who]) => who)}
                  chances={likely[key] && Object.fromEntries(likely[key])}
                  notPlayer
                  autoFocus={typing === key}
                  tall
                  onDone={() => buttons.current.get(key)?.focus()}
                  value={odd.get(key) ?? ''}
                  empty={t('review.other')}
                  label={t('review.oddWho')}
                  className="w-0 min-w-full"
                  onChange={(who) => save((next) => next.set(key, who || null), picked(key, who))}
                />
              )}
            </div>
          );
        })}
      </div>
      {crops.length > 1 && (gone || !hinted) && <p className="m-0 text-[13px] text-muted-foreground">{t(gone ? 'review.goneHint' : 'review.oddHint')}</p>}
    </div>
  );
}
