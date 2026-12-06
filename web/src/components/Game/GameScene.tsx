import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { loadScene, rgb, sceneColors } from '@/lib/scene3d';
import type { Scene, SceneState } from '@/scene3d/scene';
import type { Point } from '@/components/Game/helpers/spots';

// A press moving less than this is a tap, not a drag.
const TAP_PX = 8;

/** The game's court in 3D: `frame` gives what it shows at each animation frame (its marks' colours a theme's custom
 * properties, `--point`); `onFloor` hears a tap on the floor, in court metres. */
export function GameScene({ frame, onFloor, children }: { frame: { current: (now: number) => Omit<SceneState, 'colors'> }; onFloor?: (at: Point) => void; children?: ReactNode }) {
  const { t } = useTranslation();
  const box = useRef<HTMLDivElement>(null);
  const scene = useRef<Scene | null>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading');
  const pressed = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    let gone = false;
    // The list's own copy beside it, online the site's (its meta).
    loadScene('scene3d.js')
      .then(() => {
        if (!gone && box.current && window.VolleyScene) {
          scene.current = window.VolleyScene.mount(box.current, []);
          setStatus('ready');
        }
      })
      .catch(() => setStatus('failed'));
    return () => {
      gone = true;
      scene.current?.dispose();
      scene.current = null;
    };
  }, []);

  useEffect(() => {
    if (status !== 'ready') {
      return;
    }
    const element = box.current ?? document.documentElement;
    // The theme's colours, read again when it changes.
    let colors = sceneColors(element);
    const observer = new MutationObserver(() => (colors = sceneColors(element)));
    observer.observe(document.documentElement, { attributeFilter: ['class'] });
    let id = 0;
    const draw = (now: number) => {
      const state = frame.current(now);
      const css = getComputedStyle(element);
      scene.current?.update({
        ...state,
        marks: state.marks?.map((m) => ({ ...m, color: m.color.startsWith('--') ? rgb(css.getPropertyValue(m.color).trim()) : m.color })),
        colors,
      });
      id = requestAnimationFrame(draw);
    };
    id = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(id);
      observer.disconnect();
    };
  }, [status, frame]);

  return (
    <div className="relative aspect-[16/10] w-full overflow-hidden rounded-md bg-muted/40">
      <div
        ref={box}
        className={`absolute inset-0 touch-none [&>canvas]:block [&>canvas]:size-full ${onFloor ? 'cursor-crosshair' : ''}`}
        onPointerDown={(e) => (pressed.current = { x: e.clientX, y: e.clientY })}
        onPointerUp={(e) => {
          const from = pressed.current;
          pressed.current = null;
          if (!onFloor || !scene.current || !from || Math.hypot(e.clientX - from.x, e.clientY - from.y) > TAP_PX) {
            return;
          }
          const at = scene.current.floorAt(e.clientX, e.clientY);
          if (at) {
            onFloor(at);
          }
        }}
      />
      {status !== 'ready' && <p className="absolute inset-0 m-0 grid place-items-center text-sm text-muted-foreground">{t(status === 'failed' ? 'scene3d.failed' : 'scene3d.loading')}</p>}
      {children}
    </div>
  );
}
