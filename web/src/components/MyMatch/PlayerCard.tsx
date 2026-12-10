import { useEffect, useRef, useState } from 'react';
import { Check, Copy, Download } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { ContextMenu, ContextMenuContent, ContextMenuItem, ContextMenuTrigger } from '@/components/ui/context-menu';
import type { TFunction } from 'i18next';
import { cn } from '@/lib/utils';
import { useFormat } from '@/lib/format';
import { CARD_SHADE } from '@/helpers/colors';
import { groupName, match, contacts as allContacts, playerLabel, playerMark, teamColor, type Contact, type Group } from '@/lib/match';
import { usePlayer } from '@/lib/player';
import { contactClips } from '@/lib/playlist';
import { cardPicture, SHIELD } from '@/components/Stats/helpers/cardPicture';
import { fileName, saveFile } from '@/components/MyMatch/helpers/saveFile';
import type { Best } from '@/components/Stats/helpers/best';
import type { Stat } from '@/components/Stats/helpers/stats';
import { GOLD_CSS, Mvp } from '@/components/Stats/Mvp';
import type { Row } from '@/components/Stats/StatsTable';
import { Tip } from '@/components/Tip';

const SIX: Stat[] = ['serves', 'receptions', 'sets', 'attacks', 'blocks', 'digs'];
// The stars over a hovered picture: left and top (% of the picture), size (px), delay (s).
const SPARKLES: [number, number, number, number][] = [
  [10, 12, 16, 0],
  [66, 6, 12, 0.35],
  [74, 44, 18, 0.7],
  [20, 56, 11, 1.05],
];
const SHIELD_CSS = `polygon(${SHIELD.map(([x, y]) => `${x}% ${y}%`).join(', ')})`;

export type CardRow = Row & { key: number };
interface CardProps {
  row: CardRow;
  g: Group;
  mvp?: Best;
}

/** A count that plays its touches, in the card's own style; 0 for none. */
function Play({ stat, row, className }: { stat: Stat; row: CardRow; className?: string }) {
  const { t } = useTranslation();
  const f = useFormat();
  const { play } = usePlayer();
  const picked: Contact[] = row.stats[stat];
  const title = (tr: TFunction) => `${tr(`stats.names.${stat}`)}, ${row.title(tr)}`;
  if (!picked.length) {
    return <span className={cn('opacity-60', className)}>0</span>;
  }
  return (
    <Tip label={t('watchN', { count: picked.length })}>
      <button
        type="button"
        aria-label={`${f.num(picked.length)} · ${title(t)} · ${t('watchN', { count: picked.length })}`}
        className={cn('rounded-sm underline-offset-4 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-current/50', className)}
        onClick={() => play(title, contactClips(picked, match.duration, allContacts))}
      >
        {f.num(picked.length)}
      </button>
    </Tip>
  );
}

// How long the button under the card says it was copied.
const COPIED_MS = 2000;

/** The name a card shows: the one given, else the number. */
function cardName(t: TFunction, person: number): string {
  return match.people[person]?.name ?? playerLabel(t, person) ?? '';
}

/** A player's collection card, shaped like a FIFA card, with their picture, number, name and counts, each
 * count playing its moments, the MVP's marked. */
