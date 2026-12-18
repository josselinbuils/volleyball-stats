# Contact attribution benchmark

`volleyball_stats.attribution` says which player track touched the ball at each typed contact
(`contacts.py` + `actions.py`), or none (floor, net). Scored against hand-labelled touchers of every
labelled contact of [benchmarks/contacts](../contacts/README.md): tuned on `side_club` and
`side_long`, then run once on the held-out `side_holdout`.

## Use

```bash
uv run python -m volleyball_stats.attribution ACTIONS_CSV PLAYERS_CSV --fps 29.97 [--out DIR]
```

Reads the actions CSV of `actions.py` or `match.py` and the tracks of `players.py`, writes
`<clip>_attribution.csv`: `frame,x,y,type,side,track` (`track` empty for no player). From Python,
`attribution.attribute(typed, rows, fps)` returns the track (or None) per typed contact, and
`attribution.read_players(path)` reads a players CSV back into `players.Row`s. No model, no video:
1,500 contacts take 0.1 s. `match.py` then reorders the candidates of the touches below the head
by the players' wrists (`attribution.by_wrists`, YOLO pose on the video, see [Pose](#pose)).

## Run

```bash
uv run --group bench python benchmarks/attribution/bench.py side_club side_long [--verbose] [--pose]
uv run --group bench python benchmarks/attribution/bench.py side_holdout
```

Each clip reads `data/benchmarks/CLIP.mp4` (only with `--pose`), `outputs/benchmarks/ball/CLIP_ball.csv`,
`outputs/benchmarks/players/CLIP_players.csv` and both ground truths. The player tracks are `players.py` on the
whole clips with the court fitted by least squares on the 7 line landmarks of
[benchmarks/court/ground_truth/side_club.json](../court/ground_truth/side_club.json) (same camera in
the three clips, as in the players benchmark):

```bash
uv run --group bench python -c "
import json; from pathlib import Path; from volleyball_stats import court
p = json.loads(Path('benchmarks/court/ground_truth/side_club.json').read_text())['points']
court.fit({n: tuple(v) for n, v in p.items() if not n.startswith('post')}, ransac=False).save(Path('outputs/court/side_club_lines.json'))"
for clip in side_club side_long side_holdout; do
  uv run --group bench python -m volleyball_stats.players data/benchmarks/$clip.mp4 outputs/court/side_club_lines.json --out outputs/benchmarks/players
done
```

Whole clips rather than windows around the contacts: the method needs a track around each contact
only, but a track cut at a window edge loses the offline stitching and filtering of `players.py`.
13, 34 and 35 minutes on the M4 Pro (MPS), three clips in parallel. `players.track` crashes on
`side_long`: on a frame where BoT-SORT returns no track, `track_frames` indexes its 1-D empty output
(`tracks[:, [4, 7]]`); the tracks here were made with that output reshaped to `(0, 8)`, which is
the fix.

## Ground truth

`ground_truth/<clip>.csv`: one row per labelled contact of the contacts benchmark,
`frame,toucher,x1,y1,x2,y2,x,y`.

- `toucher`: `visible`, `occluded` (the toucher overlaps another player in the image), `none` (no
  player: floor and net contacts, and one unclear touch of `side_club`, 2079, where nobody touches
  the ball). No toucher was out of sight: every one shows at least an arm or a head.
- `x1..y2`: the toucher's box at the contact frame. Proposals came from YOLO11x at 1280 px with a
  0.05 threshold, a detector independent of the tracks scored; when none fitted the toucher (blur,
  a dive, two players in one box), the box was drawn by hand and `x,y` holds a point on the
  visible torso.
- Read on 2× crops of frames t-3, t-1, t, t+2 around the ball, with 3× zooms of t-3..t+2 for the
  doubtful ones (37 of 138); the toucher is the player whose arms or hands meet the ball and who
  sends it off.

| Clip | Contacts | Visible | Occluded | No player | Drawn boxes |
| --- | --- | --- | --- | --- | --- |
| `side_club` | 37 | 27 | 3 | 7 | 3 |
| `side_long` | 48 | 33 | 10 | 5 | 11 |
| `side_holdout` (held out, labelled before any method ran) | 53 | 39 | 8 | 6 | 7 |

