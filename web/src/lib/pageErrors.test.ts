import { afterEach, describe, expect, it, vi } from 'vitest';

describe('reportPageError', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.resetModules();
  });

  it('sends nothing until the app turns it on, then each failure once, at most 20', async () => {
    const sent: string[] = [];
    vi.stubGlobal('location', { pathname: '/review' });
    vi.stubGlobal('window', { addEventListener: vi.fn() });
    vi.stubGlobal('document', { body: {} });
    vi.stubGlobal(
      'MutationObserver',
      class {
        observe() {}
      },
    );
    vi.stubGlobal('fetch', async (_: string, init: { body: string }) => {
      sent.push(JSON.parse(init.body).text);
      return {};
    });
    const { catchPageErrors, reportPageError } = await import('@/lib/pageErrors');
    reportPageError('shown', 'off');
    catchPageErrors();
    reportPageError('error', 'ResizeObserver loop completed with undelivered notifications.');
    reportPageError('shown', 'a');
    reportPageError('shown', 'a');
    for (let n = 0; n < 30; n++) {
      reportPageError('error', `e${n}`);
    }
    expect(sent).toEqual(['a', ...Array.from({ length: 19 }, (_, n) => `e${n}`)]);
  });
});
