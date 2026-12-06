import { useEffect, useRef, useState, type RefObject } from 'react';
import type { Edit, ReportChanges, Was } from '@/lib/review';
import { NONE_HELD, type Held } from '@/components/Review/helpers/kept';

// The corrections save themselves this long after the last edit.
const AUTOSAVE_MS = 1000;
// A save that failed (the server busy applying, the network gone) is sent again this long after, until one goes through.
const RETRY_MS = 5000;

/** The Match tab's saves: `changes` save themselves `AUTOSAVE_MS` after the last edit, at once on another rally (`here`), on
 * leaving (`flush`, set to it) and once the editor goes; a failed one again every `RETRY_MS`. Each save unchecks the rallies checked it changes (`changedIn`, by
 * their key), with what they were when checked (`wasOf`) to put them back. `send` saves a body now, `autosave` what waits:
 * whether it went. While a run goes (`running`: an apply, which refuses saves), nothing is sent: the rallies checked or
 * unchecked meanwhile wait in `held` (from `heldAtStart`, kept over a reload), shown so, and all goes once it ends. */
export function useAutosave({
  changes,
  saved,
  checked,
  here,
  flush,
  onSend,
  changedIn,
  wasOf,
  running,
  heldAtStart,
}: {
  changes: ReportChanges;
  saved: Partial<ReportChanges>;
  checked: Set<number>;
  here: number | undefined;
  flush: RefObject<(() => Promise<boolean>) | null>;
  onSend: (body: Edit) => Promise<boolean>;
  changedIn: (c: ReportChanges, from: Partial<ReportChanges>) => Set<number>;
  wasOf: (key: number, from: Partial<ReportChanges>) => Was | null;
  running: boolean;
  heldAtStart: Held;
}) {
  const [held, setHeld] = useState(heldAtStart);
  const heldNow = useRef(held);
  heldNow.current = held;
  const runningNow = useRef(running);
  runningNow.current = running;
  // What the saves sent make, those under way too: each next one is reckoned from it. Back to what the server says once
  // none is under way.
  const base = useRef({ changes: saved, checked });
  const underWay = useRef(0);
  const lastSave = useRef<Promise<boolean>>(Promise.resolve(true));
  // What a save that failed unchecked: the next one does it.
  const owed = useRef<{ unchecked: number[]; was: Record<number, Was> }>({ unchecked: [], was: {} });
  const known = useRef({ changes: saved, checked });
  known.current = { changes: saved, checked };
  const retry = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (!underWay.current) {
      base.current = { changes: saved, checked };
    }
  });
  /** Saves `body`, the rallies checked it changes unchecked with it (but those it checks or unchecks), and what they were
   * when checked: to put them back. */
  const send = (body: Edit & { changes: ReportChanges }): Promise<boolean> => {
    if (runningNow.current) {
      const on = body.checked ?? [];
      const off = body.unchecked ?? [];
      setHeld((h) => ({
        checked: [...new Set([...h.checked.filter((k) => !off.includes(k)), ...on])],
        unchecked: [...new Set([...h.unchecked.filter((k) => !on.includes(k)), ...off])],
      }));
      return Promise.resolve(true);
    }
    // What waited on a run goes with the first save after it.
    const waited = heldNow.current;
    if (waited.checked.length || waited.unchecked.length) {
      const on = body.checked ?? [];
      const off = body.unchecked ?? [];
      body = {
        ...body,
        checked: [...new Set([...waited.checked.filter((k) => !off.includes(k)), ...on])],
        unchecked: [...new Set([...waited.unchecked.filter((k) => !on.includes(k)), ...off])],
      };
      for (const key of ['checked', 'unchecked'] as const) {
        if (!body[key]?.length) {
          delete body[key];
        }
      }
      heldNow.current = NONE_HELD;
      setHeld(NONE_HELD);
    }
    const { changes: before, checked: on } = base.current;
    const said = new Set([...(body.checked ?? []), ...(body.unchecked ?? [])]);
    const off = [...changedIn(body.changes, before)].filter((k) => on.has(k) && !said.has(k));
    const owing = owed.current;
    owed.current = { unchecked: [], was: {} };
    const later = [...new Set([...owing.unchecked, ...off])].filter((k) => !said.has(k));
    const was: Record<number, Was> = { ...owing.was };
    for (const k of off) {
      const w = wasOf(k, before);
      if (w) {
        was[k] = w;
      }
    }
    const kept = Object.fromEntries(Object.entries(was).filter(([k]) => later.includes(Number(k))));
    const unchecked = [...(body.unchecked ?? []), ...later];
    const full: Edit = {
      ...body,
      ...(unchecked.length ? { unchecked } : {}),
      ...(Object.keys(kept).length ? { was: kept } : {}),
    };
    base.current = { changes: body.changes, checked: new Set([...[...on].filter((k) => !unchecked.includes(k)), ...(body.checked ?? [])]) };
    underWay.current++;
    const done = onSend(full)
      .catch(() => false)
      .then((ok) => {
        underWay.current--;
        if (!ok) {
          // The checks that waited wait again.
          if (waited.checked.length || waited.unchecked.length) {
            setHeld((h) => ({
              checked: [...new Set([...waited.checked.filter((k) => !h.unchecked.includes(k)), ...h.checked])],
              unchecked: [...new Set([...waited.unchecked.filter((k) => !h.checked.includes(k)), ...h.unchecked])],
            }));
          }
          owed.current = { unchecked: [...new Set([...owed.current.unchecked, ...later])], was: { ...kept, ...owed.current.was } };
          // What the server has, not what failed to reach it: the retry sends the corrections again.
          if (!underWay.current) {
            base.current = known.current;
          }
          window.clearTimeout(retry.current);
          retry.current = window.setTimeout(() => void latest.current(), RETRY_MS);
        }
        return ok;
      });
    lastSave.current = done;
    return done;
  };
  // What the last save sent is not sent again, but the rallies a failed one had to uncheck and the checks a run held.
  const autosave = () =>
    changedIn(changes, base.current.changes).size || owed.current.unchecked.length || (!runningNow.current && (heldNow.current.checked.length || heldNow.current.unchecked.length))
      ? send({ changes })
      : lastSave.current;
  const latest = useRef(autosave);
  latest.current = autosave;
  const text = JSON.stringify(changes);
  useEffect(() => {
    const timer = window.setTimeout(() => void latest.current(), AUTOSAVE_MS);
    return () => window.clearTimeout(timer);
  }, [text]);
  useEffect(() => void latest.current(), [here]);
  // A run ended (or none when the page came, checks held over a reload): what waited goes.
  useEffect(() => {
    if (!running) {
      void latest.current();
    }
  }, [running]);
  useEffect(() => {
    flush.current = () => latest.current();
    return () => {
      flush.current = null;
      window.clearTimeout(retry.current);
      void latest.current();
    };
  }, []);
  /** A rally's check held no longer: edited since, it is to check again. */
  const release = (key: number) => setHeld((h) => (h.checked.includes(key) ? { ...h, checked: h.checked.filter((k) => k !== key) } : h));
  return { send, autosave, held, setHeld, release };
}
