import { filmKey } from '@/lib/films';
import { useEffect, useRef, useState } from 'react';
import { Check, Clapperboard, Sparkles, TriangleAlert, Undo2, Users, UserX } from 'lucide-react';
import type { TFunction } from 'i18next';
import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { clock } from '@/lib/format';
import { GROUPS, groupName, hasTeams, teams, type Group } from '@/lib/match';
import { allMarked, post, unsaidOf, type Named, type Saved, type Suggestion } from '@/lib/review';
import { Pictures, type Discard } from '@/components/Review/Pictures';
import { More } from '@/components/Review/More';
import { PhotoPicker } from '@/components/Review/PhotoPicker';
import { LookChoice } from '@/components/Review/LookChoice';
import { ErrorNote } from '@/components/ErrorNote';
import { usePhotos } from '@/hooks/usePhotos';
import { explain } from '@/lib/errors';
import { combined, covered, typing } from '@/lib/keys';
import { actionOf } from '@/components/Review/helpers/shortcuts';
import { NameField } from '@/components/Review/NameField';
import { fold, goneName, keyOf, offeredNames, unnamedFirst } from '@/components/Review/helpers/players';
import { untilTaken } from '@/components/Review/helpers/untilTaken';
import { TeamEditor } from '@/components/Review/TeamEditor';
import { TeamsPanel } from '@/components/Teams/TeamsPanel';
import { Input } from '@/components/ui/input';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';

interface Given {
  name: string;
  jersey: string;
}

/** Whether a card shows the name proposed, not saved. */
const proposed = (p: Named, saved: Given, value: Given) => !saved.name.trim() && p.proposed !== null && value.name === p.proposed.name;
/** A card's number: its jersey's when it has one, else its own in the match. */
const numberOf = (t: TFunction, identity: number, jersey: string) => (jersey ? `#${jersey}` : t('player', { n: identity }));

/** Focuses the card `step` cards away from the one holding `from` (the first without one), on its
 * first picture. */
function focusCard(from: Element | null, step: number) {
  const cards = [...document.querySelectorAll<HTMLElement>('[data-card]')];
  const at = cards.findIndex((c) => from !== null && c.contains(from));
  const card = cards[Math.max(0, Math.min(cards.length - 1, at < 0 ? 0 : at + step))];
  if (card) {
    (card.querySelector<HTMLElement>('[data-picture]') ?? card).focus();
    card.scrollIntoView({ block: 'nearest' });
  }
}

/** Focuses the next of team `g`'s cards with a picture marked and no one said, after the one last reached, on that picture. */
function focusUnsaid(g: Group) {
  const cards = [...document.querySelectorAll<HTMLElement>(`[data-unsaid="${g}"]`)];
  const at = cards.findIndex((c) => c.contains(document.activeElement));
  const card = cards[(at + 1) % cards.length];
  const picture = card?.querySelector<HTMLElement>('[data-wanted]');
  picture?.focus({ preventScroll: true });
  picture?.scrollIntoView({ block: 'center', inline: 'nearest' });
}

/** The last value each card is saving and when it is, the tab left or not: the same sent again (Enter, then the field left) waits
 * for nothing, another waits its turn, the last typed the one kept. */
const sending = new Map<string, { value: Given; said: string; done: Promise<unknown> }>();

/** The players of both teams to name, those without a name when the tab opened first, then longest
 * on court first (a card keeps its place once named), each unnamed one showing the name proposed, given by the next apply unless changed (`decided`: the
 * cards whose name was edited or saved since the page came, `onDecided` told of each); each name is saved as it is typed,
 * `onNamed` given the name and number saved of a card (`team:identity`), `onRoster` the names its cards list once the teams' players changed, `onSaved` what the server tells
 * after each name or picture saved. A player whose film is out of date (`staleFilms`, by key: `filmKey`) can
 * have it made alone (`onFilm`). */
