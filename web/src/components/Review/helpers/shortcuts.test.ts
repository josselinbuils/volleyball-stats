import { afterEach, describe, expect, it } from 'vitest';

import { actionOf, assign, assignable, DEFAULT_KEYS, parse, saveShortcuts } from './shortcuts';

const press = (key: string, code = '') => ({ key, code });

describe('shortcuts', () => {
  afterEach(() => saveShortcuts({ off: false, keys: DEFAULT_KEYS }));

  it('finds the action of a key in its tab, as set', () => {
    expect(actionOf('match', press('N'))).toBe('add');
    expect(actionOf('names', press('n'))).toBe('name');
    expect(actionOf('names', press('v'))).toBeUndefined();
    saveShortcuts({ keys: assign(DEFAULT_KEYS, 'add', '1').keys });
    expect(actionOf('match', press('&', 'Digit1'))).toBe('add');
    expect(actionOf('match', press('n'))).toBeUndefined();
  });

  it('gives none once off', () => {
    saveShortcuts({ off: true });
    expect(actionOf('match', press('n'))).toBeUndefined();
  });

  it('swaps the keys of two actions of a tab, and leaves the other tab its own', () => {
    const { keys, swapped } = assign(DEFAULT_KEYS, 'add', 'v');
    expect(swapped).toBe('validate');
    expect([keys.add, keys.validate, keys.name]).toEqual(['v', 'n', 'n']);
    expect(assign(DEFAULT_KEYS, 'add', 'n').swapped).toBeUndefined();
    expect(assign(DEFAULT_KEYS, 'name', 'v').swapped).toBeUndefined();
  });

  it('takes one character only', () => {
    expect(['a', 'é', '7', ';'].every(assignable)).toBe(true);
    expect([' ', 'enter', 'dead', 'f1', ''].some(assignable)).toBe(false);
  });

  it('reads what was kept, the defaults when it is broken or two actions share a key', () => {
    expect(parse(null)).toEqual({ off: false, keys: DEFAULT_KEYS });
    expect(parse('{"off":true,"keys":{"add":"x","gone":"y"}}')).toEqual({ off: true, keys: { ...DEFAULT_KEYS, add: 'x' } });
    expect(parse('{"keys":{"add":"v"}}').keys).toEqual(DEFAULT_KEYS);
    expect(parse('{"keys":{"add":"enter"}}').keys).toEqual(DEFAULT_KEYS);
    expect(parse('nope').keys).toEqual(DEFAULT_KEYS);
  });
});
