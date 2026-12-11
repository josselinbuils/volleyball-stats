import { describe, expect, it } from 'vitest';
import { copyFor } from '@/components/Watch/helpers/quality';

describe('copyFor', () => {
  it('picks by itself the small copy in a small player, the big one in a large one', () => {
    expect(copyFor('auto', 'big.mp4', 'small.mp4', true, false)).toBe('small.mp4');
    expect(copyFor('auto', 'big.mp4', 'small.mp4', true, true)).toBe('big.mp4');
  });

  it('keeps the big copy for the page to zoom on copies the zoom did not cut', () => {
    expect(copyFor('auto', 'big.mp4', 'small.mp4', false, false)).toBe('big.mp4');
  });

  it('plays the copy picked, whatever the player', () => {
    expect(copyFor('high', 'big.mp4', 'small.mp4', true, false)).toBe('big.mp4');
    expect(copyFor('low', 'big.mp4', 'small.mp4', true, true)).toBe('small.mp4');
    expect(copyFor('low', 'big.mp4', 'small.mp4', false, true)).toBe('small.mp4');
  });

  it('plays the only copy there is', () => {
    expect(copyFor('low', 'source.mp4', null, false, false)).toBe('source.mp4');
    expect(copyFor('auto', null, null, false, false)).toBeNull();
  });
});
