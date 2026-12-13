import { useEffect, useLayoutEffect, useRef, useState, type MouseEvent, type RefObject } from 'react';
import { useTranslation } from 'react-i18next';
import { useKeydown } from '@/hooks/useKeydown';
import { covered, typing } from '@/lib/keys';
import { actionOf, useShortcuts } from '@/components/Review/helpers/shortcuts';
import { withKey } from '@/components/Review/KeyHint';
import { ChevronLeft, ChevronRight, Maximize2, ZoomIn, ZoomOut } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { clock } from '@/lib/format';
import { contacts, groupName, match, playerLabel, teamColor, teamEdge, type Group } from '@/lib/match';
import type { Span } from '@/components/Review/helpers/report';
import { isTouch, labelled, noBall } from '@/helpers/contacts';
import type { ReportChanges, Timeout } from '@/lib/review';
import { scrolledTo, tickStep, zoomed, type View } from '@/components/Review/helpers/timeline';
import { Hint, Tip } from '@/components/Tip';

/** The closest zoom, in pixels a second: a touch a few pixels from the next. */
const MAX_SCALE = 40;
/** Each zoom button's step. */
const STEP = 2;
/** After the user scrolls the bar, it stops following the video this long. */
const HOLD_MS = 3000;
const HEIGHT = 64;

/** The whole match on one bar under the video: each rally a band, its winner's colour along its
 * bottom, orange with a warning, else green once checked, the sets parted; buttons go to the rally
 * to check (a warning, or not checked) before or after the video; each touch a tick in its team's colour (grey once removed), the viewers'
 * reports as red flags and the warnings as orange ones, the corrections saved and not applied as dots, the timeouts as dashed bands, green once their team is known. A click moves the video there.
 * It zooms (buttons, or ctrl/⌘ and the wheel or a pinch, around the pointer) and scrolls sideways,
 * following the video unless just scrolled, or the part of the match the touches' list was scrolled to, shaded. */
