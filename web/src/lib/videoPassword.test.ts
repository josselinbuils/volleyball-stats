import { afterEach, describe, expect, it, vi } from 'vitest';
import { fingerprint, keyLink, keyOpens, linkedKey, newPassword } from './videoPassword';

describe('videoPassword', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('makes the fingerprint the server lists (matches.fingerprint)', async () => {
    // hashlib.sha256(b"volleyball:secret").hexdigest()
    expect(await fingerprint('secret')).toBe('f9f844ef5b0973286cd6bc0eaf78bd6469ddfc26ccf294de9ae6dcf1a8873a39');
  });

  it("tells the key opens the videos from the first match's video page the server lets through", async () => {
    const asked: string[] = [];
    const answer = (open: string | null) =>
      vi.stubGlobal('fetch', (url: string) => {
        asked.push(url);
        // A refused key or a match without video: the server redirects (status 0 with redirect: manual).
        return Promise.resolve({ ok: url === open, status: url === open ? 200 : 0 });
      });
    answer('b/video/');
    expect(await keyOpens(['a/', 'b/', 'c/'])).toBe(true);
    expect(asked).toEqual(['a/video/', 'b/video/']);
    answer(null);
    expect(await keyOpens(['a/', 'b/', 'c/', 'd/'])).toBe(false);
    expect(asked.slice(2)).toEqual(['a/video/', 'b/video/', 'c/video/']);
    vi.stubGlobal('fetch', () => Promise.reject(new Error('offline')));
    expect(await keyOpens(['a/'])).toBe(false);
  });

  it('makes new passwords of twelve readable letters', () => {
    const made = new Set(Array.from({ length: 50 }, newPassword));
    expect(made.size).toBe(50);
    for (const password of made) {
      expect(password).toMatch(/^[a-hjkmnp-z2-9]{3}(-[a-hjkmnp-z2-9]{3}){3}$/);
    }
  });

  it('takes the key a shared link brings out of the address', () => {
    const at = (url: string) => {
      const { pathname, search, hash } = new URL(url);
      const location = { pathname, search, hash };
      vi.stubGlobal('location', location);
      vi.stubGlobal('history', { state: null, replaceState: (_: unknown, __: string, to: string) => Object.assign(location, { hash: '', pathname: to.split('?')[0] }) });
      return location;
    };
    const key = 'a'.repeat(64);
    const link = keyLink('https://example.org/v/m/?x=1#saison', key);
    expect(link).toBe(`https://example.org/v/m/?x=1#key=${key}`);
    const location = at(link);
    expect(linkedKey()).toBe(key);
    expect(location.hash).toBe('');
    expect(linkedKey()).toBeNull();
    at('https://example.org/v/#key=not-a-key');
    expect(linkedKey()).toBeNull();
    expect(at('https://example.org/v/#saison') && linkedKey()).toBeNull();
  });
});
