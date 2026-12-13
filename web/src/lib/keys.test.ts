import { describe, expect, it } from 'vitest';

import { followFocus, keyName, pressable } from './keys';

describe('keyName', () => {
  it('reads a digit by the key pressed, an AZERTY one without Shift too', () => {
    expect(keyName({ key: '&', code: 'Digit1' })).toBe('1');
    expect(keyName({ key: 'é', code: 'Digit2' })).toBe('2');
    expect(keyName({ key: '1', code: 'Numpad1' })).toBe('1');
    expect(keyName({ key: 'S', code: 'KeyS' })).toBe('s');
  });
});

describe('pressable', () => {
  it('leaves Enter to the page from a button clicked, until Tab moves the focus', () => {
    const page = new EventTarget();
    const key = (name: string) => page.dispatchEvent(Object.assign(new Event('keydown'), { key: name }));
    const button = { closest: () => ({}) as Element };
    followFocus(page);
    expect(pressable(button)).toBe(true);
    page.dispatchEvent(new Event('pointerdown'));
    expect(pressable(button)).toBe(false);
    key('b');
    expect(pressable(button)).toBe(false);
    key('Tab');
    expect(pressable(button)).toBe(true);
    expect(pressable(null)).toBe(false);
  });
});
