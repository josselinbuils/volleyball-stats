import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

/** A colour's well, at the fields' height; `dot`, the colour alone as a round swatch. */
export function ColourInput({ dot, className, ...props }: Omit<ComponentProps<'input'>, 'type'> & { dot?: boolean }) {
  return (
    <input
      type="color"
      className={cn(
        'shrink-0 cursor-pointer bg-transparent outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
        // The system's swatch follows the well's corners.
        '[&::-moz-color-swatch]:rounded-[inherit] [&::-moz-color-swatch]:border-foreground/20 [&::-webkit-color-swatch]:rounded-[inherit] [&::-webkit-color-swatch]:border-foreground/20 [&::-webkit-color-swatch-wrapper]:rounded-[inherit] [&::-webkit-color-swatch-wrapper]:p-0',
        dot ? 'size-6 rounded-full border-0 p-0' : 'h-8 w-12 rounded-lg border border-input p-1 focus-visible:border-ring [&::-moz-color-swatch]:rounded-sm [&::-webkit-color-swatch]:rounded-sm',
        className,
      )}
      {...props}
    />
  );
}
