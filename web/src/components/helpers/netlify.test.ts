import { describe, expect, it } from 'vitest';
import { netlifyFailure } from './netlify';

describe('netlifyFailure', () => {
  const said = (error: string) => netlifyFailure(((key: string) => key) as never, error);

  it('tells Netlify apart from the app when it does not answer', () => {
    expect(['netlify unreachable', 'RuntimeError: netlify unreachable', 'PermissionError: netlify', 'network'].map((error) => said(error).text)).toEqual([
      'netlify.unreachable',
      'netlify.unreachable',
      'netlify.signedOut',
      'error.noAnswer',
    ]);
  });

  it("gives Netlify's own words for the rest", () => {
    expect(said('netlify 422: name taken')).toEqual({ text: 'error.failed', detail: 'netlify 422: name taken', log: true });
  });
});
