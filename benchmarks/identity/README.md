# Identity benchmark

`volleyball_stats.identity` links the player tracks of `players.py` into one identity per real
player for the whole match, numbered 1, 2, ... per team, so a player keeps the same number on the
page from the first serve to the last ball. Scored against hand-labelled identities: tuned on
`side_holdout`, held out `side_setend` (a set end, the break, the change of ends and set 2).

## Use

`match.py --players` runs it after the teams; alone, on a match folder run with `--players`:

```bash
uv run python -m volleyball_stats.identity outputs/matches/VIDEO --video VIDEO [--squad N[,N]]
```

writes `identities.csv` (`track,start_frame,end_frame,team,identity,runner_up,confidence`: one row
per piece of track, identity 0 for none), `identity_candidates.json` (the least sure pieces and
pairs of identities, ranked by seconds of play and contacts at stake) and the embedding cache
`embeddings.npz`, and refreshes the `identity` column of `actions.csv`. A rerun without new tracks
takes seconds and keeps the previous numbers. `identity_answers.json`, the user's answers, overrides
the model:

```json
{
  "same": [[{"track": 12}, {"track": 40, "frame": 5210}]],
  "different": [[{"team": 1, "identity": 3}, {"track": 77}]],
  "not_player": [{"track": 5}]
}
```

A reference is a whole track, the piece of a track holding a frame, or an identity of the previous
run. `--squad` (team 1 first) caps the identities per team. The names given on the review page
(`player_names.json`, a reference per name) are constraints too: one name one player, two names
two.

## Run

```bash
uv run --group bench python benchmarks/identity/bench.py side_holdout side_setend [--squad N[,N]] [--baseline tracks|colour]
GRID="NEW=0.8,0.9 CONTINUITY=0.2,0.3" uv run --group bench python benchmarks/identity/bench.py side_holdout --sweep
```

Each clip reads `data/benchmarks/CLIP.mp4` and `outputs/benchmarks/CLIP/` from `match.py --players` (players.csv,
rallies.csv). The embedding cache is keyed by piece of track only: delete `embeddings.npz` before
sweeping `CROPS`, `CLEAR`, `HALF` or the crowd constants. About 1 minute per clip on the M4 Pro
(MPS) without the cache, seconds with it.

## Answers held out

`answers.py` scores the step on a match's own review answers: each half of
`identity_answers.json` held out in turn, the step run with the other half (names and cuts always
kept), the held-out "same" groups and "different" pairs checked (37 s on the first ASPOM match).

```bash
uv run python benchmarks/identity/answers.py outputs/matches/2026-10-29-aspom-1-vs-aspom-2 --video data/matches/2026-10-29-aspom-1-vs-aspom-2/2026-10-29-aspom-1-vs-aspom-2.mp4 [--sharpen 0.5 0.9 1]
```

First ASPOM match, 143 answers and 37 names (one club, one kit for both teams): 181/329 held-out
constraints kept (55%) before `sharpen`, 201/329 (61%) with it at `SHARPEN` 0.5 (199, 60%, at 1).
The questions were asked where the step doubted, so about half is the floor. Counting the pictures
left unmarked in a card as one player adds nothing (61%). The school clips, without answers, keep
their IDF1 (0.895 and 0.806). On 1 Nov, 460 answers after the rerun: 340/489 (69.5%) at `SHARPEN` 0.5,
323 (66.1%) at 0, 333 (68.1%) at 0.25, 359 (73.4%) at 0.75 and 0.9, 361 (73.8%) at 1; `WHITEN` 16,
24 or 32 the same (at 0.5: 70.8%, 69.5%, and 69.3% at 48): `SHARPEN` 0.9. Later, with 142 answers and 35 names after the review's fixes, 272/389 (70%);
with the jersey numbers `jerseys.py` read (355 track numbers from 2346 readings, 37 min on the M4
Pro next to the review), 282/389 (72%). With 148 answers and 39 names, numbers read under 2% of the
time dropped (`jerseys.RARE`): 292/415 (70.4%); short pieces joining only a player nearer than
`FAR` 0.7, else none: 295/415 (71.1%), 97% of the players' time numbered against 99%, the smallest
player 178 s against 282 s; IDF1 0.895 / 0.818 against 0.895 / 0.806 on side_holdout / side_setend
(precision 0.926 / 0.851 against 0.900 / 0.805). 0.6 keeps 71.3% but numbers 96% and loses IDF1.
With 1022 answers and 43 names, a piece an answer gives another number's player leaving that number's links: 419/543 (77%) unchanged, and on 2 Nov's match one such answer no longer merges #25 into #38.
On 5 Nov, the second ASPOM match's numbers cost it 224 -> 206/333 (first match 413 -> 419/543): its numbers are read right (34 of the 35 answers
between numbered pieces agree), but joining every piece of a number pulls the people a piece also holds into that player, and a
number read on the other team's pieces (#38 on 25 pieces of team 1, a partial "3" for 30) makes a second player of it. The numbers now
only part players (two numbers of a team, two players), and a number read under a third of its time on a team links nobody there:
230/333 and 420/543. Tried: the other team's pieces moved to the number's team (225, 420), the numbers' groups kept out of `sharpen`
(198, 424), joining only (202, 418).
With 149 answers, the named players' pins grouped first and each piece leaning to the name its card
had (`STAY` 0.2): 298/428 (69.6%) against 293/428 (68.5%); naming a second card of a player joins
the two, and 0.5% of the named time changes name across an apply against 5% (the school clips,
without names, keep their scores).

