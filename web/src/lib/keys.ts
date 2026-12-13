/** A key pressed in a field, which keeps its keys: a box ticked or a choice clicked is no field. */
export function typing(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && !!target.closest('input:not([type=checkbox], [type=radio]), textarea, select, [contenteditable="true"]');
}

// Whether the focus last came from the pointer: a button clicked keeps it, unseen (no ring), until Tab moves it.
let clicked = false;

/** Follows on `page` what moves the focus, the pointer or Tab, for `pressable`. */
export function followFocus(page: EventTarget) {
  page.addEventListener('pointerdown', () => (clicked = true), true);
  page.addEventListener('keydown', (event) => (clicked &&= (event as KeyboardEvent).key !== 'Tab'), true);
}
if (typeof window !== 'undefined') {
  followFocus(window);
}

/** What Enter presses itself: a button or a link reached by Tab, but the open tab, which it would only open again. One just clicked
 * leaves Enter to the page: it would undo the click ("Lire") or do it twice. */
export function pressable(target: Pick<Element, 'closest'> | EventTarget | null): boolean {
  return !clicked && !!target && 'closest' in target && !!target.closest('button:not([role="tab"][aria-selected="true"]), a[href], summary');
}

/** A dialog or a menu over the page: it takes the keys, none acts behind it but in what it holds (`inside`). */
export function covered(inside?: Element | null): boolean {
  return [...document.querySelectorAll('[role="dialog"], [role="alertdialog"], dialog[open], [role="menu"]')].some((over) => !inside || !over.contains(inside));
}

/** The key's letter in lower case, a digit by the key pressed: an AZERTY keyboard's 1 gives "&" without Shift. */
export function keyName(event: Pick<KeyboardEvent, 'code' | 'key'>): string {
  const digit = /^(?:Digit|Numpad)(\d)$/.exec(event.code);
  return digit ? digit[1] : event.key.toLowerCase();
}
