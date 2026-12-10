import { afterEach, describe, expect, it, vi } from 'vitest';
import { fileName, saveFile, saveLink } from '@/helpers/saveFile';

describe('saveFile', () => {
  const saved: { href: string; download: string }[] = [];
  const shared: string[] = [];
  // A device, a phone having a share sheet: `refuses` is the error's name it answers with.
  const device = (phone: boolean, refuses?: string) => {
    saved.length = 0;
    shared.length = 0;
    vi.stubGlobal('matchMedia', () => ({ matches: phone }));
    vi.stubGlobal('navigator', {
      canShare: () => true,
      share: async ({ files }: { files: File[] }) => {
        if (refuses) {
          throw Object.assign(new Error(refuses), { name: refuses });
        }
        shared.push(files[0].name);
      },
    });
    vi.stubGlobal('document', {
      createElement: () => {
        const link = { href: '', download: '', click: () => saved.push({ href: link.href, download: link.download }) };
        return link;
      },
    });
    vi.stubGlobal('fetch', async (src: string) => new Response('film', { status: src.includes('gone') ? 404 : 200 }));
  };
  afterEach(() => vi.unstubAllGlobals());

  it('names a file plainly', () => {
    expect(fileName('Maëlys D. 2026-11-02')).toBe('maelys-d-2026-11-02');
  });

  it('downloads a link as it comes on a computer, under its name', async () => {
    device(false);
    await saveLink('films/2-ana.mp4?v=1', 'ana.mp4', 'video/mp4');
    expect([saved, shared]).toEqual([[{ href: 'films/2-ana.mp4?v=1', download: 'ana.mp4' }], []]);
  });

  it("hands a link's file to a phone's share sheet", async () => {
    device(true);
    await saveLink('films/2-ana.mp4?v=1', 'ana.mp4', 'video/mp4');
    expect([saved, shared]).toEqual([[], ['ana.mp4']]);
    await expect(saveLink('films/gone.mp4', 'ana.mp4', 'video/mp4')).rejects.toThrow('404');
  });

  it('saves the file when the sheet is refused, and nothing when it is closed', async () => {
    device(true, 'NotAllowedError');
    await saveFile(new File(['film'], 'ana.mp4'));
    expect(saved.map((s) => [s.href.slice(0, 5), s.download])).toEqual([['blob:', 'ana.mp4']]);
    device(true, 'AbortError');
    await saveFile(new File(['film'], 'ana.mp4'));
    expect([saved, shared]).toEqual([[], []]);
  });
});
