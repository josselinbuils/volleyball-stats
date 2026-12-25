/** The failures the app's pages meet (an uncaught error) or show (an `ErrorNote`), kept in the app's log
 * (`/app/page-error`), once each and at most MAX a page: bugs no one tells of. The app's scripts only (a LOCAL module):
 * never on a hosted page. */

const MAX = 20;
let on = false;
let sent = 0;
const seen = new Set<string>();
// Only says a resize was told a frame later: nothing failed.
const HARMLESS = /^ResizeObserver loop/;

export function reportPageError(kind: 'error' | 'rejection' | 'shown', text: string, detail?: string | null) {
  const key = `${kind}|${text}|${detail ?? ''}`;
  if (!on || sent >= MAX || seen.has(key) || HARMLESS.test(text)) {
    return;
  }
  seen.add(key);
  sent++;
  const body = JSON.stringify({ kind, text: text.slice(0, 500), ...(detail ? { detail: detail.slice(0, 2000) } : {}), page: location.pathname });
  fetch('/app/page-error', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body, keepalive: true }).catch(() => {});
}

/** An `ErrorNote`'s words: its red text (without its "see the detail" link) and the server's below it. */
export function noteText(alert: Element): { text: string; detail: string | null } | null {
  const red = alert.querySelector(':scope > p > .text-destructive');
  if (!red) {
    return null;
  }
  const text = [...red.childNodes]
    .filter((n) => n.nodeType === Node.TEXT_NODE)
    .map((n) => n.textContent)
    .join('')
    .trim();
  return text ? { text, detail: alert.querySelector(':scope > p.text-xs')?.textContent ?? null } : null;
}

/** Uncaught errors and rejections, and every `ErrorNote` shown, from now on to the app's log. */
export function catchPageErrors() {
  if (on) {
    return;
  }
  on = true;
  window.addEventListener('error', (e) => reportPageError('error', e.message || 'error', e.error instanceof Error ? e.error.stack : `${e.filename}:${e.lineno}:${e.colno}`));
  window.addEventListener('unhandledrejection', (e) => {
    const reason: unknown = e.reason;
    reportPageError('rejection', reason instanceof Error ? reason.message : String(reason), reason instanceof Error ? reason.stack : null);
  });
  // ErrorNote is the hosted page's too: watched from here, it stays as it is there.
  new MutationObserver((changes) => {
    for (const change of changes) {
      for (const node of change.addedNodes) {
        if (node instanceof Element) {
          [node, ...node.querySelectorAll('[role=alert]')]
            .filter((e) => e.getAttribute('role') === 'alert')
            .forEach((alert) => {
              const note = noteText(alert);
              if (note) {
                reportPageError('shown', note.text, note.detail);
              }
            });
        }
      }
    }
  }).observe(document.body, { childList: true, subtree: true });
}