export function MatchTimeline({
  rallies,
  now,
  saved,
  reports,
  warnings,
  green,
  warned,
  comments,
  timeouts,
  title,
  showView,
  onSeek,
}: {
  /** As they stand with the corrections. */
  rallies: Span[];
  now: number;
  saved: Partial<ReportChanges>;
  reports: { time: number }[];
  warnings: { time: number }[];
  /** The rallies checked with no report open since, by their key: green. */
  green: Set<number>;
  /** The rallies with a warning, by their key: orange. */
  warned: Set<number>;
  /** The owner's notes on the rallies, by their key: a mark above each. */
  comments: Record<number, string>;
  /** Each a grey dashed band. */
  timeouts: Timeout[];
  /** The video's rally, else the match. */
  title?: string | null;
  /** Set to what shades a part of the match, null for none. */
  showView: RefObject<((view: View | null) => void) | null>;
  onSeek: (time: number) => void;
}) {
  const { t } = useTranslation();
  const { shownKey } = useShortcuts();
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = box.current;
    if (!el) {
      return;
    }
    const observer = new ResizeObserver(() => setWidth(el.clientWidth));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  const fit = width ? width / match.duration : 0;
  const [chosen, setChosen] = useState<number | null>(null);
  const scale = Math.max(fit, chosen ?? fit);
  // The moment to keep under the same x after a zoom.
  const anchor = useRef<{ time: number; x: number } | null>(null);
  const zoom = (factor: number, x?: number) => {
    const el = box.current;
    if (!el || !fit) {
      return;
    }
    const at = x ?? Math.min(el.clientWidth, Math.max(0, now * scale - el.scrollLeft));
    anchor.current = { time: (el.scrollLeft + at) / scale, x: at };
    setChosen(zoomed(scale, factor, fit, MAX_SCALE));
  };
  useLayoutEffect(() => {
    const el = box.current;
    if (el && anchor.current) {
      el.scrollLeft = anchor.current.time * scale - anchor.current.x;
      anchor.current = null;
    }
  }, [scale]);
  // ctrl/⌘ and the wheel (a trackpad's pinch sends it so) zoom; the page must not.
  const zoomRef = useRef(zoom);
  zoomRef.current = zoom;
  useEffect(() => {
    const el = box.current;
    if (!el) {
      return;
    }
    const onWheel = (event: WheelEvent) => {
      if (event.ctrlKey || event.metaKey) {
        event.preventDefault();
        zoomRef.current(Math.exp(-event.deltaY * 0.01), event.clientX - el.getBoundingClientRect().left);
      }
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []);
  // Following the video: back in view a third from the left when it leaves it.
  const scrolled = useRef(0);
  const follow = () => {
    const el = box.current;
    if (!el || Date.now() - scrolled.current < HOLD_MS) {
      return;
    }
    const x = now * scale;
    if (x < el.scrollLeft || x > el.scrollLeft + el.clientWidth - 16) {
      el.scrollLeft = x - el.clientWidth / 3;
    }
  };
  useEffect(follow, [now, scale]);
  const showPart = (view: View | null) => {
    const el = box.current;
    if (el && view) {
      scrolled.current = Date.now();
      el.scrollLeft = scrolledTo(el.scrollLeft, el.clientWidth, view.from * scale, view.to * scale);
    } else {
      scrolled.current = 0;
      follow();
    }
  };

  const removed = new Set((saved.touches ?? []).filter((c) => c.player === 'none').map((c) => c.frame));
  const touches = [
    ...contacts
      .filter((c) => isTouch(c) || noBall(c))
      .map((c) => ({ key: `c${c.i}`, time: c.t, team: c.g, removed: removed.has(c.f ?? Math.round(c.t * match.fps)), label: touchLabel(t, c.type, labelled(c), c.g, c.person) })),
    ...(saved.added ?? []).map((a) => ({ key: `a${a.frame}`, time: a.frame / match.fps, team: a.team, removed: false, label: touchLabel(t, a.type, a.result, a.team, null) })),
  ];
  const marks = [...(saved.touches ?? []), ...(saved.added ?? [])].map((c) => c.frame / match.fps);
  const step = tickStep(scale || 1);
  const total = Math.max(width, match.duration * scale);
  const sets = rallies.filter((r, k) => k === 0 || r.set !== rallies[k - 1].set);
  const toCheck = rallies.filter((r) => warned.has(r.key) || !green.has(r.key));
  const previous = toCheck.findLast((r) => r.end < now);
  const next = toCheck.find((r) => r.start > now + 0.5);
  useKeydown((event) => {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || event.repeat || typing(event.target) || covered()) {
      return;
    }
    if (actionOf('match', event) === 'nextToCheck' && next) {
      event.preventDefault();
      onSeek(next.start);
    }
  });
  const seekTo = (event: MouseEvent<SVGSVGElement>) => {
    const left = event.currentTarget.getBoundingClientRect().left;
    onSeek(Math.min(match.duration, Math.max(0, (event.clientX - left) / scale)));
  };

  return (
    <div className="grid gap-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium tabular-nums">{title ?? t('review.timeline')}</span>
        <div className="flex items-center gap-1">
          <Tip label={t('review.previousToCheck')}>
            <Button variant="outline" size="icon" className="size-8 bg-card" aria-label={t('review.previousToCheck')} disabled={!previous} onClick={() => previous && onSeek(previous.start)}>
              <ChevronLeft aria-hidden />
            </Button>
          </Tip>
          <span className="text-sm tabular-nums">{t('review.toCheck', { count: toCheck.length })}</span>
          <Tip label={withKey(t, t('review.nextToCheck'), shownKey('nextToCheck'))}>
            <Button variant="outline" size="icon" className="size-8 bg-card" aria-label={t('review.nextToCheck')} disabled={!next} onClick={() => next && onSeek(next.start)}>
              <ChevronRight aria-hidden />
            </Button>
          </Tip>
        </div>
        <Hint label={t('review.matchIntro')} />
        <div className="ml-auto flex gap-1">
          <Tip label={t('review.zoomOutTimeline')}>
            <Button variant="outline" size="icon" className="size-8 bg-card" aria-label={t('review.zoomOutTimeline')} disabled={scale <= fit} onClick={() => zoom(1 / STEP)}>
              <ZoomOut aria-hidden />
            </Button>
          </Tip>
          <Tip label={t('review.zoomInTimeline')}>
            <Button variant="outline" size="icon" className="size-8 bg-card" aria-label={t('review.zoomInTimeline')} disabled={scale >= MAX_SCALE} onClick={() => zoom(STEP)}>
              <ZoomIn aria-hidden />
            </Button>
          </Tip>
          <Button variant="outline" size="sm" className="bg-card" disabled={scale <= fit} onClick={() => setChosen(null)}>
            <Maximize2 aria-hidden />
            {t('review.wholeMatch')}
          </Button>
        </div>
      </div>
      <div ref={box} className="overflow-x-auto overscroll-x-contain rounded-md border bg-card" onScroll={() => (scrolled.current = Date.now())} onPointerDown={() => (scrolled.current = Date.now())}>
        {width > 0 && (
          <svg width={total} height={HEIGHT} className="block cursor-pointer select-none" onClick={seekTo} aria-label={t('review.timeline')}>
            {timeouts.map((o) => (
              <Tip key={o.start} label={`${t('review.timeout')} · ${clock(o.start / match.fps)}${o.team ? ` · ${groupName(t, o.team)}` : ''}`}>
                <rect
                  x={(o.start / match.fps) * scale}
                  y={14}
                  width={Math.max(3, ((o.end - o.start) / match.fps) * scale)}
                  height={26}
                  fill={o.team ? 'var(--success-fill)' : 'var(--muted-foreground)'}
                  fillOpacity={0.2}
                  stroke={o.team ? 'var(--success)' : 'var(--muted-foreground)'}
                  strokeDasharray="3 2"
                />
              </Tip>
            ))}
            {rallies.map((r) => (
              <g key={r.key}>
                <Tip
                  label={`${t('review.reportRally', { n: r.n, from: clock(r.start), to: clock(r.end) })}${r.winner ? ` · ${t('review.wonBy', { team: groupName(t, r.winner) })}` : r.redo ? ` · ${t('review.reportRedo')}` : ''}${r.wrongCall ? ` · ${t('review.reportWrongCall')}` : ''}`}
                >
                  <rect
                    x={r.start * scale}
                    y={14}
                    width={Math.max(3, (r.end - r.start) * scale)}
                    height={26}
                    rx={Math.min(3, ((r.end - r.start) * scale) / 2)}
                    className={warned.has(r.key) ? 'fill-warning/70' : green.has(r.key) ? 'fill-success-fill/60' : 'fill-muted-foreground/25'}
                  />
                </Tip>
                {r.winner && <rect x={r.start * scale} y={36} width={Math.max(1, (r.end - r.start) * scale)} height={4} fill={teamColor(r.winner)} stroke={teamEdge(r.winner)} strokeWidth={0.75} />}
                {/* Its number, where the band has room for it. */}
                {(r.end - r.start) * scale >= 22 && (
                  <text x={r.start * scale + 3} y={24} className="pointer-events-none fill-muted-foreground text-[9px] tabular-nums">
                    {r.n}
                  </text>
                )}
              </g>
            ))}
            {sets.map((r) => (
              <g key={`s${r.set}`}>
                {r !== rallies[0] && <line x1={r.start * scale - 4} x2={r.start * scale - 4} y1={0} y2={44} className="stroke-foreground" strokeDasharray="3 3" />}
                <text x={r.start * scale + 2} y={10} className="fill-muted-foreground text-[10px]">
                  {t('set', { n: r.set })}
                </text>
              </g>
            ))}
            {touches.map((c) => (
              // Outlined: a white jersey's touch stands out from the bar.
              <Tip key={c.key} label={`${clock(c.time)} · ${c.label}`}>
                <rect
                  x={c.time * scale - (scale > 4 ? 1.5 : 1)}
                  y={26}
                  width={scale > 4 ? 3 : 2}
                  height={9}
                  fill={c.removed ? 'none' : teamColor(c.team)}
                  stroke={c.removed ? 'var(--muted-foreground)' : teamEdge(c.team)}
                  strokeWidth={0.75}
                  strokeDasharray={c.removed ? '2 1' : undefined}
                />
              </Tip>
            ))}
            {marks.map((time, k) => (
              <circle key={k} cx={time * scale} cy={7} r={2.5} className="fill-muted-foreground" />
            ))}
            {rallies.flatMap((r) =>
              comments[r.key]
                ? [
                    <Tip key={`c${r.key}`} label={comments[r.key]}>
                      <path d={`M ${((r.start + r.end) / 2) * scale} 3 l 4 4 l -4 4 l -4 -4 z`} className="fill-foreground/70" />
                    </Tip>,
                  ]
                : [],
            )}
            {warnings.map((w, k) => (
              <Flag key={k} x={w.time * scale} warning />
            ))}
            {reports.map((r, k) => (
              <Flag key={k} x={r.time * scale} />
            ))}
            {Array.from({ length: Math.floor(match.duration / step) + 1 }, (_, k) => k * step).map((time) => (
              <g key={time}>
                <line x1={time * scale} x2={time * scale} y1={44} y2={48} className="stroke-muted-foreground" />
                <text x={time * scale + 2} y={58} className="fill-muted-foreground text-[10px] tabular-nums">
                  {clock(time)}
                </text>
              </g>
            ))}
            <Viewed show={showView} scale={scale} onShow={showPart} />
            <line x1={now * scale} x2={now * scale} y1={0} y2={HEIGHT} className="stroke-foreground" strokeWidth={2} />
          </svg>
        )}
      </div>
    </div>
  );
}

/** The part of the match the touches' list shows, shaded: on its own, for the bar not to render at each step of the scroll. */
function Viewed({ show, scale, onShow }: { show: RefObject<((view: View | null) => void) | null>; scale: number; onShow: (view: View | null) => void }) {
  const [view, setView] = useState<View | null>(null);
  const onShowRef = useRef(onShow);
  onShowRef.current = onShow;
  useEffect(() => {
    show.current = (next) => {
      setView(next);
      onShowRef.current(next);
    };
    return () => {
      show.current = null;
    };
  }, [show]);
  return view && <rect x={view.from * scale} y={1} width={Math.max(6, (view.to - view.from) * scale)} height={HEIGHT - 2} rx={4} className="pointer-events-none fill-foreground/6" />;
}

function Flag({ x, warning = false }: { x: number; warning?: boolean }) {
  return (
    <g className={warning ? 'text-warning' : 'text-destructive'}>
      <line x1={x} x2={x} y1={2} y2={40} stroke="currentColor" strokeWidth={1.5} />
      <path d={`M ${x} 2 l 7 3 l -7 3 z`} fill="currentColor" />
    </g>
  );
}

/** A touch in a tip: its action and how it ended, its team, its player when known. */
function touchLabel(t: ReturnType<typeof useTranslation>['t'], type: string, result: string, team: Group, person: number | null): string {
  return [t(`actions.${type}.${result}`, { defaultValue: t(`types.${type}`) }), groupName(t, team), playerLabel(t, person)].filter(Boolean).join(' · ');
}