## Metric

A predicted track is right when its box at the labelled contact frame has IoU ≥ 0.5 with the
labelled box or contains the labelled point; a track missing at that frame is scored on its box
interpolated over up to 0.17 s, as the method sees it. None is right only for `none` touchers.

- **truth**: the labelled contacts at their labelled frames, with the labelled types and the sides
  of `actions.classify_rally` (attribution alone). Headline: `typed`, the player contacts with a
  type (unclear touches excluded: the method needs the type).
- **detected**: `contacts.detect` in the labelled windows, typed by `actions.classify_rally`,
  matched one to one to the labelled contacts within ±2 frames (as in the actions benchmark); a
  labelled contact with no detection counts as wrong. Rows are the labelled types.
- 95% intervals: 2,000 bootstrap resamples of the contacts of each row.

## Method

Candidates are the tracks of the contact's side of the net (`actions.py`'s side; a block's side is
the blocker's), the team of a track being its median side (`players.py`). The toucher is the
candidate whose box is nearest to the ball, in box heights so that a near player 200 px tall and a
far one 60 px tall compare. Three additions, the first two from failures seen on the tuning clips,
the third from the first ASPOM match:

- **Tracks missing up to 0.17 s around the contact.** The detector drops the toucher at the very
  frames of a touch: blurred arms, a dive, a teammate in front, the setter in the net crowd. 8 of
  the 12 tuning touchers with no box at the contact frame had a track 1-5 frames away; such a track
  stays a candidate, its box interpolated over the gap. 4-6 frames score the same, 3 and 8 frames
  two fewer.
- **An arm above the head for serves, attacks and blocks.** The detector leaves the blurred
  hitting arm out of the box (as the pose model does, see the actions benchmark's relances): the
  ball is up to 0.6 box heights above the hitter's box (over 0.15 in 11 of the 16 tuning
  attacks), while a teammate standing by has it at her head. For these types the box reaches 0.5
  heights higher; among the candidates whose reach holds the ball, the nearest plain box wins. Any
  reach from 0.3 to 1.0 scores the same.
- **Feet past the net at the contact frame.** A track that swaps players in the net crowd keeps the
  median side of the player it followed first: on the first ASPOM match a block was given to a
  player of the other team, his feet 0.6 m past the net. A candidate whose feet stand over
  `SIDE_M` = 0.5 m past the net on the other side at the contact frame is out. It changes no
  labelled contact here (0, 0.25, 0.5 and 1 m score the same) and that one block on the match.

Comparison, typed contacts (all 4 steps are `bench.py`'s methods):

| Method | Tuning truth | Tuning detected | Held-out truth | Held-out detected |
| --- | --- | --- | --- | --- |
| Nearest box, either side (baseline) | 50/70 (0.71) | 49/70 (0.70) | 31/42 (0.74) | 28/42 (0.67) |
| Nearest box of the contact's side | 50/70 (0.71) | 49/70 (0.70) | 32/42 (0.76) | 28/42 (0.67) |
| + tracks missing up to 0.17 s | 56/70 (0.80) | 55/70 (0.79) | 32/42 (0.76) | 29/42 (0.69) |
| + an arm above serves, attacks, blocks | 58/70 (0.83) | 56/70 (0.80) | 33/42 (0.79) | 30/42 (0.71) |
| + feet past the net at the contact frame out | 58/70 (0.83) | 56/70 (0.80) | 33/42 (0.79) | 30/42 (0.71) |
| + equal distances to the bigger box, other side's tracks well inside (`attribute`, see the first match's answers) | 58/70 (0.83) | 57/70 (0.81) | 33/42 (0.79) | 30/42 (0.71) |
| + pose veto on sets, passes, digs (`--pose`, the veto alone) | 59/70 (0.84) | 59/70 (0.84) | 35/42 (0.83) | 32/42 (0.76) |
| **+ pose veto, then the nearest wrists within 0.2 (`--pose`, `by_wrists`, in `match.py`)** | **61/70 (0.87)** | **60/70 (0.86)** | **36/42 (0.86)** | **32/42 (0.76)** |

