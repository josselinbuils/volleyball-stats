import { useSyncExternalStore } from 'react';
import { combined, keyName, typing } from '@/lib/keys';

/** The review's one-character keys, by tab: each can be changed, and all turned off (WCAG 2.1.4: a voice typing or a key hit by
 * mistake would act). Space, Enter, the arrows and Delete are none of them and stay as they are. */
const DEFAULTS = {
  match: {
    replay: 'b',
    nextToCheck: 't',
    autoZoom: 'z',
    add: 'n',
    validate: 'v',
    // The actions, by their French name's letter.
    serve: 's',
    pass: 'r',
    set: 'p',
    attack: 'a',
    relance: 'l',
    block: 'c',
    dig: 'd',
    fault: 'f',
    missed: 'm',
  },
  names: { name: 'n' },
};
type Tabs = typeof DEFAULTS;
export type KeyedTab = keyof Tabs;
export type Action = { [T in KeyedTab]: keyof Tabs[T] }[KeyedTab];
export type Keys = Record<Action, string>;
export type Saved = { off: boolean; keys: Keys };

const TABS = Object.values(DEFAULTS).map((keys) => Object.keys(keys) as Action[]);
export const DEFAULT_KEYS: Keys = Object.assign({}, ...Object.values(DEFAULTS));
const STORE = 'review.shortcuts';

/** Whether a key can be a shortcut: one character, no space. */
export const assignable = (key: string) => /^[^\s\p{C}]$/u.test(key);

/** `keys` with `key` on `action`; the action of the same tab that had it takes the one left (`swapped`): none is left without a key. */
export function assign(keys: Keys, action: Action, key: string): { keys: Keys; swapped?: Action } {
  const swapped = TABS.find((tab) => tab.includes(action))?.find((other) => other !== action && keys[other] === key);
  return { keys: { ...keys, [action]: key, ...(swapped && { [swapped]: keys[action] }) }, swapped };
}

/** What the browser kept, the defaults for what it did not or that two actions would share. */
export function parse(raw: string | null): Saved {
  try {
    const saved = JSON.parse(raw ?? '{}') as Partial<Saved>;
    const keys = { ...DEFAULT_KEYS };
    for (const action of Object.keys(keys) as Action[]) {
      const key = saved.keys?.[action];
      if (typeof key === 'string' && assignable(key)) {
        keys[action] = key;
      }
    }
    const shared = TABS.some((tab) => new Set(tab.map((action) => keys[action])).size < tab.length);
    return { off: saved.off === true, keys: shared ? DEFAULT_KEYS : keys };
  } catch {
    return { off: false, keys: DEFAULT_KEYS };
  }
}

function read(): Saved {
  try {
    return parse(localStorage.getItem(STORE));
  } catch {
    return parse(null);
  }
}

let current = read();
const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
};

export function saveShortcuts(change: Partial<Saved>) {
  current = { ...current, ...change };
  try {
    localStorage.setItem(STORE, JSON.stringify(current));
  } catch {
    // Kept for this page only.
  }
  listeners.forEach((listener) => listener());
}

/** The action of `tab` the key pressed stands for, none while they are off. */
export function actionOf<T extends KeyedTab>(tab: T, event: Pick<KeyboardEvent, 'code' | 'key'>): keyof Tabs[T] | undefined {
  const key = keyName(event);
  return current.off ? undefined : (Object.keys(DEFAULTS[tab]) as (keyof Tabs[T] & Action)[]).find((action) => current.keys[action] === key);
}

/** Whether a letter or a digit does something outside the fields. */
export const charactersOn = () => !current.off;

// Firefox searches the page from "/", "'" or, as an option, any letter typed: not from a shortcut's key.
if (typeof window !== 'undefined') {
  window.addEventListener('keypress', (event) => {
    if (!current.off && !combined(event) && !typing(event.target) && Object.values(current.keys).includes(keyName(event))) {
      event.preventDefault();
    }
  });
}

/** The shortcuts as they are set; `shownKey` gives an action's key to write beside it, none while they are off. */
export function useShortcuts() {
  const saved = useSyncExternalStore(subscribe, () => current);
  return { ...saved, shownKey: (action: Action) => (saved.off ? undefined : saved.keys[action].toUpperCase()) };
}
