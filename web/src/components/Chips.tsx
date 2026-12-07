import type { ReactNode } from 'react';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { cn } from '@/lib/utils';

/** A chip's look, also for a lone toggle beside chips. */
export const CHIP = 'h-9 rounded-full bg-card px-4 text-[15px] max-sm:h-8 max-sm:px-3 max-sm:text-sm data-[state=on]:bg-primary data-[state=on]:text-primary-foreground';

/** A filter's choices as round chips, one picked: `value`'s, never none (a tap on the picked one keeps it); `small`, a size
 * smaller. */
export function Chips<T extends string>({
  label,
  value,
  onChange,
  options,
  small,
}: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: ReactNode; disabled?: boolean }[];
  small?: boolean;
}) {
  return (
    <ToggleGroup type="single" variant="outline" value={value} onValueChange={(v) => v && onChange(v as T)} aria-label={label} className="w-full flex-wrap">
      {options.map((o) => (
        <ToggleGroupItem key={o.value} value={o.value} disabled={o.disabled} className={cn(CHIP, small && 'h-8 px-3 text-sm')}>
          {o.label}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