The side filter alone changes one contact: at the contact frame an opponent is rarely the nearest
box, the net separating the teams in the image. It matters for blocks and touches at the net.

### Results of `attribute`

| Type | Tuning truth | Tuning detected | Held-out truth | Held-out detected |
| --- | --- | --- | --- | --- |
| serve | 11/11 | 11/11 | 7/7 | 5/7 |
| pass | 7/10 | 7/10 | 4/7 | 4/7 |
| set | 16/19 | 15/19 | 10/11 | 10/11 |
| attack | 13/16 | 13/16 | 6/9 | 7/9 |
| dig | 11/13 | 10/13 | 4/6 | 4/6 |
| block | 0/1 | 0/1 | 2/2 | 0/2 |
| **typed** | **58/70, 0.83 [0.74-0.91]** | **56/70, 0.80 [0.70-0.89]** | **33/42, 0.79 [0.67-0.90]** | **30/42, 0.71 [0.57-0.83]** |
| unclear touches | 3/3 | 0/3 | 3/5 | 3/5 |
| no player (floor, net) | 11/12 | 10/12 | 6/6 | 3/6 |

- Detected: among the labelled contacts `contacts.detect` finds, attribution is as good as on the
  labelled ones: 56/68 on tuning (0.82), 30/37 held-out (0.81). The end-to-end loss is the
  detector's misses: 2 held-out serves hidden in the ball track, 2 blocks merged with their attack,
  an attack placed 4 frames late in a joust at the net, a tuning set and block. A contact detected
  1-2 frames off moves the ball, and the pick changes in crowds: 5 tuning contacts right on the
  label are wrong on the detection, 3 the other way.
- No player: floor and net contacts get no track when typed right; the detected misses are floor
  and net contacts the detector does not find, and the tuning error is the unclear touch 2079.

## No player at the ball

`unreached`: a contact typed as a touch whose nearest candidate stands over `FAR` = 0.5 box heights
from the ball (with the reach for overhead touches) is none: the ball changes course with no player
at it, mostly leaving the frame at the top and coming back, its track broken. `match.py` drops these
contacts and types the rest again, before the relances.

| Data | Touches with no player within | Real touches dropped | False contacts dropped |
| --- | --- | --- | --- |
| The three clips, detected contacts typed as touches in the labelled rallies | 0.3 | 1 | 4 of 7 |
| same | **0.5** | **0** | **4 of 7** |
| same | 1.0 | 0 | 3 of 7 |
| First ASPOM match, the review's answers | 0.5 | 0 of 116 confirmed | 16 of 22 said none |

On the first match it drops 66 touches: the 16 the review said were none and 50 never asked.

## Doubts

`ranked` gives each contact's candidates, nearest first; `gap_to_next`, the box heights between
the toucher and the next one. Two players about as near the ball is where wrong picks are (the
failures below): a gap under `DOUBT` = 0.05 makes the pick a doubt, written to `actions.csv`'s `gap`
column by `match.py` and asked in the review (`review_questions.doubtful`).

| Clips | Doubts | Wrong picks among them | Wrong picks elsewhere |
| --- | --- | --- | --- |
| Tuning, truth | 14 of 70 | 5 of 14 | 7 of 56 |
| Tuning, detected | 15 of 68 | 6 of 15 | 6 of 53 |
| Held-out, truth | 6 of 42 | 3 of 6 | 6 of 36 |
| Held-out, detected | 7 of 37 | 2 of 7 | 5 of 30 |

Half of the doubts are wrong, against 1 in 6 of the other picks. Thresholds of 0.1 and 0.2 catch
7 and 9 of the 12 tuning errors but flag 24 and 33 touches. The review also asks the touches with no
player of their team (`unknown`), one player touching twice in a row in a rally, blocks aside
(`twice`, the less sure of the two; on the first match 9 of the 33 are the ball flying out of the
frame taken for a touch, answered "nobody"), and 10 spot checks among the others, to count the wrong
picks the doubts miss. `answers.py` scores the automatic picks on a match's answers, by reason and
by gap, to set `DOUBT` from them:

