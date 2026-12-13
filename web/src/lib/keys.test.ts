import { beforeEach, describe, expect, it } from 'vitest';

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
  const page = new EventTarget();
  const button = (tag = 'button', openTab = false) => {
    const self = { closest: (selector: string) => (selector.split(', ').some((one) => one.startsWith(tag)) ? self : null), matches: () => openTab };
    return self as unknown as Element;
  };
  const send = (type: string, target: unknown, key?: string) => {
    const event = Object.assign(new Event(type), { key });
    Object.defineProperty(event, 'target', { value: target });
    page.dispatchEvent(event);
  };
  const presses = (target: EventTarget | null, key = 'Enter') => pressable({ key, target });
  beforeEach(() => followFocus(page));

  it('leaves the keys to the page from a button clicked, until Tab or an arrow comes back to it', () => {
    const play = button();
    expect(presses(play)).toBe(true);
    send('pointerdown', play);
    send('focusin', play);
    expect([presses(play), presses(play, ' ')]).toEqual([false, false]);
    send('keydown', play, 'ArrowRight');
    expect(presses(play)).toBe(false);
    send('keydown', play, 'Tab');
    send('focusin', play);
    expect([presses(play), presses(play, ' ')]).toEqual([true, true]);
  });

  it('presses a button focused without the pointer, after a click on another too', () => {
    const [play, speed] = [button(), button()];
    send('pointerdown', play);
    send('focusin', speed);
    expect(presses(speed)).toBe(true);
  });

  it('leaves them to the page when a dialog closed gives the focus back to the button that opened it', () => {
    const opener = button();
    send('pointerdown', opener);
    send('keydown', opener, 'Escape');
    send('focusin', opener);
    expect(presses(opener)).toBe(false);
  });

  it('takes a link with Enter only, and never the open tab', () => {
    expect([presses(button('a[href]')), presses(button('a[href]'), ' ')]).toEqual([true, false]);
    expect(presses(button('button', true))).toBe(false);
    expect(presses(null)).toBe(false);
  });
});
