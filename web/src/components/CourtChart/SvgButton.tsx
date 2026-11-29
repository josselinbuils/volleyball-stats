import type { ComponentProps } from 'react';
import { Tip } from '@/components/Tip';
import { cn } from '@/lib/utils';

/** An SVG mark acting as a button: focusable, named by `label`, shown on hover, Enter and Space click it. */
export function SvgButton({ label, onActivate, className, children, ...props }: { label: string; onActivate: () => void } & ComponentProps<'g'>) {
  return (
    <Tip label={label}>
      <g
        role="button"
        aria-label={label}
        tabIndex={0}
        className={cn('svg-button', className)}
        onClick={onActivate}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            onActivate();
          }
        }}
        {...props}
      >
        {children}
      </g>
    </Tip>
  );
}
