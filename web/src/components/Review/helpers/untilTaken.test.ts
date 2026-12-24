import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { untilTaken } from './untilTaken';

describe('untilTaken', () => {
  const down = Object.assign(new Error('no answer'), { refused: 'network' });
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal('window', new EventTarget());
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('sends again until the app, back, answers, and tells it is down once', async () => {
    const send = vi.fn().mockRejectedValueOnce(down).mockRejectedValueOnce(down).mockResolvedValue('saved');
    const onDown = vi.fn();
    const saved = untilTaken(send, onDown);
    await vi.advanceTimersByTimeAsync(5000);
    expect(await saved).toBe('saved');
    expect([send.mock.calls.length, onDown.mock.calls]).toEqual([3, [[down]]]);
  });

  it('sends as the page goes, not a second later', async () => {
    const send = vi.fn().mockRejectedValueOnce(down).mockResolvedValue('saved');
    const saved = untilTaken(send, () => {});
    await vi.advanceTimersByTimeAsync(1);
    window.dispatchEvent(new Event('pagehide'));
    expect(await saved).toBe('saved');
  });

  it('throws a refusal, sent once', async () => {
    const send = vi.fn().mockRejectedValue(Object.assign(new Error('name: 409'), { refused: 'updating' }));
    await expect(untilTaken(send, () => {})).rejects.toMatchObject({ refused: 'updating' });
    expect(send).toHaveBeenCalledTimes(1);
  });
});