export function PlayerCard({ row: r, g, mvp }: CardProps) {
  const { t } = useTranslation();
  const photo = match.people[r.key]?.photo;
  // Its menu (right click, a long press on phones) saves the card as a picture, or copies it; a phone
  // shares it instead of saving.
  const card = useRef<HTMLElement>(null);
  const picture = (then: (blob: Blob) => void) => {
    const colour = getComputedStyle(document.documentElement).getPropertyValue(`--team${g}`).trim();
    if (card.current) {
      cardPicture(card.current, colour).toBlob((blob) => blob && then(blob));
    }
  };
  const save = (blob: Blob) => saveFile(new File([blob], `carte-${fileName(cardName(t, r.key))}.png`, { type: 'image/png' }));
  // The clipboard takes the picture still being drawn, within the click; refused (no permission), the card is saved instead.
  const copy = () =>
    void navigator.clipboard
      .write([new ClipboardItem({ 'image/png': new Promise<Blob>((resolve) => picture(resolve)) })])
      .then(() => setCopied(true))
      .catch(() => picture(save));
  // The menu closes as it copies: the button below says it a moment.
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) {
      return;
    }
    const done = setTimeout(() => setCopied(false), COPIED_MS);
    return () => clearTimeout(done);
  }, [copied]);
  // A page in plain http (the local network's) has no clipboard for pictures: no Copy then.
  const copies = typeof ClipboardItem !== 'undefined' && typeof navigator.clipboard?.write === 'function';
  return (
    <div className="grid gap-2">
      <ContextMenu>
        <ContextMenuTrigger asChild>
          <article ref={card} className="group/photo aspect-[5/7] p-[5px] drop-shadow-md" style={{ clipPath: SHIELD_CSS, background: GOLD_CSS }}>
            <div
              className="relative flex h-full flex-col overflow-hidden"
              style={{
                clipPath: SHIELD_CSS,
                background: `linear-gradient(160deg, ${teamColor(g)}, color-mix(in oklch, ${teamColor(g)} ${CARD_SHADE * 100}%, black))`,
                color: `var(--team${g}-card-text)`,
              }}
            >
              <div
                aria-hidden
                className="absolute inset-0 opacity-25"
                style={{ backgroundImage: 'radial-gradient(currentColor 1px, transparent 1.5px)', backgroundSize: '9px 9px', maskImage: 'linear-gradient(135deg, black, transparent 65%)' }}
              />
              <div className="relative flex min-h-0 flex-1 gap-2 px-[9%] pt-[13%]">
                <div className="grid content-start justify-items-center gap-1.5 pt-2">
                  <span className="text-5xl leading-none font-black tabular-nums">{playerMark(r.key)}</span>
                  <span className="max-w-16 text-center text-[10px] leading-tight font-bold uppercase">{groupName(t, g)}</span>
                  {mvp && <Mvp stats={mvp.stats} seconds={mvp.seconds} className="mt-1" />}
                </div>
                {photo ? (
                  <div className="relative ml-auto h-full min-w-0" style={{ maskImage: 'linear-gradient(to bottom, black 70%, transparent)' }}>
                    <img src={photo} alt="" loading="lazy" className="h-full object-cover object-top" />
                    {/* A few stars twinkling over the picture while it is hovered. */}
                    {SPARKLES.map(([left, top, size, delay]) => (
                      <svg
                        key={`${left}${top}`}
                        aria-hidden
                        viewBox="0 0 24 24"
                        className="sparkle absolute"
                        style={{ left: `${left}%`, top: `${top}%`, width: size, height: size, animationDelay: `${delay}s` }}
                      >
                        <path d="M12 0C13 8 16 11 24 12C16 13 13 16 12 24C11 16 8 13 0 12C8 11 11 8 12 0Z" />
                      </svg>
                    ))}
                  </div>
                ) : (
                  // No picture: a silhouette in the card's colours, fading out above the name like a picture.
                  <svg
                    data-silhouette
                    aria-hidden
                    viewBox="0 0 60 80"
                    className="mb-2 ml-auto h-[88%] self-start opacity-35"
                    fill="currentColor"
                    style={{ maskImage: 'linear-gradient(to bottom, black 60%, transparent)' }}
                  >
                    <circle cx="30" cy="24" r="13" />
                    <path d="M4 80C4 57 16 45 30 45S56 57 56 80Z" />
                  </svg>
                )}
              </div>
              <h3 data-rule="bottom" className="relative mx-[9%] border-b border-current/40 pb-1 text-center text-xl font-black tracking-wide uppercase [overflow-wrap:anywhere]">
                {cardName(t, r.key)}
              </h3>
              {/* Each number above its label: room for a whole match's counts. */}
              <dl className="relative mx-[7%] my-2 grid grid-cols-3 gap-y-1.5">
                {SIX.map((stat, k) => (
                  <div key={stat} data-rule={k % 3 > 0 ? 'left' : undefined} className={cn('flex min-w-0 flex-col-reverse items-center', k % 3 > 0 && 'border-l border-current/30')}>
                    <dt className="max-w-full truncate px-0.5 text-[9.5px] font-semibold tracking-tight uppercase">{t(`stats.names.${stat}`)}</dt>
                    <dd className="m-0 text-xl leading-tight font-black tabular-nums">
                      <Play stat={stat} row={r} />
                    </dd>
                  </div>
                ))}
              </dl>
              <Totals row={r} className="relative pb-[13%] text-xs font-semibold" />
            </div>
          </article>
        </ContextMenuTrigger>
        <ContextMenuContent>
          <ContextMenuItem onSelect={() => picture((blob) => save(blob))}>
            <Download aria-hidden />
            {t('players.cards.download')}
          </ContextMenuItem>
          {copies && (
            <ContextMenuItem onSelect={copy}>
              <Copy aria-hidden />
              {t('players.cards.copy')}
            </ContextMenuItem>
          )}
        </ContextMenuContent>
      </ContextMenu>
      <Button variant="outline" className="w-full" onClick={() => picture((blob) => save(blob))}>
        {copied ? <Check aria-hidden /> : <Download aria-hidden />}
        <span role="status">{t(copied ? 'players.cards.copied' : 'players.cards.download')}</span>
      </Button>
    </div>
  );
}

/** "3 points · 1 faute", each playing its moments. */
function Totals({ row, className }: { row: CardRow; className?: string }) {
  const { t } = useTranslation();
  return (
    <span className={cn('flex justify-center gap-3', className)}>
      {(['points', 'faults'] as const).map((stat) => (
        <span key={stat}>
          <Play stat={stat} row={row} className="font-black" /> {t(`players.cards.${stat}`, { count: row.stats[stat].length })}
        </span>
      ))}
    </span>
  );
}
