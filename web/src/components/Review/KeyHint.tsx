import type { TFunction } from 'i18next';

/** The key doing what a control does, shown in it (a pointer only: no keyboard on a touch screen), nothing without one. */
export function KeyHint({ k }: { k?: string }) {
  return k ? <kbd className="rounded border border-current/30 px-1 font-sans text-xs opacity-70 max-sm:hidden pointer-coarse:hidden">{k}</kbd> : null;
}

/** A control's name with its key, if it has one. */
export const withKey = (t: TFunction, label: string, key?: string) => (key ? t('review.withKey', { label, key }) : label);
