import { useState } from 'react';

/** One of `values` picked, kept in this browser under `key`: `first` until one is. */
export function useChoice<T extends string>(key: string, values: readonly T[], first: T): [T, (next: T) => void] {
  const [choice, setChoice] = useState<T>(() => {
    try {
      const saved = localStorage.getItem(key) as T | null;
      return saved && values.includes(saved) ? saved : first;
    } catch {
      return first;
    }
  });
  const choose = (next: T) => {
    setChoice(next);
    try {
      localStorage.setItem(key, next);
    } catch {
      // Kept for this page only.
    }
  };
  return [choice, choose];
}