```bash
uv run python benchmarks/attribution/answers.py outputs/matches/2026-10-29-aspom-1-vs-aspom-2
```

On the first ASPOM match (4K, 649 touches), the 138 touches asked were all answered: the automatic
pick was right for 10 of the 10 spot checks, 59 of the 86 close calls and 6 of the 33 players twice
in a row; 22 of the touches asked were no touch at all (mostly the ball flying out of the frame).

Since 17 Dec a run with the learned order (below) doubts instead the picks it is unsure of: the first
candidate's share of its softmax (`ranker.sure`, actions.csv's `sure`) under `review_questions.SURE`
= 0.7. `gap` is measured before that order, which often picks another player than the nearest.
`doubts.py` fits the order with each reviewed match held out and compares the two on its answers
(7 matches, 6,714 touches answered; the linear order of 17 Dec, 633 picked wrong):

| Rule | Doubted | Wrong among them | Of all wrong picks |
| --- | --- | --- | --- |
| gap under 0.05 | 994 | 124 (12%) | 20% |
| sure under 0.6 | 218 | 99 (45%) | 16% |
| sure under 0.7 | 426 | 171 (40%) | 27% |
| sure under 0.8 | 720 | 243 (34%) | 38% |

The network of 18 Dec, on the same touches (574 picked wrong): 0.6 doubts 240, 121 wrong (50%); **0.7 422, 182 wrong
(43%), 32% of all wrong picks**; 0.8 711, 240 wrong (34%). `SURE` stays.

```bash
uv run --group bench python benchmarks/attribution/doubts.py   # about 2 min
```

## Touches added in the review

The review guesses a touch added in its Match tab's player (`Questions.nearest`, then the editor's `notTwice`).
`added.py` scores it on every reviewed match's added touches but serves (whose player comes from the rotation): its
team's first player against the one the review kept, before 17 Dec and as it stands.

| 1,027 added touches | First | Listed lower | Not listed | No ball within 12 frames |
| --- | --- | --- | --- | --- |
| Before 17 Dec | 639 | 180 | 101 | 107 |
| Lost tracks (`LOST_S`), the touches either side last | 680 | 191 | 49 | 107 |

```bash
uv run python benchmarks/attribution/added.py   # about 10 min
```

