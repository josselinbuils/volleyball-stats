import { describe, expect, it } from 'vitest';

import { explain, refusal, refusedFor } from './errors';

const t = ((key: string, values?: Record<string, unknown>) => `${key}${values ? JSON.stringify(values) : ''}`) as never;

describe('explain', () => {
  it('says how much room a refused analysis or training needs, on which drive', () => {
    expect(explain(t, 'disk:10')).toEqual({ text: 'error.disk{"gb":"10"}', detail: null, log: false });
    expect(explain(t, 'OSError: disk:20:C:')).toEqual({ text: 'error.disk{"gb":"20","drive":"C:","context":"drive"}', detail: null, log: false });
  });

  it('gives the server its words for an error it does not know', () => {
    expect(explain(t, 'boom')).toEqual({ text: 'error.failed', detail: 'boom', log: true });
  });

  it('reads why a request threw: the refusal the server gave, else the generic failure', () => {
    expect(refusal(t, Object.assign(new Error('answer: 503'), { refused: 'busy' })).text).toBe('error.busy');
    expect(refusal(t, new Error('x'))).toEqual({ text: 'error.failed', detail: null, log: true });
  });
});

describe('refusedFor', () => {
  it('tells a refusal of its own from a step that failed', () => {
    expect(['busy', 'stale', 'disk:10'].every(refusedFor)).toBe(true);
    expect([undefined, 'ValueError: boom'].some(refusedFor)).toBe(false);
  });
});
