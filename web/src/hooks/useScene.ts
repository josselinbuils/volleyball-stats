import { useCallback, useEffect, useRef, useState } from 'react';
import { loadScene } from '@/lib/scene3d';
import type { Scene } from '@/scene3d/scene';

type Mount = NonNullable<Window['VolleyScene']>['mount'];

/** A 3D scene in `box`, its script at `path` loaded first and `mounted` in it; `error` says why it failed, until `retry`. */
export function useScene(path: string, mounted: (mount: Mount, box: HTMLElement) => Scene) {
  const box = useRef<HTMLDivElement>(null);
  const scene = useRef<Scene | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const make = useRef(mounted);
  make.current = mounted;
  useEffect(() => {
    let gone = false;
    loadScene(path)
      .then((mount) => {
        if (!gone && box.current) {
          scene.current = make.current(mount, box.current);
          setReady(true);
        }
      })
      .catch((e: unknown) => !gone && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      gone = true;
      scene.current?.dispose();
      scene.current = null;
    };
  }, [path, tries]);
  const retry = useCallback(() => {
    setError(null);
    setTries((n) => n + 1);
  }, []);
  return { box, scene, ready, error, retry };
}
