import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

const EVERY_MS = 60_000;

/** A match's viewers' reports no review handled yet (app.py's /app/reports), by their keys. */
export type MatchReports = { name: string; keys: string[]; teams: (string | null)[] | null };

/** The match's title by its teams, else its name. */
export function reportsTitle(t: (key: string, options?: Record<string, unknown>) => string, m: MatchReports) {
  const teams = m.teams?.filter(Boolean);
  return teams?.length === 2 ? t('matchTitle', { one: teams[0], two: teams[1] }) : m.name;
}

/** The viewers' reports left to handle, by match, read every minute (the app fetches them online every 10: `feedback.watch`);
 * those come since the page opened told in a notification of the system, allowed at the first click on the page. */
export function useReports(): MatchReports[] | null {
  const { t } = useTranslation();
  const [found, setFound] = useState<MatchReports[] | null>(null);
  // The texts in the language shown now, for the reads of the timer set at the first render.
  const said = useRef(t);
  said.current = t;
  useEffect(() => {
    // The keys at the last read, to tell what came since: none at the first.
    let known: Set<string> | null = null;
    const read = async () => {
      try {
        const got = (await (await fetch('/app/reports')).json()) as MatchReports[];
        if (!Array.isArray(got)) {
          return;
        }
        const before = known;
        known = new Set(got.flatMap((m) => m.keys));
        setFound(got);
        const more = before ? got.map((m) => ({ ...m, keys: m.keys.filter((k) => !before.has(k)) })).filter((m) => m.keys.length) : [];
        if (more.length && 'Notification' in window && Notification.permission === 'granted') {
          const t = said.current;
          const shown = new Notification(t('reports.new', { count: more.reduce((sum, m) => sum + m.keys.length, 0) }), {
            body: more.map((m) => reportsTitle(t, m)).join(' · '),
            tag: 'reports',
          });
          shown.onclick = () => window.focus();
        }
      } catch {
        // The next read tries again.
      }
    };
    const allow = () => {
      if ('Notification' in window && Notification.permission === 'default') {
        void Notification.requestPermission();
      }
    };
    window.addEventListener('pointerdown', allow, { once: true });
    void read();
    const timer = setInterval(() => void read(), EVERY_MS);
    return () => {
      clearInterval(timer);
      window.removeEventListener('pointerdown', allow);
    };
  }, []);
  return found;
}

/** In a review: how many reports came on its match since the page loaded (`shown`: the keys of those it shows) and how
 * many the other matches have left; none until the server names the match open. */
export function useReviewReports(shown: Set<string>): { fresh: number; elsewhere: number } {
  const found = useReports();
  const [current, setCurrent] = useState<string | null>(null);
  useEffect(() => {
    void fetch('/current')
      .then((r) => r.json() as Promise<{ name: string | null }>)
      .then((r) => setCurrent(r.name))
      .catch(() => undefined);
  }, []);
  const listed = current === null ? [] : (found ?? []);
  return {
    fresh: listed.find((m) => m.name === current)?.keys.filter((k) => !shown.has(k)).length ?? 0,
    elsewhere: listed.filter((m) => m.name !== current).reduce((sum, m) => sum + m.keys.length, 0),
  };
}
