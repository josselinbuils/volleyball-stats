/** A key pressed in a field, which keeps its keys: a box ticked or a choice clicked is no field. */
export function typing(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && !!target.closest('input:not([type=checkbox], [type=radio]), textarea, select, [contenteditable="true"]');
}

/** A dialog or a menu over the page: it takes the keys, none acts behind it. */
export function covered(): boolean {
  return !!document.querySelector('[role="dialog"], [role="alertdialog"], dialog[open], [role="menu"]');
}

/** The key's letter in lower case, a digit by the key pressed: an AZERTY keyboard's 1 gives "&" without Shift. */
export function keyName(event: Pick<KeyboardEvent, 'code' | 'key'>): string {
  const digit = /^(?:Digit|Numpad)(\d)$/.exec(event.code);
  return digit ? digit[1] : event.key.toLowerCase();
}
