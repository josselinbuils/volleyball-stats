import { useEffect, useRef, useState, type FormEvent, type MouseEvent, type PointerEvent } from 'react';
import { Check, EyeOff, LoaderCircle, Maximize, Minimize, RotateCcw, Undo2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ErrorNote } from '@/components/ErrorNote';
import { Tip } from '@/components/Tip';
import { Button } from '@/components/ui/button';
import { useFullscreen } from '@/hooks/useFullscreen';
import { useRunning } from '@/hooks/useRunning';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { cn } from '@/lib/utils';
import { INPUT, call } from '@/lib/app';
import { explain, type Explained } from '@/lib/errors';
import { GymList, gymLabel, useGyms, type Gym } from './Gyms';
import { COURT_LINES, LANDMARKS, MIN_CLICKS, imageUrl, nextLandmark } from './helpers/setup';

// The magnifier: its radius in screen pixels and how much it enlarges the picture as shown.
const LENS = 70;
const ZOOM = 4;

/** Where the court's points are on the court sketch, in its SVG units (1 per metre, the far side up). */
const sketch = (x: number, y: number) => ({ cx: x + 10.5, cy: y + 6.5 });

/** The match's court: looked for again in a gym the owner names (the camera stood elsewhere there), else placed by hand,
 * the first time in a gym: a click on each point the sketch shows (on the line: a click snaps only a few pixels,
 * court.CLICK_REACH), then the gym's name, for its next matches to find it alone. From the court found (or the search's
 * nearest miss, or the clicks before), only its wrong points moved: the match's court is its own, the others' stay. */
export function CourtDialog({ match, onClose }: { match: string; onClose: (placed: boolean) => void }) {
  const { t } = useTranslation();
  const [gyms, setGyms, error] = useGyms();
  // Where the placement starts: undefined while it comes, null when from nothing.
  const [start, setStart] = useState<Start | null | undefined>(undefined);
  const [startError, setStartError] = useState<Explained | null>(null);
  useEffect(() => {
    void call<Start>(`court/start?match=${encodeURIComponent(match)}`).then((r) => {
      setStart(r.ok && r.clicks ? r : null);
      setStartError(r.ok ? null : explain(t, r.error));
    });
  }, [match, t]);
  const fixing = !!start?.clicks && Object.keys(start.clicks).length > 0;
  const fit = async (clicks: Clicks, court: string) => {
    const r = await call('court/fit', { match, clicks, court });
    if (!r.ok) {
      return explain(t, r.error);
    }
    onClose(true);
    return null;
  };
  const search = async (gym: string) => {
    const r = await call('court/auto', { match, gym });
    if (!r.ok) {
      return explain(t, r.error);
    }
    onClose(true);
    return null;
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose(false)}>
      <DialogContent
        className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-5xl"
        // A click beside it keeps what was typed or clicked: it closes by its cross or Escape.
        onInteractOutside={(event) => event.preventDefault()}
      >
        <DialogHeader>
          <DialogTitle>{t('app.court.title')}</DialogTitle>
          <DialogDescription>{t(gyms?.length ? 'app.court.introKnown' : fixing ? 'app.court.fix' : 'app.court.intro')}</DialogDescription>
        </DialogHeader>
        {gyms?.length !== 0 && (
          <section className="grid gap-2">
            <h3 className="font-medium">{t('app.court.known')}</h3>
            <GymList gyms={gyms} onChange={setGyms} onSearch={search} />
            <h3 className="mt-2 font-medium">{t('app.court.byHand')}</h3>
            {gyms && start === null && <p className="text-sm text-muted-foreground">{t('app.court.intro')}</p>}
          </section>
        )}
        {error && <ErrorNote {...error} />}
        {startError && <ErrorNote {...startError} />}
        {start === undefined ? (
          <p role="status" className="flex items-center gap-2 text-muted-foreground">
            <LoaderCircle aria-hidden className="size-4 animate-spin" />
            {t('app.court.loading')}
          </p>
        ) : (
          <CourtPlacer src={imageUrl(match, 'background')} gyms={gyms} start={start} onFit={fit} />
        )}
      </DialogContent>
    </Dialog>
  );
}

export type Clicks = Record<string, [number, number]>;
/** Each landmark placed: its place in the picture's pixels, or null when hidden. */
export type Placed = Record<string, [number, number] | null>;
/** Where a placement starts (app.court_start): the court found or placed before, its gym as shown. */
export type Start = { gym?: string | null; clicks?: Placed };

/** The clicks on a picture of the court, then the gym's name: `onFit` sends them, answering why it failed, or null.
 * From `start`, its points shown, to move only the wrong ones: dragged, or tapped then put in place by a click. Full
 * screen, the picture as large as the screen lets it, its buttons and the name around it. */
