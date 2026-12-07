// A Molten match ball's look (the V5M5000's): its panels twist around it, white, red and green in turn.
const COLOURS = [
  [246, 246, 240],
  [214, 52, 52],
  [22, 160, 120],
];
// How far the panels turn from one pole to the other, in radians per unit of height.
const TWIST = 2;
// The 2D views' ball: how it is turned towards the viewer (about y, x then z), as the brand's own pictures show it.
const VIEW = [1.4, 0.3, 0.4];

/** The skin's colour at a point of the unit sphere, its panels twisting around the z axis; `seam` the seams' width there. */
export function moltenAt(x: number, y: number, z: number, seam: number): number[] {
  const t = (((((Math.atan2(y, x) + TWIST * z) / (2 * Math.PI)) * 6) % 3) + 3) % 3;
  const colour = COLOURS[Math.min(2, Math.floor(t))];
  return Math.abs(t - Math.round(t)) * (Math.PI / 3) * Math.sqrt(1 - z * z) < seam ? colour.map((v) => v * 0.75) : colour;
}

let picture: string | null | undefined;

/** The ball of the 2D views, lit from the front: the 3D ball's look as a picture, made once. Null without a canvas. */
export function moltenPicture(): string | null {
  if (picture !== undefined) {
    return picture;
  }
  const size = 96;
  const g = typeof document === 'undefined' ? null : Object.assign(document.createElement('canvas'), { width: size, height: size }).getContext('2d');
  if (!g) {
    return (picture = null);
  }
  const image = g.createImageData(size, size);
  const half = size / 2;
  const [ay, ax, az] = VIEW;
  for (let j = 0; j < size; j++) {
    for (let i = 0; i < size; i++) {
      const [x, y] = [(i + 0.5 - half) / half, (j + 0.5 - half) / half];
      const depth = 1 - x * x - y * y;
      if (depth < 0) {
        continue;
      }
      let [X, Y, Z] = [x, -y, Math.sqrt(depth)];
      [X, Y] = [X * Math.cos(az) - Y * Math.sin(az), X * Math.sin(az) + Y * Math.cos(az)];
      [Y, Z] = [Y * Math.cos(ax) - Z * Math.sin(ax), Y * Math.sin(ax) + Z * Math.cos(ax)];
      [X, Z] = [X * Math.cos(ay) + Z * Math.sin(ay), -X * Math.sin(ay) + Z * Math.cos(ay)];
      const light = 0.72 + 0.28 * Math.sqrt(depth);
      const k = 4 * (j * size + i);
      moltenAt(X, Y, Z, 0.8 / half).forEach((v, c) => (image.data[k + c] = v * light));
      image.data[k + 3] = 255;
    }
  }
  g.putImageData(image, 0, 0);
  return (picture = g.canvas.toDataURL());
}
