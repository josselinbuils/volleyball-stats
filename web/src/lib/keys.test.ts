import { describe, expect, it } from 'vitest';

import { keyName } from './keys';

describe('keyName', () => {
  it('reads a digit by the key pressed, an AZERTY one without Shift too', () => {
    expect(keyName({ key: '&', code: 'Digit1' })).toBe('1');
    expect(keyName({ key: 'é', code: 'Digit2' })).toBe('2');
    expect(keyName({ key: '1', code: 'Numpad1' })).toBe('1');
    expect(keyName({ key: 'S', code: 'KeyS' })).toBe('s');
  });
});