On 13 Nov, the third match (one kit, named while its review went on): its pending apply moved 3,690 s of named
time, one player's card losing 2,017 s (the 1,376 s left of it an unnamed card again), and `STAY` gave no steady fix
(0.2, 0.4, 0.6, 1.0: 3,690, 1,273, 3,108, 2,094 s moved). Kept: a named card's pieces no answer names joined to the
name, a piece reading a named player's jersey number joined to them, one reading another's leaving (`kept_cards`):
named time lost 2,382 -> 134 s, newly named 1,273 -> 3,457 s, given another name 35 -> 83 s (another player's unnamed second card, 1,398 s, all its 387 reads 22;
four of its unread pieces checked by eye, all him). Held-out answers unchanged without a previous run (first match
422/565, second 224/338).

On 25 Dec, the names read again (`reread.py`): 437 -> 451/567 on the first match (1,153 answers), IDF1 0.888 -> 0.902 on side_holdout
and 0.794 -> 0.812 on side_setend; on the reviewed matches in `docs/corrections_log.md`.

## Ground truth

`ground_truth/<clip>.csv`: `frame,player,x1,y1,x2,y2,track`, every tracked on-court player on
frames 2 s apart. `player` is the team's jersey colour (`W` white, `N` navy) and the jersey number
when it was readable on a zoomed crop, `L` for the libero, a letter for a player whose number never
was; `?` unsure (left out), `X` not a player (counts against precision). Identities were followed
with jersey numbers, hair, shoes, height and position continuity on 3× crops.

| Clip | Stretch | Frames | Labelled boxes | Players |
| --- | --- | --- | --- | --- |
| `side_holdout` (tuning) | 0:00-5:00, 15 rallies and the breaks | 151 | 1,373 | 15 |
| `side_setend` (held out) | 0:00-1:04 (set 1 end) and 7:08-9:12 (set 2, teams on the other ends) | 96 | 908 | 16 |

## Metric

- **IDF1** (IDP, IDR): labelled boxes whose identity is the one paired with their player, players
  and identities paired one to one by shared boxes. **IDR** is the share of player dots showing
  their player's number on the page.
- **splits**: identities per player; **merges**: players per identity.
- **ceilings**: IDF1 when every track, then every piece of track, takes its majority player: what
  linking whole tracks or pieces can reach.
- **number changes**: a player's consecutive labelled boxes in one rally (2 s apart) showing two
  numbers, printed per clip.

## Method

Tracks swap players where two cross (at the net, in the huddles after a point): linking whole
tracks caps IDF1 at 0.82-0.88. Each track is cut in the middle of every crowd episode (its box
under another one by 30% or more), into pieces that hold one player 97-99% of the time. A piece is
described by an OSNet-AIN re-identification embedding (MSMT17 weights, MIT, vendored in
`src/volleyball_stats/vendor/`): the whole box plus its upper and lower halves, averaged over up to
12 of its clearest boxes, then whitened within its team, since teammates share the jersey and differ
in faint directions (hair, shorts, shoes, height). Per team, pieces are taken in time order and
handed to identities by an optimal assignment on the distance to each identity's prototype, under
hard constraints: two pieces seen at the same time, or too far apart for a run in the time between
them, are never one player; the next piece of the same track leans to its identity. Pieces of 5 s
or more build the identities (two passes, the second with the prototypes fixed), the shorter ones
join the nearest identity they can; identities never longer than 10 s get no number. Starters are
numbered by zone at the first serve (1 back right ... 6 back middle), the others by first
appearance. The pieces are cut at the rallies' starts and ends, each keeping its own number.

