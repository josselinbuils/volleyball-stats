import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react';
import { railAt, shiftOf, topOf, viewAt, type View } from '@/components/Review/helpers/timeline';

/** After the user scrolls the list, it stops following the video this long. */
const HOLD_MS = 3000;
// How often the list checks on the rail's end, and how near its edges that end may come, in pixels.
const RAIL_FOLLOW_PX = 24;
const RAIL_EDGE_PX = 64;

/** The list's rows with a moment, in order. */
const rowsOf = (box: HTMLElement) =>
  [...box.querySelectorAll<HTMLElement>('[data-at]')].map((e) => ({ key: e.dataset.key, at: Number(e.dataset.at), top: topOf(e), bottom: topOf(e) + e.offsetHeight }));
const heightOf = (box: HTMLElement) => {
  const last = box.lastElementChild as HTMLElement;
  return last.offsetTop + last.offsetHeight;
};

/** The touches' list (`list`) following the video at `now`: the row `current` names centred (`centre` brings any row),
 * else the rail's end kept in view between rallies; never while a field in it is being filled (`editing`) or for a
 * while after the user scrolled it (`place`, where it stood, kept across its remounts). `first`, the first rally listed,
 * and `open`, the one shown whole: rallies joining the list, leaving it, opening or folding keep what is seen in place.
 * `going`: the video is on its way to `current`, the rail still elsewhere. `away`: not following now; `scrolling`: for the
 * user's scroll. `rail`: how far the time has come along the list, its height, and whether the video is among the rows
 * listed. `side`: where the open rally is (`data-open`) once the user scrolled it out of view. `onView`: told the part of the
 * match it shows once the user scrolled it (`end`, when its last rally ends), null when it follows the video again. */
export function useFollowList(
  place: RefObject<{ top: number; scrolled: number }>,
  current: string,
  first: number,
  open: number,
  end: number,
  now: number,
  editing: boolean,
  going: boolean,
  onView: (view: View | null) => void,
) {
  const list = useRef<HTMLOListElement>(null);
  useLayoutEffect(() => {
    if (list.current) {
      list.current.scrollTop = place.current.top;
    }
  }, []);
  // The user scrolls it.
  const scrolling = () => Date.now() - place.current.scrolled <= HOLD_MS;
  const away = () => editing || scrolling();
  const centre = (key: string) => {
    const box = list.current;
    const item = box?.querySelector<HTMLElement>(`[data-key="${key}"]`);
    // One not listed yet: once it is.
    if (box && item) {
      place.current.scrolled = 0;
      box.scrollTo({ top: topOf(item) - (box.clientHeight - item.offsetHeight) / 2, behavior: 'smooth' });
    }
    return item;
  };
  useEffect(() => {
    if (!away()) {
      centre(current);
    }
    // `first`, `open`: keeping the rows in place when the rallies change stops the scroll under way.
  }, [current, editing, first, open]);
  const [side, setSide] = useState<'up' | 'down' | null>(null);
  const view = useRef<View | null>(null);
  // `scrolled`: the list just moved under the user, not only pressed.
  const look = (scrolled = false) => {
    const box = list.current;
    const was = view.current;
    const rows = box && place.current.scrolled && (scrolled || was) ? rowsOf(box) : [];
    const is = box && viewAt(rows.length ? [...rows, { at: end, top: heightOf(box) }] : [], box.scrollTop, box.scrollTop + box.clientHeight);
    if (is?.from !== was?.from || is?.to !== was?.to) {
      view.current = is;
      onView(is);
    }
    const shown = [...(box?.querySelectorAll<HTMLElement>('[data-open]') ?? [])];
    if (!box || !place.current.scrolled) {
      setSide(null);
    } else if (!shown.length) {
      setSide(open < first ? 'up' : 'down');
    } else {
      const bottom = shown[shown.length - 1];
      setSide(bottom.offsetTop + bottom.offsetHeight <= box.scrollTop ? 'up' : shown[0].offsetTop >= box.scrollTop + box.clientHeight ? 'down' : null);
    }
  };
  // The rail along the list: how far the time has come, between rallies too, where no row is lit.
  const [rail, setRail] = useState({ at: 0, height: 0, on: false });
  const placed = useRef({ first, open, tops: new Map<string, number>() });
  useLayoutEffect(() => {
    const box = list.current;
    const rows = box ? rowsOf(box) : [];
    const tops = new Map(rows.flatMap((r) => (r.key ? [[r.key, r.top] as const] : [])));
    const was = placed.current;
    if (box && (was.first !== first || was.open !== open)) {
      // From where the last scroll left it: a list grown shorter moved it already.
      const { top } = place.current;
      box.scrollTop = top + shiftOf(was.tops, tops, { top, bottom: top + box.clientHeight }, was.open === open ? undefined : `r${open}`);
      place.current.top = box.scrollTop;
    }
    placed.current = { first, open, tops };
    const height = box && rows.length ? heightOf(box) : 0;
    // The last rally listed goes on under its header.
    const at = railAt(
      rows.map((r, n) => (n === rows.length - 1 ? { ...r, bottom: height } : r)),
      now,
    );
    const on = rows.length > 0 && at > rows[0].top && at < height;
    setRail((r) => (Math.abs(r.at - at) < 1 && r.height === height && r.on === on ? r : { at, height, on }));
    look();
  });
  // Between rallies, no row is centred: the list follows the rail's end when it nears an edge.
  const railStep = Math.round(rail.at / RAIL_FOLLOW_PX);
  useEffect(() => {
    const box = list.current;
    // No height yet: the rail is not measured.
    if (box && rail.height && !going && !away() && (rail.at < box.scrollTop + RAIL_EDGE_PX || rail.at > box.scrollTop + box.clientHeight - RAIL_EDGE_PX)) {
      place.current.scrolled = 0;
      box.scrollTo({ top: rail.at - box.clientHeight / 2, behavior: 'smooth' });
    }
  }, [railStep]);
  return { list, rail, centre, away, scrolling, side, look };
}
