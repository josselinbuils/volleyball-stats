import type { ComponentProps, ReactNode } from 'react';
import { Tip } from '@/components/Tip';

/** The toolbar over a picture's bottom, in a box `relative` around both: a light shade the picture shows through, a click
 * between its actions reaching the picture. */
export function PictureBar({ children }: { children: ReactNode }) {
  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-0 flex justify-center gap-1 rounded-b-md bg-linear-to-t from-black/60 to-transparent px-1.5 pt-4 pb-1 text-white empty:hidden">
      {children}
    </div>
  );
}

/** One of its actions: an icon, its `label` in a tooltip; a dialog's trigger too (`asChild`). */
export function PictureAction({ label, children, ...props }: { label: string; children: ReactNode } & Omit<ComponentProps<typeof Tip>, 'label' | 'children'>) {
  return (
    <Tip label={label} {...props}>
      <button
        type="button"
        aria-label={label}
        className="pointer-events-auto grid h-8 max-w-12 min-w-0 flex-1 place-items-center rounded-md outline-none hover:bg-white/25 focus-visible:ring-3 focus-visible:ring-white/70 pointer-coarse:h-10 [&_svg]:size-4 [&_svg]:drop-shadow-[0_0_2px_rgb(0_0_0/0.8)]"
      >
        {children}
      </button>
    </Tip>
  );
}