| Method | Tuning IDF1 | Held-out IDF1 | Identities / players (tuning, held out) |
| --- | --- | --- | --- |
| Tracks alone (`--baseline tracks`) | 0.339 | 0.436 | 92 / 15, 66 / 16 |
| Colour embedding instead of re-ID (`--baseline colour`) | 0.690 | 0.646 | 22 / 15, 19 / 16 |
| Average-linkage clustering of the pieces, re-ID (first version) | 0.71-0.72 | - | 36-45 / 15 |
| Time-ordered assignment, re-ID, whitened | 0.894 | 0.800 | 20 / 15, 21 / 16 |
| Same, one number per track inside a rally (until 28 Nov) | 0.895 | 0.806 | 20 / 15, 21 / 16 |
| Same with the squad given (`--squad 8,7`, `--squad 9,7`) | 0.894 | 0.826 | 15 / 15, 16 / 16 |

Per team (white / navy): 0.924 / 0.888 tuning, 0.841 / 0.775 held out. Splits 1.33 and 1.40,
merges 1.07 and 1.14. Number changes in a rally: 0 of 33 tuning, 4 of 153 held out (1 and 16
before the rally hold). The page shows no number on 1.8% of the player dots of `side_setend`.

On 28 Nov the rally hold was dropped: on the owner's footage a track's number in a rally (the most of its frames) was more
often wrong at a touch than its piece's own. Identity rerun alone on the four reviewed matches, wrong players at the touches
457 -> 402 (65 made right, 10 wrong); holding only pieces under 0.5 s 407, under 2 s 424, of confidence under 0.5 409,
under 0.9 413; held from 0.33 s before the window (the serve inside it) 473; the vote weighted by confidence 457. Held-out
answers with the jersey numbers 425 -> 434/567, 230 -> 230/338, 498 -> 512/696, 92 -> 91/140. School clips, tracked again
on the PC (28 Nov): IDF1 0.880 -> 0.880 and 0.789 -> 0.791, number changes in a rally 8 -> 8 of 126 and 10 -> 11 of 160.

## Cards of no one

A card whose 8 pictures the owner all marked as other players' is no one. `dissolve.py` scores, on the review's marked
pictures, whether `Questions.likely` could have named them by itself or told such a card from a player's:

```bash
uv run python benchmarks/identity/dissolve.py [MATCH ...]
```

2026-12-03-aspom-1-vs-blanquefort-2 (5 Dec, 24 cards marked, 21 of no one; 162 pictures said, 120 a player, 42 no
player): at a 90% chance it names 24 of the 162, 20 right, 4 no player at all, and would take 11 of 52 pictures from
their rightful card. No threshold tells a card of no one from a player's: 4 of 8 pictures sure at 70% finds 6 of the 21
and takes 3 of 4 players' cards. Not kept: the owner still names them.

What was kept: the card's other pieces leave with its pictures (`scattered`, `identify`'s `loose`). Before, only its 8
pictures left and the rest made a card again after the apply. Replayed on that match's first apply (its 5 cards of no
one, their pieces scored by the final, hand-named identities):

| | unnamed cards after | right s | still a card s | no one s | wrong s | touches right | asked | wrong |
|---|---|---|---|---|---|---|---|---|
| before | 5 | 2603 | 2349 | 331 | 4 | 62 | 2 | 0 |
| `LOOSE_FAR` 0.5 | 1 | 2688 | 37 | 2460 | 38 | 81 | 27 | 0 |
| `LOOSE_FAR` 0.7 (`FAR`) | | | | | 142 | | | 3 |

A loose unit neither builds a prototype nor starts an identity; it joins the nearest player under `LOOSE_FAR`, stricter
than `FAR`: at `FAR` 3 touches went to the wrong player.

## A track said no player

A picture said "Pas un joueur" once took out only its piece: a referee's track came back as a card after each apply,
marked again (Gradignan 2, 9 Dec: 25 of 41 such pictures on 3 tracks). Now its whole track goes (`identity.not_players`)
but the pieces answers tie to a player and those on a named card last run. Rerun on each match's final answers, its touch
answers naming a player scored by the identity alone:

