/** The key doing what a control does, shown in it (a pointer only: no keyboard on a touch screen). */
export function KeyHint({ k }: { k: string }) {
  return <kbd className="rounded border border-current/30 px-1 font-sans text-xs opacity-70 max-sm:hidden pointer-coarse:hidden">{k}</kbd>;
}