A touch question on a touch the run gave no player ("unknown": no one near the ball) lists in its field the players
nearest first, the same way (`unknown.py`: the first against the player the review kept, on every reviewed match):
101 such touches, 43 right first without the lost tracks, 49 with them. A proposed player (its button, key 1) was not
added: the best way tried (the team's nearest, not the player of the touch before or after) was right 55 times of 101;
leaving out the run's players either side 48.

```bash
uv run python benchmarks/attribution/unknown.py
```

## The first match's answers

`answers.py --rerank` runs `attribution.ranked` as it stands on `actions.csv`'s contacts and
`players.csv`, a touch's player being its track's identity in `identities.csv`, against the 135
touches the review answered with a player (1 Nov). These are the hard ones (close calls, players
twice in a row, unknown players), so the share is lower than on the labelled clips.

| Method | Answered player first | Among the candidates | Tuning truth / detected | Held-out truth / detected |
| --- | --- | --- | --- | --- |
| Ties to the lower track number (before) | 85 | 122 | 58/70, 56/70 | 33/42, 30/42 |
| + equal distances to the bigger box | 93 | 122 | 58/70, 57/70 | 33/42, 30/42 |
| **+ the other side's tracks over `CROSS_M` = 1 m inside the contact's side (`ranked`)** | **97** | **126** | **58/70, 57/70** | **33/42, 30/42** |

- **Bigger box.** Most wrong picks on the match were the ball inside two boxes (distance 0 to
  both), which went to the lower track number. The bigger box, the player in front, is right far
  more often: sets 26 → 31 of 43. Tie-breaks tried on the same answers: the smaller box 65 of 136,
  the ball nearest the box centre 66, nearest its centre x 75, an anchor per type (forearms for
  passes, top for sets) 80, a track seen at the frame before an interpolated one 77. Counting as
  ties candidates within 0.02 box heights gives 97 for the bigger box alone but one fewer detected
  on the clips: exact ties only.
- **Feet inside the contact's side.** A track that swapped players at the net keeps its median
  side, so the player it follows after the swap was no candidate (track 1751 of the first match is
  a right player, then a left one: 4 sets of 5 asked). A track of the other side is a candidate
  when its feet stand over 1 m inside the contact's side at the contact frame; 0.5 m scores the
  same, 1.5-3 m one or two fewer.
- Tried and left out: the same identity touching twice in a row in a rally gives the next
  candidate when within 0.05-0.2 box heights: 1-2 more of 136, and identities do not exist yet when
  `match.py` attributes.
- Left: 9 answered players have no candidate at all (identity step: tracks with no identity, two
  serves whose server's track holds an identity 14 of team 1), 26 are second.

## Pose

`bench.py --pose` runs YOLO11m-pose at frames t-1, t and t+1 of each set, pass, dig and unclear
touch, takes the pose detection overlapping each candidate's box by IoU ≥ 0.5, and demotes a
candidate whose confident wrists (≥ 0.7) are all over 0.4 box heights from the ball. On the 112
typed contacts it wins 3 and loses none (1 tuning, 2 held-out), and end to end it adds 3 tuning and
2 held-out contacts. The 3: 10147 and 17251, a passer partly hidden by the player in front of her,
and 3136, a setter side by side with a teammate, the ball above both heads and the teammate's
wrists low.

The veto alone was left out of the module: its 3 parameters are the best of 36 combinations on the
tuning clips (55-59 of 70 across them), and the pose model misses the small and hidden touchers (no
pose for a setter 46 px tall); in a crowd a pose detection overlaps two track boxes and lends one
player's wrists to the other. Scoring every candidate by wrist distance instead (fallback: box
distance) loses 1-3 contacts: a box contains the ball at distance 0, which no wrist beats. Wrists
give no help on attacks, where the hitting arm is blurred (actions benchmark).

### `by_wrists`

The first match's answers (4K, 135 touches, poses cached around the ball on a 0.74-frame-high crop)
showed the pose pays off at 4K: every rule tried scored 98-105 against 97 for `ranked` alone, the
veto above as it stood 101, the nearest wrists among the candidates within 0.2 box heights 104 but
-1 on the tuning clips. The two together, the veto first, then among the remaining candidates within
`WRIST_MARGIN` = 0.2 of the nearest the one whose wrists come nearest (none seen: after the
others), unless the ball lies inside the nearest box and its wrists are not seen (hands above the
head, out of the box: `side_holdout`'s set 9098 went to the player behind, and the same track then
held three touches in a row, which `mark_dead` took for a dead ball). 104 on the answers (passes 12
→ 15 of 20, relances 2 → 4 of 5, digs 22 → 24); without that exception 105 on the answers, 62/70,
60/70 on the tuning clips and 35/42, 31/42 held out. Margins of 0.1 and 0.2 score the same on the
answers, 0.05 one fewer, 0 the veto alone; a box distance standing in for unseen wrists 98-104.

`match.py` runs it after `ranked` on every pass, set, dig and relance with 2 candidates or more (409
of the first match's 718 contacts, 3 crops each); the `gap` written to `actions.csv`, which the
review asks, stays the distance gap, and `mark_dead` looks for one track touching three times in a
row on the picks before the pose.

### Learned order (`ranker.py`)

A softmax over each touch's candidates, linear until 18 Dec (a small network since, below): distance to the ball and to
the nearest, box size against the tallest, wrists, the ball's place on the box, own side, track age; each again for
touches below the head; trained by `ranker.py` here on the review's touch answers and the school clips' labelled
touchers, the weights in `src/volleyball_stats/attribution_ranker.json`:

```bash
uv run --group bench python benchmarks/attribution/ranker.py outputs/matches/2026-10-29-aspom-1-vs-aspom-2:data/matches/2026-10-29-aspom-1-vs-aspom-2/2026-10-29-aspom-1-vs-aspom-2.mp4:outputs/matches/2026-10-29-aspom-1-vs-aspom-2/court.json [--write]
```

Each group held out in turn (a set of the first match, a school clip), 1 Nov:

| Held out | Touches | `by_wrists` | Learned |
| --- | --- | --- | --- |
| first match set 1 | 60 | 40 | 42 |
| first match set 2 | 70 | 54 | 59 |
| first match set 3 | 50 | 40 | 45 |
| `side_club` | 30 | 25 | 22 |
| `side_holdout` | 47 | 39 | 37 |
| `side_long` | 43 | 39 | 38 |

+12 of 180 on the 4K match, -6 of 120 on the 720p clips: `match.py` uses it on footage of
`ranker.MIN_HEIGHT` (1440) pixels or more, the rule elsewhere. It poses every touch with two
candidates or more (the rule only those below the head). Trained on the 4K match alone it gains
less (+7-8 of 139): the school clips help. Tried: the rule's pick as a feature, the model choosing
only within 0.1-0.2 box heights of the nearest (+2-6 on the match, still -2 on `side_club`).
Rerun `ranker.py --write` after a review: the answers grow (135 -> 180 on 1 Nov).

**The ball's 3D place (2 Nov).** The ranker also takes each candidate's metres on the court from the ball
(`ball3d.flight_places`, the ball's flights alone, no player's feet in it) over the nearest candidate's: it
tells apart players in line with the camera. Alone it is far weaker than the pick (477 of the 692 checked
touches against 648), yet right on 24 of the 44 picks wrong. Held out set by set on those touches: 640 -> 652.
Retrained on the answers (`ranker.py MATCH:VIDEO:COURT`, needed for the places; school clips without it), rule
against learned: 207/209, 229/237, 171/177 of 235, 264, 191. On a copy of the match, named players on the
checked rallies 651/731 -> 678/761, answered touches 607/673 -> 610/668.

**The ball's width (13 Nov).** Two players in line with the camera stand a median 22-25% apart in distance from it
on the wrong picks whose right player is another candidate (44 and 54 on the two matches), and the ball looks
that much bigger near the nearer one. `ballsize.py` reads its width in the 4K picture around each touch: the
camera is fixed, so the pixels differing from both an earlier and a later frame where the ball is elsewhere are
the ball, and the short side of that blob's smallest rectangle is its width (motion blur stretches the long
side); the median over the frames within 0.12 s of the touch, those within 0.04 s left out (hands). Against a
ball of 0.21 m at the toucher's feet (the lens file's focal length), the width of the touches named right is
1% off in the median, spread 9% (first match, 655 touches); measured on 97% of the touches. The ranker takes
each candidate's misfit over the best one's. One match trained and the other tested (checked named touches,
`outputs/benchmarks/ballsize/scripts/rank.py`): 699 -> 706 of 772 and 905 -> 915 of 998 (26 picks made right, 9
made wrong); the same within 3 with the feet taken where the box stood lowest (jumps), 4 or 8 frames around the
touch. Held out set by set in `ranker.py`: 624 -> 630 of 691 and 862 -> 865 of 957. End to end
(`benchmarks/corrections`, weights fit on the other match and the school clips): corrections 283 -> 274 and
345 -> 340 (players 84 -> 75, 102 -> 97). Cost: one more pass over about 15,000-20,000 frames a match, 4.4 and
6 min on the RTX 5080's machine, kept in `ball_widths.json`. It needs the camera's lens file and footage of
`ranker.MIN_HEIGHT` or more; the school clips train without it (`VB_NO_WIDTH=1` for the features without it).

