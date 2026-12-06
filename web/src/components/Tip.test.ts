import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { Slot } from 'radix-ui';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';
import { Tip } from '@/components/Tip';
import { TooltipProvider } from '@/components/ui/tooltip';

describe('Tip', () => {
  const src = fileURLToPath(new URL('..', import.meta.url));
  const uiFolder = join(src, 'components/ui');
  // What renders a DOM element a title would give a native tooltip: an HTML tag or a design system component.
  const ui = readdirSync(uiFolder).flatMap((f) => [...readFileSync(join(uiFolder, f), 'utf8').matchAll(/^export \{([^}]*)\}/gm)].flatMap((m) => m[1].split(',').map((n) => n.trim())));
  const native = (tag: string) => /^[a-z]/.test(tag) || ui.includes(tag);

  it('is the only tooltip: no title, nor an svg title, makes a native one', () => {
    const found: string[] = [];
    for (const file of readdirSync(src, { recursive: true, encoding: 'utf8' }).filter((f) => f.endsWith('.tsx'))) {
      const source = ts.createSourceFile(file, readFileSync(join(src, file), 'utf8'), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
      const visit = (node: ts.Node): void => {
        // An svg's <title> child makes one too.
        const svgTitle = ts.isJsxOpeningElement(node) && node.tagName.getText() === 'title';
        if (svgTitle || (ts.isJsxAttribute(node) && node.name.getText() === 'title' && native(node.parent.parent.tagName.getText()))) {
          found.push(`${file}:${source.getLineAndCharacterOfPosition(node.getStart()).line + 1}`);
        }
        ts.forEachChild(node, visit);
      };
      visit(source);
    }
    expect(ui).toContain('Button');
    expect(found).toEqual([]);
  });

  it("is the only one using the design system's tooltip, the provider aside", () => {
    const direct = readdirSync(src, { recursive: true, encoding: 'utf8' })
      .filter((f) => f.endsWith('.tsx') && !f.startsWith(join('components', 'ui')) && f !== join('components', 'Tip.tsx'))
      .filter((f) =>
        /\bimport\s*\{([^}]*)\}\s*from '@\/components\/ui\/tooltip'/
          .exec(readFileSync(join(src, f), 'utf8'))?.[1]
          .split(',')
          .some((n) => n.trim() !== 'TooltipProvider'),
      );
    expect(direct).toEqual([]);
  });

  it('hands the props of a wrapping asChild to its child, with or without a label', () => {
    for (const label of ['Plus', undefined]) {
      const tip = createElement(Tip, { label, children: createElement('button', null, '…') });
      const html = renderToStaticMarkup(createElement(TooltipProvider, null, createElement(Slot.Root, { className: 'wrapped', 'aria-haspopup': 'menu' }, tip)));
      expect(html).toMatch(/<button[^>]*class="wrapped"/);
      expect(html).toContain('aria-haspopup="menu"');
    }
  });
});