export function CourtPlacer({ src, gyms, start, onFit }: { src: string; gyms: Gym[] | null; start?: Start | null; onFit: (clicks: Clicks, court: string) => Promise<Explained | null> }) {
  const { t } = useTranslation();
  const image = useRef<HTMLImageElement>(null);
  const block = useRef<HTMLDivElement>(null);
  const [full, toggleFull] = useFullscreen(block);
  const [placed, setPlaced] = useState<Placed>(() => ({ ...start?.clicks }));
  // The placements before each change, for "Annuler le dernier".
  const [history, setHistory] = useState<Placed[]>([]);
  // A point tapped to move: the next click on the picture puts it there.
  const [chosen, setChosen] = useState<string | null>(null);
  // The point dragged, and whether it moved since it was taken (a tap that does not move chooses it).
  const drag = useRef<{ id: string; moved: boolean } | null>(null);
  const [dragging, setDragging] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [unreadable, setUnreadable] = useState(false);
  const [lens, setLens] = useState<{ x: number; y: number } | null>(null);
  const [name, setName] = useState(start?.gym ?? '');
  const [error, setError] = useState<Explained | null>(null);
  const current = chosen ?? nextLandmark(placed);
  const clicks: Clicks = Object.fromEntries(Object.entries(placed).filter((e): e is [string, [number, number]] => !!e[1]));
  const enough = Object.keys(clicks).length >= MIN_CLICKS;
  const fixing = !!start?.clicks && Object.keys(start.clicks).length > 0;

  const change = (next: Placed) => {
    setHistory((h) => [...h, placed]);
    setPlaced(next);
  };
  /** The picture's pixel under a pointer, and the pointer's place on the picture as shown. */
  const at = (event: { clientX: number; clientY: number }) => {
    const img = image.current!;
    const box = img.getBoundingClientRect();
    const x = Math.min(Math.max(event.clientX - box.left, 0), box.width);
    const y = Math.min(Math.max(event.clientY - box.top, 0), box.height);
    return { pixel: [(x / box.width) * img.naturalWidth, (y / box.height) * img.naturalHeight] as [number, number], shown: { x, y } };
  };
  const place = (event: MouseEvent<HTMLImageElement>) => {
    if (!current) {
      return;
    }
    change({ ...placed, [current]: at(event).pixel });
    setChosen(null);
  };
  const take = (id: string) => (event: PointerEvent<HTMLSpanElement>) => {
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { id, moved: false };
    setDragging(id);
    setHistory((h) => [...h, placed]);
  };
  const move = (event: PointerEvent<HTMLSpanElement>) => {
    const held = drag.current;
    if (!held) {
      return;
    }
    const { pixel, shown } = at(event);
    held.moved = true;
    setPlaced((p) => ({ ...p, [held.id]: pixel }));
    setLens(shown);
  };
  const drop = () => {
    const held = drag.current;
    drag.current = null;
    setDragging(null);
    setLens(null);
    if (held && !held.moved) {
      // A tap: nothing changed, the point is chosen to be put elsewhere by a click.
      setHistory((h) => h.slice(0, -1));
      setChosen((c) => (c === held.id ? null : held.id));
    }
  };
  const [fitting, run] = useRunning();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run('fit', async () => setError(await onFit(clicks, name.trim())));
  };
  const shown = image.current;
  const magnified = dragging ?? current;

  return (
    <div ref={block} className={cn('grid gap-4', full && 'h-dvh grid-rows-[auto_minmax(0,1fr)] overflow-y-auto bg-background p-4')}>
      <div className="flex flex-wrap items-center gap-3">
        <svg viewBox="0 0 21 13" className="h-20 shrink-0" aria-hidden>
          <rect x={1.5} y={2} width={18} height={9} className="fill-none stroke-muted-foreground" strokeWidth={0.15} />
          {[-3, 0, 3].map((x) => (
            <line key={x} x1={x + 10.5} x2={x + 10.5} y1={2} y2={11} className="stroke-muted-foreground" strokeWidth={x ? 0.1 : 0.2} />
          ))}
          {LANDMARKS.map(([id, x, y]) => (
            <circle key={id} {...sketch(x, y)} r={id === magnified ? 0.7 : 0.35} className={id === magnified ? 'fill-destructive' : placed[id] ? 'fill-foreground' : 'fill-muted-foreground/50'} />
          ))}
        </svg>
        <p className="min-w-0 flex-1 font-medium">{current ? t('app.court.click', { point: t(`app.court.point.${current}`) }) : t(fixing ? 'app.court.fix' : 'app.court.allDone')}</p>
        <div className="flex flex-wrap gap-2">
          {current && (
            <Button variant="outline" onClick={() => (change({ ...placed, [current]: null }), setChosen(null))}>
              <EyeOff aria-hidden />
              {t('app.court.hidden')}
            </Button>
          )}
          <Button variant="outline" disabled={!history.length} onClick={() => (setPlaced(history[history.length - 1]), setHistory((h) => h.slice(0, -1)), setChosen(null))}>
            <Undo2 aria-hidden />
            {t('app.court.undo')}
          </Button>
          {fixing && (
            <Button variant="outline" disabled={!Object.keys(placed).length} onClick={() => (change({}), setChosen(null))}>
              <RotateCcw aria-hidden />
              {t('app.court.restart')}
            </Button>
          )}
          {document.fullscreenEnabled && (
            <Tip label={t(full ? 'exitFullscreen' : 'fullscreen')}>
              <Button variant="outline" size="icon" aria-label={t(full ? 'exitFullscreen' : 'fullscreen')} onClick={toggleFull}>
                {full ? <Minimize aria-hidden /> : <Maximize aria-hidden />}
              </Button>
            </Tip>
          )}
        </div>
      </div>
      {/* Full screen, the picture fits the room left (`cq` units: the box's size), its points placed on it as before. */}
      <div className={cn(full && 'grid min-h-0 place-items-center')} style={full ? { containerType: 'size' } : undefined}>
        <div className="relative" style={full ? { width: `min(100cqw, 100cqh * ${shown && loaded ? shown.naturalWidth / shown.naturalHeight : 16 / 9})` } : undefined}>
          {!loaded && <p className={cn('py-12 text-center', unreadable ? 'text-destructive' : 'text-muted-foreground')}>{t(unreadable ? 'app.court.noPicture' : 'app.court.loading')}</p>}
          <img
            ref={image}
            src={src}
            alt={t('app.court.picture')}
            onLoad={() => setLoaded(true)}
            onError={() => setUnreadable(true)}
            onClick={place}
            onMouseMove={(e) => !drag.current && setLens(at(e).shown)}
            onMouseLeave={() => !drag.current && setLens(null)}
            className={cn('w-full rounded-md select-none', current ? 'cursor-crosshair' : 'cursor-default', !loaded && 'hidden')}
            draggable={false}
          />
          {loaded && shown && (
            // The court's lines between the points placed, to see which are wrong.
            <svg viewBox={`0 0 ${shown.naturalWidth} ${shown.naturalHeight}`} className="pointer-events-none absolute inset-0 size-full" aria-hidden>
              {COURT_LINES.flatMap((line) =>
                line.slice(1).map((b, k) => {
                  const p = placed[line[k]];
                  const q = placed[b];
                  return p && q ? <line key={`${line[k]}-${b}`} x1={p[0]} y1={p[1]} x2={q[0]} y2={q[1]} stroke="yellow" strokeOpacity={0.8} strokeWidth={2} vectorEffect="non-scaling-stroke" /> : null;
                }),
              )}
            </svg>
          )}
          {loaded &&
            shown &&
            LANDMARKS.map(([id]) => {
              const p = placed[id];
              return p ? (
                <span
                  key={id}
                  aria-hidden
                  onPointerDown={take(id)}
                  onPointerMove={move}
                  onPointerUp={drop}
                  onPointerCancel={drop}
                  className="absolute flex size-6 -translate-x-1/2 -translate-y-1/2 cursor-grab touch-none items-center justify-center"
                  style={{ left: `${(p[0] / shown.naturalWidth) * 100}%`, top: `${(p[1] / shown.naturalHeight) * 100}%` }}
                >
                  <span className={cn('size-3 rounded-full border-2 border-white shadow', id === magnified ? 'bg-destructive' : 'bg-primary')} />
                </span>
              ) : null;
            })}
          {loaded && lens && magnified && shown && (
            <span
              aria-hidden
              className="pointer-events-none absolute rounded-full border-2 border-white shadow-lg"
              style={{
                width: 2 * LENS,
                height: 2 * LENS,
                left: lens.x + 24 + 2 * LENS < shown.clientWidth ? lens.x + 24 : lens.x - 24 - 2 * LENS,
                top: Math.max(0, lens.y - LENS),
                backgroundImage: `url("${shown.currentSrc}")`,
                backgroundSize: `${shown.clientWidth * ZOOM}px ${shown.clientHeight * ZOOM}px`,
                backgroundPosition: `${LENS - lens.x * ZOOM}px ${LENS - lens.y * ZOOM}px`,
              }}
            >
              <span className="absolute top-1/2 left-0 h-px w-full bg-destructive" />
              <span className="absolute top-0 left-1/2 h-full w-px bg-destructive" />
            </span>
          )}
        </div>
      </div>
      {(!current || enough) && (
        <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
          <label className="grid min-w-0 flex-1 gap-1 font-medium">
            {t('app.court.name')}
            <input required list="gyms" value={name} onChange={(e) => setName(e.target.value)} className={cn(INPUT, 'min-w-0')} />
            <datalist id="gyms">
              {/* The gyms already stored: the same name adds this view to that gym's others. */}
              {(gyms ?? []).map((gym) => (
                <option key={gym.name} value={gymLabel(gym)} />
              ))}
            </datalist>
            {/[,:/]/.test(name) && <span className="text-sm font-normal text-muted-foreground">{t('app.court.nameChars')}</span>}
          </label>
          <Button type="submit" busy={!!fitting} disabled={!enough || !name.trim() || /[,:/]/.test(name)}>
            <Check aria-hidden />
            {t('app.court.save')}
          </Button>
        </form>
      )}
      {error && <ErrorNote {...error} />}
    </div>
  );
}
