import { afterEach, describe, expect, it, vi } from 'vitest';
import { allMarked, lookAlikes, marked, onServerBusy, post, serverBusy, unsaidOf } from '@/lib/review';

// review.ts reads window.REVIEW on import.
vi.hoisted(() => {
  Object.assign(globalThis, { window: {} });
});

describe('allMarked', () => {
  const pieces = [
    { track: 1, frame: 10 },
    { track: 2, frame: 20 },
  ];

  afterEach(() => marked.clear());

  it('holds once every picture is marked as someone else', () => {
    marked.set('1:10', null);
    expect(allMarked({ pieces })).toBe(false);
    marked.set('2:20', '1:3');
    expect(allMarked({ pieces })).toBe(true);
  });

  it('never holds for a player without pictures', () => {
    expect(allMarked({ pieces: [] })).toBe(false);
  });

  it('counts the pictures marked without saying who', () => {
    marked.set('1:10', null);
    expect(unsaidOf(pieces)).toBe(1);
    marked.set('1:10', 'unknown').set('2:20', '1:3');
    expect(unsaidOf(pieces)).toBe(0);
  });
});

describe('serverBusy', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('tells what the server is doing while a request runs, saving first', async () => {
    const answers: (() => void)[] = [];
    vi.stubGlobal('fetch', () => new Promise((resolve) => answers.push(() => resolve({ ok: true, status: 200, json: async () => ({}) }))));
    const seen: (string | null)[] = [];
    const stop = onServerBusy(() => seen.push(serverBusy()));

    const loading = lookAlikes(1, 3);
    const saving = post('name', {});
    expect(serverBusy()).toBe('saving');
    answers[1]();
    await saving;
    expect(serverBusy()).toBe('loading');
    answers[0]();
    await loading;
    stop();

    expect(serverBusy()).toBeNull();
    expect(seen.at(-1)).toBeNull();
  });
});

describe('post', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('throws a refusal with its reason, a 409 without players to join included', async () => {
    const answer = (status: number, body: object) => ({ ok: false, status, json: async () => body, clone: () => answer(status, body) });
    vi.stubGlobal('fetch', async () => answer(409, { error: 'updating' }));
    await expect(post('answer', {})).rejects.toMatchObject({ refused: 'updating' });
    vi.stubGlobal('fetch', async () => answer(400, { error: 'undoLost' }));
    await expect(post('undo', {})).rejects.toMatchObject({ refused: 'undoLost' });
    vi.stubGlobal('fetch', async () => {
      throw new TypeError('Failed to fetch');
    });
    await expect(post('answer', {})).rejects.toMatchObject({ refused: 'network' });
  });

  it('sends the corrections with the log last seen, and says when another window saved since', async () => {
    const sent: Record<string, unknown>[] = [];
    const answer = (status: number, body: object) => ({ ok: status < 400, status, json: async () => body, clone: () => answer(status, body) });
    const replies = [answer(200, { seen: 'a' }), answer(200, { seen: 'b' }), answer(409, { error: 'stale' })];
    vi.stubGlobal('fetch', async (_: string, init: { body: string }) => {
      sent.push(JSON.parse(init.body) as Record<string, unknown>);
      return replies.shift();
    });
    await post('answer', { id: 'edit:1', changes: {} });
    // Another window's corrections, told by the answer to a question: not shown here, so not taken as seen.
    await post('answer', { id: 'touch:1', choice: 'none' });
    await expect(post('answer', { id: 'edit:2', changes: {} })).rejects.toMatchObject({ refused: 'stale' });
    expect(sent.map((body) => body.seen)).toEqual([undefined, undefined, 'a']);
  });

  it('comes back, on undoing corrections, to the log before them, unless another window saved some meanwhile', async () => {
    const sent: Record<string, unknown>[] = [];
    const replies = [{ seen: 'c' }, { seen: 'd' }, { seen: 'c', undone: 'report:1' }, { seen: 'e' }, { seen: 'z', undone: 'edit:3' }, {}];
    vi.stubGlobal('fetch', async (_: string, init: { body: string }) => {
      sent.push(JSON.parse(init.body) as Record<string, unknown>);
      const body = replies.shift();
      return { ok: true, status: 200, json: async () => body };
    });
    await post('answer', { id: 'edit:1', changes: {} });
    await post('answer', { id: 'report:1', changes: {} });
    await post('undo');
    await post('answer', { id: 'edit:3', changes: {} });
    await post('undo');
    await post('answer', { id: 'edit:4', changes: {} });
    expect([sent[3].seen, sent[5].seen]).toEqual(['c', 'e']);
  });
});