export function Names({
  players,
  roster,
  staleFilms,
  busy,
  decided,
  onDecided,
  onFilm,
  onNamed,
  onSaved,
  onError,
  onRoster,
}: {
  players: Named[];
  roster: [Suggestion[], Suggestion[]];
  staleFilms: string[];
  busy: boolean;
  decided: Set<string>;
  onDecided: (key: string) => void;
  onFilm: (name: string) => void;
  onNamed: (key: string, saved: Given) => void;
  onSaved: (saved: Saved) => void;
  onError: (thrown: unknown) => void;
  onRoster: (roster: [Suggestion[], Suggestion[]]) => void;
}) {
  const { t } = useTranslation();
  const [saved, setSaved] = useState<Map<string, Given>>(() => new Map(players.map((p) => [keyOf(p), { name: p.name ?? '', jersey: p.jersey === null ? '' : String(p.jersey) }])));
  // What is saved as the last save left it, before the page shows it: two saves close together keep each other's name.
  const savedNow = useRef(saved);
  savedNow.current = saved;
  // An unnamed player's field shows the name proposed; the number read fills an empty one, saved with the player's name.
  const [given, setGiven] = useState(
    () =>
      new Map(
        players.map((p) => [
          keyOf(p),
          p.name || !p.proposed || decided.has(keyOf(p))
            ? { name: p.name ?? '', jersey: String(p.jersey ?? p.read ?? '') }
            : { name: p.proposed.name, jersey: String(p.proposed.jersey ?? p.read ?? '') },
        ]),
      ),
  );
  const [order] = useState(() => new Map(unnamedFirst(players).map((p, k) => [keyOf(p), k])));
  // The names removed in this session, by `team:name`.
  const [absent, setAbsent] = useState<Set<string>>(() => new Set());
  // The keyboard: arrows between cards and pictures, Space marks a picture, N names.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (combined(event) || event.shiftKey || typing(event.target) || covered()) {
        return;
      }
      const card = document.activeElement?.closest<HTMLElement>('[data-card]') ?? null;
      const key = event.key.toLowerCase();
      if (card && actionOf('names', event) === 'name') {
        event.preventDefault();
        card.querySelector<HTMLInputElement>('input[data-name]')?.focus();
      } else if (key === 'arrowdown' || key === 'arrowup') {
        event.preventDefault();
        focusCard(card, key === 'arrowdown' ? 1 : -1);
      } else if ((key === 'arrowright' || key === 'arrowleft') && card) {
        event.preventDefault();
        const pictures = [...card.querySelectorAll<HTMLElement>('[data-picture]')];
        const at = pictures.indexOf(document.activeElement as HTMLElement);
        const picture = pictures[Math.max(0, Math.min(pictures.length - 1, at + (key === 'arrowright' ? 1 : -1)))];
        // Shown whole: the focus alone leaves a picture cut by the strip's edge, or by the screen's.
        picture?.focus({ preventScroll: true });
        picture?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  // The names given in this match, by team, for the cards of both.
  const named = GROUPS.map((g) =>
    players.flatMap((p) => {
      const given = saved.get(keyOf(p));
      return p.team === g && given?.name.trim() ? [{ name: given.name.trim(), jersey: Number(given.jersey) || null }] : [];
    }),
  );
  const offered = (g: Group) => offeredNames(roster, named, g);
  const save = async (p: Named, value: Given) => {
    const key = keyOf(p);
    const under = sending.get(key);
    const before = under?.value ?? savedNow.current.get(key);
    // A proposal cleared: that player is not in the match, never proposed in it again.
    const refused = !value.name.trim() && !before?.name.trim() && p.proposed && !absent.has(`${p.team}:${fold(p.proposed.name)}`) ? p.proposed.name : null;
    const said = JSON.stringify(value);
    if (before && before.name.trim() === value.name.trim() && before.jersey === value.jersey && !refused) {
      return;
    }
    let settle!: () => void;
    const done = new Promise<void>((resolve) => (settle = resolve));
    const mine = { value, said, done };
    sending.set(key, mine);
    onDecided(key);
    await under?.done;
    try {
      const moved = offered(p.team).some((o) => o.other && fold(o.name) === fold(value.name));
      // Measured (`review_time.py`): the name proposed kept, a suggestion taken (its rank) or another typed.
      const rank = p.suggestions.findIndex((s) => fold(s.name) === fold(value.name));
      const how = !value.name.trim() ? 'cleared' : p.proposed && fold(p.proposed.name) === fold(value.name) ? 'proposed' : rank >= 0 ? 'suggested' : 'typed';
      const body = { team: p.team, identity: p.identity, name: value.name.trim() || null, jersey: value.jersey || null, moved, refused, how, ...(how === 'suggested' ? { rank } : {}) };
      const result = await untilTaken(
        () => post('name', body),
        (thrown) => {
          // The tab left then come back to shows it.
          onNamed(key, value);
          onError(thrown);
        },
      );
      const next = new Map(savedNow.current).set(key, value);
      savedNow.current = next;
      // A name removed or refused is offered no more on the other cards; one given is again.
      const others = players.filter((q) => q.team === p.team && keyOf(q) !== key).map((q) => next.get(keyOf(q))?.name ?? '');
      const gone = refused ?? goneName(before?.name ?? '', value.name, others);
      setAbsent((a) => {
        const out = new Set(a);
        if (gone) out.add(`${p.team}:${fold(gone)}`);
        if (value.name.trim()) out.delete(`${p.team}:${fold(value.name)}`);
        return out;
      });
      setSaved(next);
      onNamed(key, value);
      onSaved(result);
    } catch (thrown) {
      onNamed(key, savedNow.current.get(key)!);
      onError(thrown);
    } finally {
      settle();
      if (sending.get(key) === mine) {
        sending.delete(key);
      }
    }
  };
  const edit = (p: Named, value: Given) => {
    onDecided(keyOf(p));
    setGiven((g) => new Map(g).set(keyOf(p), value));
  };
  const photos = usePhotos();
  // How many pictures of each card are marked without saying who they show.
  const [unsaid, setUnsaid] = useState(() => new Map(players.map((p) => [keyOf(p), unsaidOf(p.pieces)])));

  // The team whose players show beside the cards.
  const [seen, setSeen] = useState<string | null>(null);

  return (
    <div className="grid gap-6">
      {seen && <TeamsPanel team={seen} onRoster={onRoster} onClose={() => setSeen(null)} />}
      {photos.error && <ErrorNote {...explain(t, photos.error, 'review.photosFailed')} />}
      {GROUPS.map((g) => {
        const mine = players.filter((p) => p.team === g).sort((a, b) => order.get(keyOf(a))! - order.get(keyOf(b))!);
        // A card whose pictures are all someone else's needs no name, and holds none.
        const toName = mine.filter((p) => !allMarked(p));
        if (!mine.length) {
          return null;
        }
        // A name proposed counts: the next apply gives it.
        const count = toName.filter((p) => saved.get(keyOf(p))?.name.trim() || proposed(p, saved.get(keyOf(p))!, given.get(keyOf(p))!)).length;
        const total = toName.length;
        const toSay = mine.reduce((sum, p) => sum + (unsaid.get(keyOf(p)) ?? 0), 0);
        return (
          // What the keyboard reaches stops under the bar, two rows on a phone.
          <section key={g} className="[&_:is([data-card],button,input)]:scroll-mt-18 max-sm:[&_:is([data-card],button,input)]:scroll-mt-26">
            {/* A team, a panel: where one ends and the next starts shows while scrolling. */}
            <Card size="sm" className="overflow-visible px-3">
              {/* It stays on top while its cards scroll, until the next team's takes its place. */}
              <div className="sticky top-0 z-30 -mx-3 -mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-t-xl border-b bg-card px-3 py-2.5">
                <h2 className={cn('text-lg font-semibold', hasTeams && 'sr-only')}>{groupName(t, g)}</h2>
                {hasTeams && <TeamEditor g={g} onError={onError} />}
                <Badge variant="secondary" className="tabular-nums">
                  {count === total && <Check aria-hidden className="text-success" />}
                  {t('review.namedCount', { count, total })}
                </Badge>
                <div className="ml-auto flex flex-wrap items-center gap-2">
                  {toSay > 0 && (
                    // The focus stays on the card it last reached: the next click goes on from there.
                    <button
                      type="button"
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => focusUnsaid(g)}
                      className="inline-flex items-center gap-1.5 rounded-full border border-warning bg-warning/15 px-2.5 py-0.5 text-sm font-medium outline-none hover:bg-warning/25 focus-visible:ring-3 focus-visible:ring-ring/50"
                    >
                      <TriangleAlert aria-hidden className="size-4 text-warning" />
                      {t('review.unsaid', { count: toSay })}
                    </button>
                  )}
                  {teams?.[g - 1]?.name && (
                    <Button variant="outline" size="sm" onClick={() => setSeen(teams![g - 1]!.name)}>
                      <Users aria-hidden />
                      {t('squads.open')}
                    </Button>
                  )}
                </div>
              </div>
              <div className="grid grid-cols-[minmax(0,1fr)] gap-3 md:grid-cols-2">
                {mine.map((p) => (
                  <NameCard
                    key={keyOf(p)}
                    player={p}
                    g={g}
                    value={given.get(keyOf(p))!}
                    roster={offered(g)}
                    otherTeam={groupName(t, (3 - g) as Group)}
                    saved={saved.get(keyOf(p))!}
                    untouched={!decided.has(keyOf(p))}
                    film={((key) => (key ? () => onFilm(key) : undefined))(filmKey(staleFilms, saved.get(keyOf(p))!.name.trim(), p.team))}
                    busy={busy}
                    others={toName.filter((o) => o !== p).map((o) => ({ identity: o.identity, name: fold(given.get(keyOf(o))!.name), jersey: given.get(keyOf(o))!.jersey }))}
                    absent={[...absent].flatMap((a) => (a.startsWith(`${g}:`) ? [a.slice(2)] : []))}
                    onEdit={(value) => edit(p, value)}
                    onSave={(value) => save(p, value)}
                    players={players}
                    nameOf={(team, n) => given.get(`${team}:${n}`)?.name.trim() || null}
                    onSaved={onSaved}
                    onError={onError}
                    stalePhoto={photos.pending}
                    unsaid={unsaid.get(keyOf(p)) ?? 0}
                    onUnsaid={(n) => setUnsaid((known) => (known.get(keyOf(p)) === n ? known : new Map(known).set(keyOf(p), n)))}
                  />
                ))}
              </div>
            </Card>
          </section>
        );
      })}
    </div>
  );
}

