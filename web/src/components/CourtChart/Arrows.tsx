import { Ball } from '@/components/Ball';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { color, playerMark, teamColor, teamEdge, type Contact, type Placed } from '@/lib/match';
import { crowded, type Arrow } from '@/components/CourtChart/helpers/arrows';
import { SvgButton } from '@/components/CourtChart/SvgButton';
import { Tip } from '@/components/Tip';
import { useRoving } from '@/lib/roving';

const DIM = 0.12;

/** Serves and attacks as the ball's flights, coloured by outcome, from the player who played them
 * to the next player or where the ball lands, on the floor or the net. Points and faults lie over the balls still in play;
 * pointing at one flight dims the others and runs dots along it. Many, they leave the players' marks to the one pointed at:
 * on a touch screen a first tap points at a flight, the next replays it. */
export function Arrows({ arrows, describe, onPlay }: { arrows: Arrow[]; describe: (c: Contact) => string; onPlay: (c: Contact) => void }) {
  const { t } = useTranslation();
  const [active, setActive] = useState<number | null>(null);
  const flights = useRef<SVGGElement>(null);
  const many = crowded(arrows);
  // Whether a touch just came down on a flight not pointed at yet.
  const first = useRef(false);
  useRoving(flights);
  const order = [...arrows].sort((a, b) => Number(a.result !== 'play') - Number(b.result !== 'play'));
  const opacity = (a: Arrow) => (active === null || a.from.i === active ? 1 : DIM);

  return (
    <>
      <g ref={flights}>
        {order.map((a) => (
          <SvgButton
            key={a.from.i}
            data-rove
            label={`${describe(a.from)} → ${t(`types.${a.to.type}`).toLowerCase()} · ${t(`results.${a.result}`).toLowerCase()}`}
            onActivate={() => (many && first.current ? setActive(a.from.i) : onPlay(a.from))}
            onPointerDown={(e) => {
              first.current = e.pointerType !== 'mouse' && active !== a.from.i;
            }}
            onKeyDownCapture={() => {
              first.current = false;
            }}
            onMouseEnter={() => setActive(a.from.i)}
            onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(a.from.i)}
            onBlur={() => setActive(null)}
            opacity={opacity(a)}
            className="transition-opacity duration-150"
            style={{ color: color(a.result) }}
          >
            <path d={a.shape} fill="currentColor" fillOpacity={a.result === 'play' && active !== a.from.i ? 0.5 : 0.9} />
            {active === a.from.i && <path d={a.curve} className="flight-flow" />}
            <path d={a.curve} fill="none" stroke="transparent" strokeWidth={0.8} />
          </SvgButton>
        ))}
      </g>
      {/* The players and balls above the flights; a click goes through to the flight. */}
      <g aria-hidden pointerEvents="none">
        {(many ? order.filter((a) => a.from.i === active) : order).map((a) => (
          <g key={a.from.i} opacity={opacity(a)} className="transition-opacity duration-150">
            {a.landing ? <Ball x={a.to.x} y={a.to.y} /> : <Dot c={a.to} />}
            <Dot c={a.from} />
          </g>
        ))}
      </g>
    </>
  );
}

/** A player's dot in their team's colour, with their mark when known and their name on hover. */
function Dot({ c }: { c: Placed }) {
  const mark = playerMark(c.person);
  return (
    <Tip label={c.name}>
      <g>
        <circle cx={c.x} cy={c.y} className="dot-mark" fill={teamColor(c.g)} stroke={teamEdge(c.g)} />
        {mark !== null && (
          <text x={c.x} y={c.y} className="dot-text" fill={`var(--team${c.g}-text)`}>
            {mark}
          </text>
        )}
      </g>
    </Tip>
  );
}
