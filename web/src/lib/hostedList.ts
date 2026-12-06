import type { MatchList } from '@/components/Matches';

/** The hosted list at `list`, from its own script (`window.MATCHES = {...};`, matches.py); null when it does not answer. */
export async function hostedList(list: string): Promise<MatchList | null> {
  const text = await fetch(`${list}matches.js`, { cache: 'no-store' }).then((r) => (r.ok ? r.text() : null));
  return text ? (JSON.parse(text.replace(/^window\.MATCHES = /, '').replace(/;\s*$/, '')) as MatchList) : null;
}
