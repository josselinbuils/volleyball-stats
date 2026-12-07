import { moltenPicture } from '@/lib/molten';

/** A volleyball in an SVG, a Molten match ball as the 3D views show it. At (x, y), `r` its radius, else the `ball-mark`
 * class's size (bigger on a phone). */
export function Ball({ x, y, r }: { x: number; y: number; r?: number }) {
  const picture = moltenPicture();
  const ball = (
    <>
      {picture ? <image href={picture} x={-1} y={-1} width={2} height={2} /> : <circle r={1} fill="#f6f6f0" />}
      <circle r={1} fill="none" stroke="var(--foreground)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
    </>
  );
  return <g transform={`translate(${x} ${y})${r === undefined ? '' : ` scale(${r})`}`}>{r === undefined ? <g className="ball-mark">{ball}</g> : ball}</g>;
}
