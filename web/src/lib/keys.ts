/** A key pressed in a field, which keeps its keys: a box ticked or a choice clicked is no field. */
export function typing(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && !!target.closest('input:not([type=checkbox], [type=radio]), textarea, select, [contenteditable="true"]');
}

// The buttons clicked: they keep the focus, unseen (no ring), until the keyboard brings it back to them.
let clicked = new WeakSet<object>();
const PRESSED = 'button, a[href], summary, input[type=checkbox], input[type=radio]';
const closest = (target: EventTarget | null, selector: string) => (target && 'closest' in target ? (target as Element).closest(selector) : null);

/** Follows on `page` what brings the focus to a button, for `pressable`: the pointer, or Tab and the arrows. Put there by the page
 * itself (a dialog closed gives it back), it changes nothing. */
export function followFocus(page: EventTarget) {
  let moving = false;
  clicked = new WeakSet();
  page.addEventListener(
    'pointerdown',
    (event) => {
      moving = false;
      const button = closest(event.target, PRESSED);
      if (button) {
        clicked.add(button);
      }
    },
    true,
  );
  page.addEventListener('keydown', (event) => (moving = /^(Tab|Arrow.*)$/.test((event as KeyboardEvent).key)), true);
  page.addEventListener(
    'focusin',
    (event) => {
      const button = closest(event.target, PRESSED);
      if (moving && button) {
        clicked.delete(button);
      }
    },
    true,
  );
}
if (typeof window !== 'undefined') {
  followFocus(window);
}

/** What Enter or Space presses itself: a button or a link the focus got to without the pointer (Tab, a screen reader, voice control),
 * but the open tab, which it would only open again. One just clicked leaves the key to the page: it would undo the click ("Lire")
 * or do it twice. */
export function pressable({ key, target }: Pick<KeyboardEvent, 'key' | 'target'>): boolean {
  const button = closest(target, key === ' ' ? 'button, summary, input[type=checkbox], input[type=radio]' : 'button, a[href], summary');
  return !!button && !clicked.has(button) && !button.matches('[role="tab"][aria-selected="true"]');
}

/** A dialog or a menu over the page: it takes the keys, none acts behind it but in what the one on
 * top holds (`inside`): it hides those under it (`aria-hidden`). */
export function covered(inside?: Element | null): boolean {
  const over = [...document.querySelectorAll('[role="dialog"], [role="alertdialog"], [role="menu"]')];
  return over.length > 0 && !(inside && over.some((one) => one.contains(inside) && !one.closest('[aria-hidden="true"]')));
}

/** A key held with Ctrl, Alt, AltGr, Cmd or Windows: the browser's or the system's, never the page's. Linux tells AltGr apart from
 * Alt, Windows as Ctrl and Alt. */
export function combined(event: Pick<KeyboardEvent, 'ctrlKey' | 'metaKey' | 'altKey' | 'getModifierState'>): boolean {
  return event.ctrlKey || event.metaKey || event.altKey || event.getModifierState('AltGraph');
}

/** The key's letter in lower case, a digit by the key pressed: an AZERTY keyboard's 1 gives "&" without Shift. The number pad's
 * by what it types: its 4 is an arrow once its lock is off. */
export function keyName(event: Pick<KeyboardEvent, 'code' | 'key'>): string {
  const digit = /^Digit(\d)$/.exec(event.code);
  return digit ? digit[1] : event.key.toLowerCase();
}