function NameCard({
  player: p,
  g,
  value,
  roster,
  otherTeam,
  saved,
  untouched,
  film,
  busy,
  others,
  absent,
  onEdit,
  onSave,
  players,
  nameOf,
  onSaved,
  onError,
  stalePhoto,
  unsaid,
  onUnsaid,
}: {
  player: Named;
  g: Group;
  value: Given;
  roster: (Suggestion & { other: boolean })[];
  otherTeam: string;
  saved: Given;
  /** Its name neither edited nor saved since the page came. */
  untouched: boolean;
  /** Makes the player's film, out of date. */
  film?: () => void;
  busy: boolean;
  others: { identity: number; name: string; jersey: string }[];
  /** The names removed from this team's cards, folded. */
  absent: string[];
  onEdit: (value: Given) => void;
  onSave: (value: Given) => Promise<void>;
  players: Named[];
  nameOf: (team: Group, identity: number) => string | null;
  onSaved: (saved: Saved) => void;
  onError: (thrown: unknown) => void;
  /** The card's picture is out of date: the new one is being made. */
  stalePhoto: boolean;
  /** How many of its pictures are marked as someone else without saying who. */
  unsaid: number;
  onUnsaid: (count: number) => void;
}) {
  const { t } = useTranslation();
  const taken = new Set([...others.map((o) => o.name).filter(Boolean), ...absent]);
  const twins = others.filter((o) => o.name && o.name === fold(value.name));
  // The name proposed, shown and not saved: the others suggested stay offered.
  const proposal = proposed(p, saved, value);
  const suggestions = value.name.trim() && !proposal ? [] : p.suggestions.filter((s) => !taken.has(fold(s.name)) && fold(s.name) !== fold(value.name));
  const isSaved = (value.name.trim() || value.jersey) && saved.name.trim() === value.name.trim() && saved.jersey === value.jersey;
  // A suggestion brings its jersey number when none is typed.
  const pick = (s: Suggestion) => {
    const next = { name: s.name, jersey: value.jersey || (s.jersey === null ? '' : String(s.jersey)) };
    onEdit(next);
    void onSave(next);
  };
  const id = `name-${g}-${p.identity}`;
  const [making, setMaking] = useState(false);
  // A picture picked: the look guessed from it shown.
  const [picked, setPicked] = useState(0);
  // Every picture someone else's, or no player's: the card stands for no one, its name and the rest of it gone.
  const [gone, setGone] = useState<'other' | 'noPlayer' | null>(null);
  const pictures = useRef<Discard>(null);
  // The name a discard took off, given back by its undo.
  const [takenOff, setTakenOff] = useState<Given | null>(null);
  // The field left without an edit saves nothing: the name proposed stays proposed.
  const leave = (next: Given) => {
    if (!(proposal && untouched)) {
      void onSave(next);
    }
  };
  const meta = (
    <p className="m-0 flex flex-wrap items-center gap-x-1.5 text-sm text-muted-foreground">
      <span className={cn('font-medium text-foreground', gone && 'line-through')}>{numberOf(t, p.identity, value.jersey)}</span>
      <span>· {t('review.played', { time: clock(p.seconds) })}</span>
      {p.contacts > 0 && <span>· {t('touchesN', { count: p.contacts })}</span>}
      {isSaved && (
        <span className="ml-auto inline-flex items-center gap-1">
          <Check aria-hidden className="size-3.5" />
          {t('review.saved')}
        </span>
      )}
      {proposal && !gone && (
        <span className="ml-auto inline-flex items-center gap-1">
          <Sparkles aria-hidden className="size-3.5" />
          {t('review.proposed')}
        </span>
      )}
    </p>
  );
  const more = <More player={p} label={nameOf(p.team, p.identity) ?? numberOf(t, p.identity, value.jersey)} onSaved={onSaved} />;

  return (
    <div
      data-card
      data-unsaid={unsaid ? g : undefined}
      tabIndex={-1}
      className={cn(
        'grid grid-cols-[minmax(0,1fr)] content-start gap-2.5 rounded-lg border bg-card p-3 outline-none focus-within:ring-2 focus-within:ring-ring/60',
        // Not stretched to the row's height: nothing below its pictures.
        gone && 'self-start border-dashed border-destructive/60 bg-destructive/5',
        unsaid > 0 && 'border-solid border-warning bg-warning/10',
      )}
    >
      {gone && (
        <p role="status" className="m-0 flex items-center gap-2 text-sm font-medium text-destructive">
          <UserX aria-hidden className="size-4 shrink-0" />
          {t(gone === 'noPlayer' ? 'review.goneNoPlayer' : 'review.gone')}
        </p>
      )}
      {unsaid > 0 && (
        <p role="status" className="m-0 flex items-center gap-2 text-sm font-medium">
          <TriangleAlert aria-hidden className="size-4 shrink-0 text-warning" />
          {t('review.unsaidCard', { count: unsaid })}
        </p>
      )}
      <Pictures
        ref={pictures}
        crops={p.crops}
        pieces={p.pieces}
        order={p.order}
        owner={p}
        players={players}
        nameOf={nameOf}
        hinted
        onSaved={onSaved}
        // Every picture someone else's: the name given or proposed is not this player's, nor offered again in the match.
        // No player's: the name proposed says nothing of the match's players, only a name given leaves the card.
        onAllMarked={(noPlayer) => {
          if (value.name.trim() && !(noPlayer && proposal)) {
            setTakenOff(noPlayer ? value : null);
            const next = { name: '', jersey: '' };
            onEdit(next);
            void onSave(next);
          }
        }}
        onGone={setGone}
        onUnsaid={onUnsaid}
        onError={onError}
      />
      {gone ? (
        <div className="grid gap-2">
          {meta}
          <div className="flex flex-wrap gap-2">
            {more}
            {gone === 'noPlayer' && (
              <Button
                variant="outline"
                size="sm"
                className="bg-card"
                onClick={() => {
                  pictures.current?.restore();
                  if (takenOff) {
                    onEdit(takenOff);
                    void onSave(takenOff);
                    setTakenOff(null);
                  }
                }}
              >
                <Undo2 aria-hidden />
                {t('review.restore')}
              </Button>
            )}
          </div>
        </div>
      ) : (
        <PhotoPicker
          player={p}
          stale={stalePhoto}
          info={meta}
          actions={
            <>
              {more}
              <Button variant="outline" size="sm" className="bg-card" onClick={() => pictures.current?.discard()}>
                <UserX aria-hidden />
                {t('review.discard')}
              </Button>
              {film && (
                <Button
                  variant="outline"
                  size="sm"
                  className="bg-card"
                  disabled={busy}
                  onClick={() => {
                    setMaking(true);
                    film();
                  }}
                >
                  <Clapperboard aria-hidden />
                  {making && busy ? t('review.filmMaking') : t('review.makeFilm')}
                </Button>
              )}
            </>
          }
          onPicked={() => setPicked((n) => n + 1)}
          onError={onError}
        />
      )}
      {!gone && (
        <>
          <form
            className="flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              void onSave(value);
              focusCard(event.currentTarget, 1);
            }}
          >
            <label htmlFor={`${id}-name`} className="grid flex-1 gap-1 text-sm font-medium">
              {t('review.name')}
              <NameField
                id={`${id}-name`}
                label={t('review.name')}
                value={value.name}
                names={roster.filter((r) => r.other || !absent.includes(fold(r.name))).map((r) => ({ name: r.name, hint: r.other ? otherTeam : r.team }))}
                onChange={(name) => onEdit({ name, jersey: value.jersey })}
                onPick={(name) => pick(roster.find((r) => r.name === name)!)}
                // The name stays as typed; one of the list brings its jersey number when none is typed.
                onBlur={() => {
                  const known = roster.find((r) => fold(r.name) === fold(value.name));
                  const next = { name: value.name, jersey: value.jersey || (known?.jersey == null ? '' : String(known.jersey)) };
                  if (next.jersey !== value.jersey) {
                    onEdit(next);
                  }
                  leave(next);
                }}
              />
            </label>
            <label htmlFor={`${id}-jersey`} className="grid w-20 shrink-0 gap-1 text-sm font-medium">
              {t('review.jersey')}
              <Input
                id={`${id}-jersey`}
                className="tabular-nums"
                inputMode="numeric"
                maxLength={2}
                autoComplete="off"
                value={value.jersey}
                onChange={(event) => onEdit({ ...value, jersey: event.target.value.replace(/\D/g, '') })}
                onBlur={() => leave(value)}
              />
            </label>
          </form>
          <LookChoice key={picked} player={p} onError={onError} />
          {suggestions.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-sm">
              <span className="text-muted-foreground">{t('review.suggestions')}</span>
              {suggestions.map((s) => (
                <button
                  key={s.name}
                  type="button"
                  className="rounded-full border bg-background px-2.5 py-0.5 hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
                  onClick={() => pick(s)}
                >
                  {s.name}
                </button>
              ))}
            </div>
          )}
          {twins.length > 0 && (
            <p role="status" className="m-0 text-sm">
              {t('review.sameName', { players: twins.map((o) => numberOf(t, o.identity, o.jersey)).join(', ') })}
            </p>
          )}
        </>
      )}
    </div>
  );
}
