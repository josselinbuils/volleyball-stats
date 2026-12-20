import { useEffect, useId, useRef, useState } from 'react';
import { CircleQuestionMark, UserX, type LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';
import { GROUPS, groupName, match, type Group } from '@/lib/match';
import type { Named } from '@/lib/review';
import { useFormat } from '@/lib/format';
import { OptionList, useFieldPlace } from '@/components/Review/OptionList';
import { jerseyOf, matching, pictureOf, playerOptions, type NameOf } from '@/components/Review/helpers/players';
import { Input } from '@/components/ui/input';

/** A field picking one of both teams' players as `playerOptions` gives them, by name (`nameOf`)
 * when they have one or jersey number, or "not a player" if `notPlayer` and "I don't know" if `unknown`: a list under it shows the players its text
 * matches, the first one highlighted; Enter or a click picks the highlighted one, nothing typed too, the arrows move
 * it. A named player shows their picture, in the list and in the field. `value` and `onChange` hold `team:identity`, 'not_player', 'unknown', or '' for `empty` (an emptied
 * field). */
export function PlayerSelect({
  players,
  nameOf,
  exclude,
  likely = [],
  chances,
  notPlayer = false,
  unknown = false,
  autoFocus = false,
  tall = false,
  wanted = false,
  plain = false,
  onDone,
  value,
  empty,
  label,
  className,
  onChange,
}: {
  players: Named[];
  nameOf: NameOf;
  exclude?: { team: Group; identity: number };
  /** Players ("TEAM:IDENTITY") listed first, in this order: those likely on court. */
  likely?: string[];
  /** Each player's chance ("TEAM:IDENTITY": 0 to 1) to be the one, shown beside them from 1%. */
  chances?: Record<string, number>;
  notPlayer?: boolean;
  unknown?: boolean;
  autoFocus?: boolean;
  /** A taller field, its player's picture big enough to tell them. */
  tall?: boolean;
  /** Still to answer: its field stands out. */
  wanted?: boolean;
  /** Its player as text, the field's edge only under the pointer or the keys. */
  plain?: boolean;
  /** Called once a player is picked or the typing given up, to move the focus back. */
  onDone?: () => void;
  value: string;
  empty: string;
  label: string;
  className?: string;
  onChange: (value: string) => void;
}) {
  const { t } = useTranslation();
  const { pct } = useFormat();
  const list = useId();
  const field = useRef<HTMLInputElement>(null);
  const { options, value: shown } = playerOptions(players, nameOf, exclude, value);
  // Numbers repeat across teams: each entry names its team.
  const rank = (key: string) => {
    const k = likely.indexOf(key);
    return k < 0 ? likely.length : k;
  };
  const entries: { key: string; label: string; picture?: string; icon?: LucideIcon; jersey?: number | null; aside?: string }[] = [
    ...(notPlayer ? [{ key: 'not_player', label: t('review.notPlayer'), icon: UserX }] : []),
    ...(unknown ? [{ key: 'unknown', label: t('review.skip'), icon: CircleQuestionMark }] : []),
    ...GROUPS.flatMap((g) =>
      options
        .filter((p) => p.team === g)
        .map((p) => {
          const name = nameOf(p.team, p.identity);
          const jersey = jerseyOf(p, players, nameOf);
          const chance = chances?.[`${p.team}:${p.identity}`] ?? 0;
          return {
            key: `${p.team}:${p.identity}`,
            aside: chance >= 0.01 ? pct(chance) : undefined,
            picture: pictureOf(p, nameOf, Object.values(match.people)),
            jersey,
            label: `${jersey === null ? '' : `#${jersey} `}${name ?? t('player', { n: p.identity })} · ${groupName(t, g)}`,
          };
        }),
    ).sort((a, b) => rank(a.key) - rank(b.key)),
  ];
  const chosen = entries.find((e) => e.key === shown);
  const current = chosen?.label ?? '';
  const [text, setText] = useState(current);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  // Whether the arrows moved the highlight since the field's text last changed: Enter then picks it, even in a field emptied of its player.
  const [moved, setMoved] = useState(false);
  const place = useFieldPlace(field, open);
  // A player given meanwhile (a guess come late) leaves what is being typed.
  const before = useRef(current);
  useEffect(() => {
    setText((typed) => (typed === before.current ? current : typed));
    before.current = current;
  }, [current]);
  const found = matching(entries, text === current ? '' : text);
  // The picture stays while the field shows its player, not once typing starts.
  const picture = text === current ? chosen?.picture : undefined;
  // The blur `onDone` causes runs this render's handler: it would put back the player shown before the pick, or clear the
  // player of a field emptied then left with Escape.
  const picking = useRef(false);
  const leave = () => {
    picking.current = true;
    try {
      onDone?.();
    } finally {
      picking.current = false;
    }
  };
  const pick = (key: string) => {
    setOpen(false);
    setText(entries.find((e) => e.key === key)?.label ?? '');
    if (key !== shown) {
      onChange(key);
    }
    leave();
  };

  return (
    <>
      <span className={cn('relative block', tall ? 'h-12' : 'h-8', className)}>
        {picture && (
          <img src={picture} alt="" className={cn('pointer-events-none absolute top-1/2 left-1 -translate-y-1/2 rounded-sm bg-muted object-cover object-top', tall ? 'h-10 w-7.5' : 'size-6')} />
        )}
        <Input
          ref={field}
          role="combobox"
          aria-expanded={open}
          aria-controls={list}
          aria-activedescendant={open && found[active] ? `${list}-${active}` : undefined}
          aria-label={label}
          placeholder={empty}
          autoFocus={autoFocus}
          value={text}
          onFocus={(e) => {
            // Typing replaces the player shown.
            e.target.select();
            setOpen(true);
            setActive(0);
            setMoved(false);
          }}
          onChange={(e) => {
            setText(e.target.value);
            setActive(0);
            setMoved(false);
            setOpen(true);
          }}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
              e.preventDefault();
              // A closed list opens on its first player highlighted.
              if (open) {
                setActive((k) => Math.max(0, Math.min(found.length - 1, k + (e.key === 'ArrowDown' ? 1 : -1))));
              }
              setOpen(true);
              setMoved(true);
            } else if (e.key === 'Enter') {
              e.preventDefault();
              // The press that opened the list, held: it picks nothing.
              if (e.repeat) {
                return;
              }
              if (!open) {
                setOpen(true);
              } else if (!text.trim() && !moved && shown) {
                // A field emptied of its player, the list untouched: it is cleared.
                setOpen(false);
                onChange('');
              } else if (found[active]) {
                pick(found[active].key);
              }
            } else if (e.key === 'Escape') {
              setText(current);
              setOpen(false);
              leave();
            }
          }}
          onBlur={() => {
            setOpen(false);
            if (picking.current) {
              return;
            }
            if (!text.trim() && shown) {
              onChange('');
            } else {
              setText(current);
            }
          }}
          className={cn(
            'h-full px-1.5',
            wanted && 'border-warning bg-warning/15 dark:bg-warning/15',
            plain && shown && 'border-transparent hover:border-input dark:bg-transparent',
            picture && (tall ? 'pl-10' : 'pl-8'),
          )}
        />
      </span>
      {open && place && found.length > 0 && <OptionList id={list} label={label} place={place} options={found} active={active} onPick={pick} onActive={setActive} />}
    </>
  );
}