**The whole pose, the ball's speeds and a small network (18 Dec).** The columns above, then for each candidate
(`ranker.body`) its 17 points in the three frames posed, from the ball and in box heights, the ball's speed 0.16 s
before and after the touch, and where its box stood 0.12 and 0.24 s either side; two layers of 64 and a straight line,
fit in numpy with the touches mirrored half of the time. Nothing more is read from the video: the poses were made for the
wrists alone. Each match held out whole, 6,714 touches answered: the rule 5,814, the linear order 6,077, **the network
6,140**; better from one match on (6,050 -> 6,091). Its fit takes 3 s on seven matches. The same columns read
together by attention across the candidates, or the touches either side with them, gave no more. A linear order trained
on a machine before gives way to the code's network until the next training there.

**Tried and dropped (2 Nov).** Touch answers as identity pins, where the answered player is on no candidate
(`history.md`'s idea), half the answers given and half held out: 608 -> 507 of 673, the wrong pieces' pins pull
whole identities over. Of the 78 wrong named players then: 42 wrong picks, 24 no track holding the player, 12
the player seen elsewhere. Every track cut between the rallies it spans, re-identified: 678 -> 679 of 761 for 15 min more.

## Tried and dropped

- The rule (`by_wrists`) posing serves, attacks and blocks too (5 Nov): right picks 609 → 594 of 691 and
  844 → 828 of 957 on the two matches' answers, 25 → 22, 39 → 38, 39 → 39 on the school clips.
- Anchors per type (distance to a point above the box top for attacks, at mid-height for passes):
  43-47 of 70, against 50 for the plain box at that stage (before the gap step).
- The jump, as a tie-break for attacks: the hitter's feet rise by over 0.2 box heights in the last
  second in 8 of the 16 tuning attacks, but a player walking away from the camera rises as much
  (13662: the "jumper" walks to the net); no gain over the plain box.
- Excluding the previous contact's toucher (no player touches twice in a row): loses one contact,
  because track identities swap in the net crowd (one track is both the setter and the hitter of a
  rally).
- Not tried: the ball's path (the player the ball leaves from) and the last ground position of a
  jumping player. The remaining errors are two players overlapping in the image, a depth question a
  2D outgoing direction does not settle; court positions (where mid-jump feet are wrong) are used
  by no rule here. The 3D ball's place is in the learned order since 2 Nov (`ball3d.flight_places`).

## Failures

`attribute` on the labelled contacts: 12 tuning errors and 9 held-out, of two kinds.

- **The toucher has no track near the contact frame** (4 tuning: 2101, 3954, 4551, 11017; 4
  held-out: 4711, 4839, 8546, 15393). A passer bent low and a digger diving (3954, 4839: boxes 60
  and 46 px tall), touchers hidden behind a teammate or the net (2101, 4711, 8546, 15393), a blocker
  in the net crowd (11017). 3954 and 4551 are detected at the contact frame (confidence 0.34 and
  0.6, feet on the court) but in no kept track within 0.5 s: a track shorter than `players.py`'s
  15 frames, dropped by its offline pass, or one the tracker never confirmed. 66 of 70 tuning and
  38 of 42 held-out touchers have a track within 0.17 s: the ceiling of any rule on these tracks.
- **A wrong pick among tracked players** (8 tuning, 5 held-out), all two or three players
  overlapping in the image with the ball on or between their boxes: passes (451, 10147, 11214,
  17251), sets (9161, 14070, 3136), a diving digger beside a standing player (4024), and attacks at
  the net where a teammate's box is nearer the ball than the jumping hitter's (541, 13794, 14237,
  11576, 17400). The image gives no depth: a ball at a player's head 2 m in front of the hitter
  looks the same.

## Limits

- 112 typed contacts from one match and one camera, labelled by one person; per type most
  intervals span 0.3-0.7 (blocks: 3 contacts in all).
- 720p30 footage of another camera: at 4K50 the hitting arm stays in the box more often and the
  pose model resolves wrists, which may change the reach and the pose verdicts.
- Team is the median side of a track (`players.py`): a track whose identity crosses the net, or a
  contact typed on the wrong side (ball at the net), searches the wrong team.
- The track is not the player: `players.py` swaps identities in crowds; per-player counts come from
  the identity step on top of this ([identity benchmark](../identity/README.md)).

## Next steps

- Detector recall at contact frames is the ceiling: rerun the detector at a lower threshold or on a
  zoomed crop around the ball when no candidate is near it, and let the tracker coast longer.
- Depth for crowds: the ball's 3D path, its width in the picture and a learned scorer over box, pose and ball features
  are in the learned order ([above](#learned-order-rankerpy)); the wrong picks left: [corrections_log.md](../../docs/corrections_log.md).
