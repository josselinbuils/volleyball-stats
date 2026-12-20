import { afterEach, expect, it, vi } from 'vitest';
import type { ListedMatch } from '@/components/Matches';
import { loadMatch } from '@/components/Season/helpers/loadMatch';

afterEach(() => vi.unstubAllGlobals());

it('reads a match once, and again once it was remade', async () => {
  const read: string[] = [];
  vi.stubGlobal('window', {});
  vi.stubGlobal('document', {
    createElement: () => ({ remove: () => undefined }),
    head: {
      append: (script: { src: string; onload: () => void }) => {
        read.push(script.src);
        Object.assign(window, { MATCH: { name: script.src } });
        script.onload();
      },
    },
  });
  const listed = (v: string) => ({ path: 'a', v }) as unknown as ListedMatch;
  const [first, same, remade] = await Promise.all([loadMatch(listed('1')), loadMatch(listed('1')), loadMatch(listed('2'))]);
  expect(read).toEqual(['a/data.js?v=1', 'a/data.js?v=2']);
  expect(same).toBe(first);
  expect(remade).not.toBe(first);
});
