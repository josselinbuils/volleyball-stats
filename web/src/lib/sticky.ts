const kept = new Set<Notification>();

/** A notification of the system that stays on screen until closed, or until the review server stops or restarts
 * (`dropSticky`); nothing without the permission (asked at the first click: `useReports`). */
export function sticky(title: string, options: NotificationOptions): void {
  if (!('Notification' in window) || Notification.permission !== 'granted') {
    return;
  }
  const shown = new Notification(title, { ...options, requireInteraction: true });
  shown.onclick = () => window.focus();
  shown.onclose = () => kept.delete(shown);
  kept.add(shown);
}

/** Closes the notifications `sticky` showed: the server they told about stopped or restarted. */
export function dropSticky(): void {
  kept.forEach((shown) => shown.close());
  kept.clear();
}
