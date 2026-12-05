import { useState } from 'react';
import { cn } from '@/lib/utils';

// A crop's width over its height until it loads: a standing player's.
const STANDING = 0.45;

/** Pictures side by side, all as tall, filling their row's width: at most `max` tall (a CSS length), then left in its
 * start. */
export function PictureRow({ crops, max, label, className }: { crops: string[]; max: string; label: string; className?: string }) {
  const [ratios, setRatios] = useState<Record<string, number>>({});
  const ratio = (src: string) => ratios[src] ?? STANDING;
  const sum = crops.reduce((total, src) => total + ratio(src), 0);
  return (
    // Each grows as its width over its height: the same height for all; 0.5rem a gap.
    <div className={cn('flex gap-2', className)} style={{ maxWidth: `calc(${sum} * ${max} + ${crops.length - 1} * 0.5rem)` }} aria-label={label}>
      {crops.map((src) => (
        <img
          key={src}
          src={src}
          alt=""
          className="block h-auto min-w-0 rounded-md bg-muted ring-2 ring-[#ffd400]"
          style={{ flex: `${ratio(src)} 1 0%`, aspectRatio: ratio(src) }}
          onLoad={(event) => {
            const { naturalWidth: w, naturalHeight: h } = event.currentTarget;
            if (w && h) {
              setRatios((known) => ({ ...known, [src]: w / h }));
            }
          }}
        />
      ))}
    </div>
  );
}
