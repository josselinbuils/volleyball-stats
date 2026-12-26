import { describe, expect, it } from 'vitest';
import { jobFailure } from './jobFailure';

describe('jobFailure', () => {
  const t = ((key: string, { context }: { context?: string } = {}) => (context ? `${key}_${context}` : key)) as never;

  it('says the cause found rather than the last words', () => {
    expect(jobFailure(t, { error: 'interrupted', why: 'restart' })).toEqual({ text: 'app.why.restart', detail: null, log: true });
    expect(jobFailure(t, { error: 'interrupted' }).text).toBe('app.why.closed');
    expect(jobFailure(t, { error: 'OSError: [Errno 28]', why: 'disk', drive: 'D:' })).toEqual({ text: 'app.why.disk_drive', detail: 'OSError: [Errno 28]', log: true });
  });

  it('says the error without one', () => {
    expect(jobFailure(t, { error: 'netlify unreachable' }).text).toBe('netlify.unreachable');
  });
});