| | Gradignan right | wrong | none | Blanquefort right | wrong | none |
|---|---|---|---|---|---|---|
| the piece only | 264 | 33 | 58 | 1136 | 125 | 220 |
| the whole track | 261 | 32 | 62 | 1107 | 121 | 255 |
| the whole track, named cards kept (kept) | 264 | 33 | 58 | 1136 | 126 | 220 |

A whole card said no player (12 Dec): all its pieces are dropped, each alone, not their whole tracks. Gradignan 2 of 7 Dec
rerun with its one such card (8 pictures, 122 pieces): the same 372 of 416 named players right and the same 164 corrections.

A track often switches people: without the guard 10 and 22 min of named players' time went with it.

## Failures

- **Splits** make most of the loss: a player seen from the back, then from the front, or far then
  near, can become two identities. The held-out navy team (0.775) loses most across the change of
  ends, where every player moves to the other half and is seen at another scale.
- **Merges**: two teammates never on court together (a substitution, the libero and the player
  they replace) look alike in the same jersey and can share an identity: nothing forbids it.
- Short pieces (crowd episodes at the net) are assigned last, with little evidence.
- The 4 number changes left in a rally (with the rally hold) were hand-overs: the tracker loses a player at the net and a
  new track picks them up 1-9 frames later, 2-6 m away on the floor (half-hidden feet), too far to
  join them by position.

## Limits and next steps

- 720p footage: jersey numbers are unreadable. On 4K, numbers read on clear boxes enter
  `identify` as `jerseys` (two numbers of a team, two players).
- The user's answers on the doubtful pieces (`identity_candidates.json`) fix the rest; the review
  page asks them on the video.
- Two clips of the same club and camera; the constants need a check on the user's footage.
- Long matches: the cannot-links are kept per piece, the pairs of a team close in time only. On a
  match of 43,000 pieces (the player rows of 2 hours at 50 fps, `benchmarks/scale.py`) the step
  takes 48 s and 6.3 GB at its peak, half of it the players' rows; a dense pieces x pieces matrix
  needed over 20 GB.

On 17 Nov, a piece no named player holds given the one named player off court while it is on, inside a rally whose team
has all six seen or in a break of 30 s or less between two seeing the same six (`fill_in`): held-out answers kept, without
/ with the jersey numbers, first match 419 -> 423 and 422 -> 425/567, second 223 -> 235 and 224 -> 230/338, third
467 -> 480 and 488 -> 498/696, fourth 81 -> 82 and 89 -> 90/138. With every answer and the previous run, 3.8 to 7.0 min
filled per match, 4 to 13 touches moved; the fourth's card made of other players' pieces 5.4 -> 3.6 min. Inside rallies
only: 4.0 min there, the card 4.7 min (most of it between rallies).

On 5 Dec, a card named as another card of its team is got a pin on every piece (undone the same day, below), not one on
its longest: on the 3 Dec match, player A's second card (496 s, 370 s of it seen at once with his first one, other people
there), re-run on a copy. With one pin, 237 s went to player A and 258 s came back as a card of no one, proposed another
name; with every piece pinned, all 496 s are his, and his first card gives up the 434 s that were other people at those
moments (to two new cards). Taking a card's pieces by likeness to its pins rather than by length (`kept_cards`) changed
nothing there (336 s unnamed either way) and lost 43 s of named pieces against 3: not kept.

On 5 Dec, a picture marked as someone else gives each player a chance to be in it (`Questions.likely`), checked on the
454 marked pictures whose player was said, in five matches, each match left out of the fit (`likely.py`): the picture's
piece compared to the players' looks, 76% first, 90% in three (log-loss 0.94); the picture alone (its box embedded),
68% and 87% (1.12); both averaged, 73% and 90% (0.97). The piece kept: one picture holds a pose, a blur or someone in
front. A picture whose box holds half a body (another player in front; wider than 0.6 of its height, 152 marks) compared
to the players' upper halves: 33% first, against 76% with the piece; dropped. The spread fitted again, 0.025 -> 0.015:
the chances said 49% were right 71% of the time, now 50% -> 58%.

Undone the same day: on the live match, the card left over (548 s, named player B, who never came) renamed player A on a
copy, pinned whole: his first card gave 10 min to two new cards of no one (424 s and 432 s, 34 touches), player A 103 -> 80
touches; pinned but for its pieces seen at once with his first card: 87 touches, two unnamed cards (359 s, 391 s, 26
touches); renamed alone (its one pin): the card empties, player A 3,951 -> 4,181 s, 103 -> 106 touches, no unnamed card,
the same after a second apply. The pin alone is kept, and the name the card had goes absent.
