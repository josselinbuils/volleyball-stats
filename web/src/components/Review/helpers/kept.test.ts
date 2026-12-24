import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { fate, forget, keep, mergeHeld, readKept } from '@/components/Review/helpers/kept';

const saved = { touches: [{ frame: 10, player: '1:2' }] };
const changes = {
  touches: [
    { frame: 10, player: '1:2' },
    { frame: 20, type: 'set' },
  ],
};

describe('kept corrections', () => {
  beforeEach(() => {
    const items = new Map<string, string>();
    Object.assign(globalThis, {
      localStorage: { getItem: (k: string) => items.get(k) ?? null, setItem: (k: string, v: string) => items.set(k, v), removeItem: (k: string) => items.delete(k) },
    });
  });
  afterEach(() => {
    delete (globalThis as { localStorage?: unknown }).localStorage;
  });

  it('keeps them per match until forgotten', () => {
    keep('a', changes, saved);
    expect(readKept('a')).toEqual({ changes, from: JSON.stringify(saved), held: { checked: [], unchecked: [] } });
    keep('a', changes, saved, { checked: [3], unchecked: [] });
    expect(readKept('a')?.held).toEqual({ checked: [3], unchecked: [] });
    expect(readKept('b')).toBeNull();
    forget('a');
    expect(readKept('a')).toBeNull();
  });

  it('reads nothing from a broken entry or without storage', () => {
    localStorage.setItem('review.unsaved.a', '{');
    expect(readKept('a')).toBeNull();
    localStorage.setItem('review.unsaved.a', JSON.stringify({ from: '{}' }));
    expect(readKept('a')).toBeNull();
    delete (globalThis as { localStorage?: unknown }).localStorage;
    expect(() => keep('a', changes, saved)).not.toThrow();
    expect(readKept('a')).toBeNull();
  });

  it('takes them back over what they were made on, drops them once saved, asks when the saved ones changed otherwise', () => {
    const kept = { changes, from: JSON.stringify(saved) };
    expect(fate(kept, saved)).toBe('restore');
    expect(fate(kept, JSON.parse(JSON.stringify(changes)))).toBe('saved');
    expect(fate(kept, { touches: [] })).toBe('ask');
  });

  it('takes them back once an apply put the saved ones in the page, asks when it put others', () => {
    const kept = { changes, from: JSON.stringify(saved) };
    expect(fate(kept, {}, JSON.parse(JSON.stringify(saved)))).toBe('restore');
    expect(fate(kept, {}, { touches: [{ frame: 30, type: 'dig' }] })).toBe('ask');
    expect(fate(kept, { touches: [{ frame: 30, type: 'dig' }] }, saved)).toBe('ask');
  });
});

describe('mergeHeld', () => {
  it('adds the newer checks to the older, the newer winning on a rally both name', () => {
    expect(mergeHeld({ checked: [1, 2], unchecked: [3] }, { checked: [3, 4], unchecked: [2] })).toEqual({ checked: [1, 3, 4], unchecked: [2] });
  });
});
