import type { SceneState } from '@/scene3d/scene';

type Mount = NonNullable<Window['VolleyScene']>['mount'];

let loading: Promise<Mount> | null = null;

/** scene3d.js, at `fallback` beside the page (online, the site's copy its meta names), loaded once on the first 3D view, and again after a
 * failure: what mounts a scene. */
export function loadScene(fallback: string): Promise<Mount> {
  loading ??= new Promise((resolve, reject) => {
    const script = document.createElement('script');
    // Online, the site's one named by its content (`matches.share_code`); beside the page in the review.
    script.src = document.querySelector<HTMLMetaElement>('meta[name="scene3d"]')?.content || fallback;
    const failed = () => {
      loading = null;
      script.remove();
      reject(new Error('scene3d.js'));
    };
    script.onload = () => (window.VolleyScene ? resolve(window.VolleyScene.mount) : failed());
    script.onerror = failed;
    document.head.append(script);
  });
  return loading;
}

let drawable: boolean | undefined;

/** Whether the browser can draw 3D, asked once: each check opens a WebGL context, and past a few
 * the browser drops the oldest, the scene's own. */
export function canDraw3d(): boolean {
  if (drawable === undefined) {
    try {
      const gl = document.createElement('canvas').getContext('webgl2');
      drawable = !!gl;
      gl?.getExtension('WEBGL_lose_context')?.loseContext();
    } catch {
      drawable = false;
    }
  }
  return drawable;
}

let pixel: CanvasRenderingContext2D | null = null;
const converted = new Map<string, string>();

/** A CSS colour as rgb(): the page's theme mixes oklch and hex, three.js reads neither oklch nor var(). */
export function rgb(color: string): string {
  // Asked at every frame: each colour is read from the canvas once.
  const known = converted.get(color);
  if (known) {
    return known;
  }
  pixel ??= document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  if (!pixel || !color) {
    return '#888888';
  }
  pixel.clearRect(0, 0, 1, 1);
  pixel.fillStyle = color;
  pixel.fillRect(0, 0, 1, 1);
  const [r, g, b] = pixel.getImageData(0, 0, 1, 1).data;
  converted.set(color, `rgb(${r}, ${g}, ${b})`);
  return `rgb(${r}, ${g}, ${b})`;
}

/** The colours around `element` for the scene: read when asked, its theme can change (full screen's is dark). */
export function sceneColors(element: Element): SceneState['colors'] {
  const css = getComputedStyle(element);
  const get = (name: string) => rgb(css.getPropertyValue(`--${name}`).trim());
  return {
    team: [get('team1'), get('team2')],
    teamText: [get('team1-text'), get('team2-text')],
    floor: get('muted'),
    foreground: get('foreground'),
    primary: get('primary'),
  };
}
