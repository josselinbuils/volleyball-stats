import { Play } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import { color, match, contacts as allContacts, playerLabel } from '@/lib/match';
import { usePlayer } from '@/lib/player';
import { contactClips } from '@/lib/playlist';
import { Section } from '@/components/Coach/Section';
import type { Contact } from '@/lib/match';
import type { Setter } from '@/components/Coach/helpers/coach';
import { Tip } from '@/components/Tip';

/** A setter's attackers with a single attack, together one row when there are several. */
const once = (s: Setter) => s.attackers.filter((a) => a.attacks.length === 1);

/** Each setter and who attacks after their sets, each row replaying them: who gets the ball, no player's fault. */
export function Setters({ setters }: { setters: Setter[] }) {
  const { t } = useTranslation();
  const most = Math.max(...setters.flatMap((s) => s.attackers.map((a) => a.attacks.length)));
  return (
    <Section title={t('coach.setters.title')} caption={t('coach.setters.caption')}>
      <div className="grid items-start gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
        {setters.map((s) => (
          <div key={s.person} className="grid gap-1">
            <p className="px-1.5 text-sm">
              <b className="font-semibold">{playerLabel(t, s.person)}</b>
              <span className="text-muted-foreground">
                {' · '}
                {t('coach.setters.sets', { count: s.sets, attacked: s.attackers.reduce((n, a) => n + a.attacks.length, 0) })}
              </span>
            </p>
            <ul className="m-0 grid list-none gap-0.5 p-0">
              {s.attackers
                .filter((a) => a.attacks.length > 1 || once(s).length < 2)
                .map((a) => (
                  <Row
                    key={a.person}
                    label={playerLabel(t, a.person) ?? ''}
                    title={(tr) => tr('coach.setters.playing', { setter: playerLabel(tr, s.person), attacker: playerLabel(tr, a.person) })}
                    attacks={a.attacks}
                    most={most}
                  />
                ))}
              {once(s).length > 1 && (
                <Row
                  label={t('coach.setters.others', { count: once(s).length })}
                  title={(tr) => tr('coach.setters.playingOthers', { setter: playerLabel(tr, s.person) })}
                  attacks={once(s).flatMap((a) => a.attacks)}
                  most={most}
                />
              )}
            </ul>
          </div>
        ))}
      </div>
    </Section>
  );
}

function Row({ label, title, attacks, most }: { label: string; title: (t: TFunction) => string; attacks: Contact[]; most: number }) {
  const { t } = useTranslation();
  const { play } = usePlayer();
  const kills = attacks.filter((c) => c.result === 'point').length;
  const detail = [t('coach.setters.attacks', { count: attacks.length }), ...(kills ? [t('coach.setters.kills', { count: kills })] : [])].join(', ');
  return (
    <li>
      <Tip label={detail}>
        <button
          type="button"
          aria-label={`${label}, ${detail}`}
          onClick={() => play(title, contactClips(attacks, match.duration, allContacts))}
          className="grid w-full grid-cols-[minmax(0,6rem)_minmax(0,1fr)_auto_auto] items-center gap-2 rounded-md px-1.5 py-1 text-left text-sm pointer-coarse:py-2 outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <span className="truncate">{label}</span>
          <span aria-hidden className="flex h-2 overflow-hidden rounded-full bg-muted">
            <span className="flex h-full" style={{ width: `${(100 * attacks.length) / most}%`, background: color('play') }}>
              <span className="h-full" style={{ width: `${(100 * kills) / attacks.length}%`, background: color('point') }} />
            </span>
          </span>
          <span className="text-right whitespace-nowrap tabular-nums">{attacks.length}</span>
          <Play aria-hidden className="size-3.5 shrink-0 text-muted-foreground" />
        </button>
      </Tip>
    </li>
  );
}
