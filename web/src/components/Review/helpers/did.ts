/** What the owner does in the review, for `review_time.py`: each fix with the input it came by and the seconds since the
 * last fix or pause (what it cost), the videos' plays, pauses, seeks (a burst of steps one seek) and speed changes the owner
 * made (an input just before: the page's own loops and slowdowns left out). Queued here, sent with the beats
 * (`useReviewTime`). Measures only: nothing waits on them. */

export type Input = 'key' | 'mouse' | 'touch';
/** A fix's touch (its frame) and what it changed: `was` the value before (an added touch's: what the page guessed), `to` after. */
export type Detail = { frame?: number; was?: string; to?: string };
export type Did = { t: number; act: 'fix' | 'video'; what: string; by?: Input; since?: number; rally?: number; at?: number; from?: number; n?: number; rate?: number } & Detail;

// Seeks closer than this together are one (the arrow keys' frame steps, a scrub).
export const SEEK_MERGE_S = 1;
// A video's change this soon after an input is the owner's, later the page's own.
export const OWNER_S = 1;
// A fix's `since` says no more past this: the owner was elsewhere.
export const SINCE_MAX_S = 300;

const round = (x: number, by: number) => Math.round(x * by) / by;

/** A queue of what was done: `now` in milliseconds since the epoch. */
export function tracker() {
  let input: Input = 'mouse';
  let inputAt = -Infinity;
  let lastRate = 1;
  let mark: number | null = null;
  let seek: { from: number; to: number; n: number; first: number; last: number } | null = null;
  const queue: Did[] = [];
  const endSeek = () => {
    if (seek) {
      queue.push({ t: round(seek.first / 1000, 10), act: 'video', what: 'seek', from: round(seek.from, 100), at: round(seek.to, 100), ...(seek.n > 1 ? { n: seek.n } : {}) });
      seek = null;
    }
  };
  return {
    input(kind: Input, now = Date.now()) {
      input = kind;
      inputAt = now;
    },
    fix(what: string, rally: number | null | undefined, detail: Detail = {}, now = Date.now()) {
      queue.push({
        t: round(now / 1000, 10),
        act: 'fix',
        what,
        by: input,
        ...Object.fromEntries(Object.entries(detail).filter(([, v]) => v !== undefined && v !== '')),
        ...(mark !== null ? { since: round(Math.min((now - mark) / 1000, SINCE_MAX_S), 10) } : {}),
        ...(rally != null ? { rally } : {}),
      });
      mark = now;
    },
    video(what: 'play' | 'pause' | 'rate', at: number, rate?: number, now = Date.now()) {
      endSeek();
      // A rate is set twice (the default one with it): once is told.
      if (now - inputAt > OWNER_S * 1000 || (what === 'rate' && rate === lastRate)) {
        return;
      }
      if (what === 'rate' && rate !== undefined) {
        lastRate = rate;
      }
      queue.push({ t: round(now / 1000, 10), act: 'video', what, at: round(at, 100), ...(rate !== undefined ? { rate } : {}) });
      if (what === 'pause') {
        mark = now;
      }
    },
    seek(from: number, to: number, now = Date.now()) {
      if (seek && now - seek.last < SEEK_MERGE_S * 1000) {
        seek = { ...seek, to, n: seek.n + 1, last: now };
      } else {
        endSeek();
        if (now - inputAt <= OWNER_S * 1000) {
          seek = { from, to, n: 1, first: now, last: now };
        }
      }
    },
    /** What is queued, a seek still merging left for later unless `all`. */
    take(now = Date.now(), all = false): Did[] {
      if (seek && (all || now - seek.last >= SEEK_MERGE_S * 1000)) {
        endSeek();
      }
      return queue.splice(0);
    },
  };
}

/** The speed each video was last set to by the page itself (a slowdown near a touch, an arrow or a key held): a change to
 * it is not the owner's speed choice, input or not. */
export const pageRates = new WeakMap<HTMLMediaElement, number>();

/** The review's own queue. */
export const did = tracker();

/** The input an event says the owner uses. */
export const inputOf = (event: Event): Input => (event.type === 'keydown' ? 'key' : (event as PointerEvent).pointerType === 'touch' ? 'touch' : 'mouse');
