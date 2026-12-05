const OPEN = '[role=dialog],[role=alertdialog]';
let waiting = false;

/** The page loaded again once no dialog is open: a reload under one would lose what was typed or clicked there (an import,
 * a court's points, the club). */
export function reloadWhenFree(): void {
  if (!document.querySelector(OPEN)) {
    location.reload();
    return;
  }
  if (waiting) {
    return;
  }
  waiting = true;
  const observer = new MutationObserver(() => {
    if (!document.querySelector(OPEN)) {
      observer.disconnect();
      location.reload();
    }
  });
  observer.observe(document.body, { childList: true, subtree: true });
}
