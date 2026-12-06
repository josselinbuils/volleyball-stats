import { describe, expect, it } from 'vitest';
import { ended } from './useRunning';

describe('ended', () => {
  it('clears the action that ends, never another one started since', () => {
    expect(ended('save', 'save')).toBeNull();
    expect(ended('host', 'test')).toBe('host');
    expect(ended(null, 'test')).toBeNull();
  });
});
