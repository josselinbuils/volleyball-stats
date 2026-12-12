import type { ReactNode } from 'react';
import { Tip } from '@/components/Tip';

/** The toolbar closing a picture's bottom, under it so it hides nothing of the player. */
export function PictureBar({ children }: { children: ReactNode }) {
  return <div className="flex justify-center gap-1 rounded-b-md bg-muted p-1.5 empty:hidden">{children}</div>;
}

/** One of its actions: an icon, its `label` in a tooltip. */
export function PictureAction({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <Tip label={label}>
      <button
        type="button"
        aria-label={label}
        onClick={onClick}
        className="grid h-8 max-w-12 min-w-0 flex-1 place-items-center rounded-md outline-none hover:bg-foreground/10 focus-visible:ring-3 focus-visible:ring-ring/50 pointer-coarse:h-10 [&_svg]:size-4"
      >
        {children}
      </button>
    </Tip>
  );
}
