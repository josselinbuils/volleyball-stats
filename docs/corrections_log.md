# Fewer corrections in the review: work log

Started 11 Nov 2026. Goal (the owner's): less work correcting the automatic labels of a match.
This file is the hand-over: what was measured, tried, kept and dropped.
Read `state.md` first (what to do next), and `history.md` for what was tried before 11 Nov and done until 22 Nov.

## How the work is run

- 11 Nov: Claude Fable 5.2 planned and reviewed, Sonnet agents executed, each pipeline one in its own git worktree. 12 Nov: one
  session did the rest itself, no agents; the reruns one at a time (`flock /tmp/vb-rerun.lock`), two heavy jobs at most (WSL has 15 GB).
- The reviewed matches in `outputs/matches/` are never written to: every rerun happens on a scratch copy.
- A change is kept only if the corrections it saves show on both matches (see "Harness").
- Each new reviewed match: `bench.py freeze`, then `bench.py score` held out before any retraining.

## Where the corrections are (7 Nov, `learn.json`, before this work)

| Corrections left to the owner | First match (129 rallies) | Second match (150 rallies) |
| --- | --- | --- |
| Touches to add | 65 | 126 |
| Touches to remove | 45 | 71 |
| Types to fix | 91 | 117 |
| Players to fix (named ones) | 91 | 100 |
| Winners to fix | 11 | 18 |

## Harness (`benchmarks/corrections/`, 11 Nov)

    uv run python benchmarks/corrections/bench.py freeze            # once: the checked rallies' truth, frozen
    uv run python benchmarks/corrections/bench.py run NAME          # scratch copy + `learn.rerun` with today's code (3 min a match)
    uv run python benchmarks/corrections/bench.py run NAME --caches RUN  # 3x faster: starts from what RUN read from the video, for a change to anything else
    uv run python benchmarks/corrections/bench.py score NAME --compare baseline
    uv run python benchmarks/corrections/breakdown.py NAME          # the errors by cause, `outputs/benchmarks/corrections/breakdown.md`

Everything lands in `outputs/benchmarks/corrections/MATCH/` (`truth.json`, `runs/NAME/`); the real match folders are only read.
A pipeline run writes nothing outside its `--out` (checked by a file snapshot before and after).
`score real` gives the real folders as they are: it matches `learn.json`'s 7 Nov numbers on the second match; on the first, 10 touches
left the reviewed page since and the names moved (880/945 found, 686/770 players).

## Baseline: today's code, run `baseline` (11 Nov, commit af9165e)

| | First match | Second match |
| --- | --- | --- |
| Touches found | 880/945 | 1102/1199 |
| Pipeline touches kept | 871/917 | 1094/1167 |
| Types | 789/880 | 972/1102 |
| Named players | 686/770 | 850/953 |
| Winners | 120/128 | 138/145 |
| To add | 65 | 97 |
| To remove | 46 | 73 |
| Types to fix | 91 | 130 |
| Players to fix | 84 | 103 |
| Winners to fix | 8 | 7 |
| **Corrections** | **294** (2.28 a rally) | **410** (2.73 a rally) |
| Rallies needing none | 34 of 129 | 38 of 150 |

The second match's real folder (429 corrections) predates the 5 Nov rally fixes: a rerun alone brings 410.

### Where they come from (first / second match)

- To add (65 / 97): outside every rally window 26 / 53; ball seen under half of ±0.4 s 19 / 25; ball seen, no contact 15 / 12;
  contact found, no player at the ball 5 / 6. By type: attacks 19 / 29, sets 13 / 18, digs 7 / 18, serves 7 / 11.
  The second match: one rally whose window holds its last 1.3 s of 31 s (18 to add), two checked rallies with no window.
- To remove (46 / 73): relance 11 / 13, attack 10 / 11, dig 5 / 17, block 3 / 12, serve 8 / 3. 23 / 34 are 0.2-0.5 s from a real
  touch (seen twice, or a timing slip that also costs a touch to add: 18 / 6 of those to add are under 0.5 s from a pipeline touch).
- Types (91 / 130), truth -> pipeline: attack -> set 10 / 15, attack -> relance 10 / 8, relance -> attack 8 / 15, block -> attack 8 / 8,
  relance -> set 8 / 6; second match dig -> floor 14, dig -> relance 11; first match pass -> floor 7.
- Players (84 / 103): another named player 73 / 83, unknown 11 / 17; same team 68 / 92; the type wrong too on 25 / 20.
- Winners (8 / 7): last touch right, result wrong 6 / 4; another last touch 2 / 0; no window 0 / 3.
- 10 worst rallies: 85 of 294 and 149 of 410 corrections (one 79 s rally of the second match: 33).

## Steps

1. Done: the harness, the baseline and the breakdown above (a Sonnet agent, 14 min).
2. Done (11 Nov), four Sonnet agents, the pipeline ones each in its own git worktree (`outputs`, `data`, `models` linked, main's `.venv`
   with `PYTHONPATH=src`), reruns one at a time (`flock`, 15 GB of RAM):
   - windows: done, nothing kept ("Tried and dropped");
   - false touches: done, nothing kept ("Tried and dropped");
   - types: done, one rule kept ("Kept"), the rest in "Tried and dropped";
   - ball: a training set to fine-tune the ball model on the two matches (the ball is about 4 px wide at the model's 512x288;
     the same model size, so no slower on either machine), labels from the reviewed touches' flights: dropped end to end.
3. Done (12 Nov): the models the owner asked about on 11 Nov ("do we use the best models?"): re-identification dropped, the
   play / no-play model kept, a learned touch type not wired in, the pose comparison (`benchmarks/pose/README.md`, `benchmarks/actions/README.md`, "Re-identification").

## Kept

| Change | First match | Second match |
| --- | --- | --- |
| A set crossing the net within 1.3 s of its touch is an attack, or a relance by its flight (`actions.SET_OVER_S`, `by_flight`; runs `types-setover`) | 294 -> 288 (types 91 -> 85) | 410 -> 400 (types 130 -> 119, players 103 -> 104) |
| A touch on a piece of track with no identity takes its track's nearest identified piece within 5 s (`identity.touch_identity`; runs `players-near`) | 288 -> 283 (players 84 -> 79) | 400 -> 389 (players 104 -> 93) |
| A play / no-play clip model, where its weights are: ends carried on, starts pulled back, the windows with play all along kept, a rally going on after a bounce played on (`playing.py`; runs `play-eskb`, the model held out) | 283 -> 281 (to add 65 -> 62, types 85 -> 82, players 79 -> 81) | 389 -> 351 (to add 97 -> 62, types 119 -> 105, players 93 -> 103) |
| A touch typed block over 1.6 m from the net is none, dropped once the touches are typed (`actions.off_net_blocks`; run `block-net` against `ctl`, 12 Nov) | 281 -> 279 (to add 62 -> 63, remove 47 -> 46, types 82 -> 81, players 81 -> 80) | 351 -> 345 (to add 62 -> 65, remove 74 -> 68, types 105 -> 103, players 103 -> 102) |
| The ball's width in the picture, a depth cue in the learned order of who touched (`ballsize.py`, 13 Nov; runs `hw-width` against `hw-none`, both with weights fit on the other match and the school clips) | 283 -> 274 (players 84 -> 75) | 345 -> 340 (players 102 -> 97) |
| A rally the play model sees and no window holds added: play 3 s or more apart from every window, one ending and one starting within 30 s of it (`playing.added`, 15 Nov; runs `add-15nov` against `ctl-15nov`, the play model held out; set on the third match, 479 -> 470 there: to add 129 -> 117, winners 22 -> 18) | 274 -> 273 | 332 -> 332 |
| An attack or relance with no flight to the next contact typed by how high it leaves alone: attack from 2.1 m (`actions.ATTACK_M`, `by_flight`, 20 Nov; runs `height-20nov` against the corrections of 20 Nov; four matches: 99 of 113 such touches right, 88 as typed before; third 468 -> 463, fourth held out 433 -> 428, types -5 each) | 280 -> 281 | 338 -> 338 |
| A rally's end carried on by the play model up to 30 s past it, 15 s before (`playing.AHEAD_S`, 20 Nov; runs `both-20nov` against `height-20nov`; third 463 -> 463, fourth held out 428 -> 419: to add 134 -> 123) | 281 -> 281 | 338 -> 338 |
| The touch's type from the gesture: VideoMAE on a clip of the credited player and the ball, its scores read with the rules' type by small heads, where its weights are (`gesture.py`, `gesture_training.py`, 20 Nov; runs `gesture-20nov` against `both-20nov`, each match typed by a model trained without it, `bench.py run --gesture outputs/benchmarks/gesture-held`; third 463 -> 429, types 127 -> 87, fourth 419 -> 392, types 136 -> 105; the four 1,501 -> 1,412, types 447 -> 329, players 413 -> 440) | 281 -> 265 (types 84 -> 61, players 79 -> 86) | 338 -> 326 (types 100 -> 76, players 98 -> 105, winners 7 -> 12) |
| A piece of track keeps its own number inside a rally, the rally hold dropped (`identity.cut`, 28 Nov; run `nohold-28nov` against `gesture-20nov`; third 429 -> 403, players 143 -> 117, fourth 392 -> 379, players 106 -> 93; the four 1,412 -> 1,350, players 440 -> 378, nothing else moved) | 265 -> 252 (players 86 -> 73) | 326 -> 316 (players 105 -> 95) |
| A rally the play model sees and no window holds added from 1.5 s of play, a window within 60 s, 3 s and 30 s before (`playing.ADD_MIN_S`, `ADD_NEAR_S`, 9 Dec; runs `add-9dec` against `ctl-9dec` on the 3 Dec and 7 Dec matches, their `play.npz` made before their review; `play_uses.py` on the checked rallies: rallies missed 6 -> 5 and 6 -> 2, false windows 3 -> 3 and 2 -> 2) | 3 Dec: 517 -> 514 (to add 178 -> 175, winners 18 -> 16) | 7 Dec: 174 -> 164 (to add 55 -> 48, winners 10 -> 5) |
| A window dropped as idle that held play gives its place to a rally, the contacts found there kept (`playing.without_idle`, 9 Dec; runs `pass2b-9dec` against `add-9dec`; rallies missed 5 -> 2 and 2 -> 2, false windows 3 -> 3 and 2 -> 3) | 3 Dec: 514 -> 509 (to add 175 -> 155, remove 57 -> 62, types 131 -> 146, winners 16 -> 11) | 7 Dec: 164 -> 164 |

The added rallies (9 Dec, part of "The sixth match's review time"): the keep rule set before the runs, over the two
matches: rallies missed down, the total down on one match at least and up on none, false windows up by at most a quarter
of the rallies gained. The limits: missed 12 -> 7, totals 517 -> 514 and 174 -> 164, false windows 5 -> 5. The second pass:
missed 7 -> 4, totals 514 -> 509 and 164 -> 164, false windows 5 -> 6 (the 7 Dec match's 108565-108636, 1.4 s starting 0.6 s after a lone serve the
owner kept as a rally of its own). Why the 3 Dec match's two windows went: `actions.no_play`'s 20 floors and more
(`BOUNCED_FLOORS`); 94304-95014 a rally then its ball bouncing about, 242969-245134 two rallies, the second's serve read
on the floor (`classify` types floor every contact after one), all its touches floors. Three ways measured: the play
alone added, its window empty (`pass2-9dec`: 512 / 164), the contacts there kept (kept: 509 / 164), the contacts typed
again in the new window (`pass2d-9dec`: 514 / 164: types 146 -> 137 but players 135 -> 149, each retyped touch asking a
player, mostly wrong). The play_uses bench's `add` step matches `match.py`'s stage "rallies": with the old limits its
windows are `rallies.csv`'s, 177 of 177 and 75 of 75.

The play model (12 Nov, `benchmarks/rallies/README.md` "12 Nov: the play model in the pipeline", each use measured alone): the
players to fix rise because 12 and 55 more named touches are found (10 and 45 of them given to the right player). Both matches
have rallies where the ball bounces and play goes on (27 and 38 such floors in the reviewed touches): a floor used to end the
rally's touches, turning the rest into floors (one 31 s rally of the second match: 23 corrections -> 9). Weights in
`outputs/learned/play/` (345 MB, trained on both matches, not in the repository), shared between the machines by the backup.

The ball's width (13 Nov, `benchmarks/attribution/README.md` "The ball's width"): the cue the wrong picks of two players in
line waited for ("Players": "a depth cue"). `block-net`'s 279 / 345 ran on weights fit on both matches'
answers; the same weights fit on the other match alone give 283 / 345 (`hw-none`), the control here. With the weights now
shipped (both matches and the clips, the width in; run `width-final`, not held out): 279 -> 271 and 345 -> 339 against
`block-net` (players 80 -> 72, 102 -> 96). The wrists stage takes 4-6 min more a match (the widths' pass).

The touches on a piece with no identity were asked in the review as unknown players: they now come with a guess, right 16 times
in 20 on the two matches; the rule fits no number to them. How those guesses show in the review was not looked at.

The slower sets over the net (1.4 s or more) stay sets, as the owner calls them. The threshold comes from 65 sets over the net on
the two matches (none between 1.3 and 1.4 s): to check on the third match. The school clips' actions benchmark does not run
`by_flight` (no camera model), so it is unchanged by construction; its ball tracks are not on this machine.

## Tried and dropped

### The fine-tuned ball model, end to end (11-12 Nov, second match, model A trained on the first only)

Model A (`benchmarks/ball/finetune.py`; WASB fine-tuned on the first match's labels, the same size and input) finds 99.4% of
the second match's labelled balls against 81.3%, 97% of those only the 1024 teacher saw, median error 2.9 px against 4.3
(`finetune_eval.py`, at 0.2; 97.9% at 0.5). The whole second match re-tracked (`finetune_track.py`, since deleted, resumable, about 55 min
alone) and rerun (`bench.py run --ball`), against today's 389:

| Run | To add | To remove | Types | Players | Winners | Total |
| --- | --- | --- | --- | --- | --- | --- |
| `players-near` (today) | 97 | 73 | 119 | 93 | 7 | 389 |
| `ball-A`: model A at 0.5 | 212 | 79 | 115 | 91 | 13 | 510 |
| `ball-A07`: at 0.7 | 257 | 56 | 82 | 80 | 15 | 490 |
| `ball-A-fill`: today's track, its frames with no ball inside the rally windows filled from A | 164 | 84 | 151 | 82 | 7 | 488 |
| `ball-A-in`: A's positions inside the windows, today's elsewhere | 205 | 70 | 117 | 86 | 11 | 489 |
| `ball-A-fill-tail`: the fill, to 2.5 s after each window | 156 | 90 | 152 | 86 | 7 | 491 |

With `ball-A`: touches lost for "ball seen under half" 25 -> 7, but "outside every window" 53 -> 142 (8 checked rallies with no
window) and "ball seen, no contact" 12 -> 39 (22 serves). The steps after the tracker rest on its habits: it only sees a
flying ball, so a ball-track run is a rally and a ball appearing is a serve. The fill keeps today's windows and serves and
still loses 67 touches: my reading (not checked contact by contact) is that touches are also found from the ball vanishing
near the hands (`contacts.hidden_contacts`) and from thresholds set on this track's jitter.
What it would take: contacts found again for the new track, e.g. a detector trained on the 2,150 reviewed touches (the
ball's path and the players around it); large and uncertain, today's finds 92% of the touches. Not started. The mirror
(model B on the second match, the first re-tracked) was not run: nothing gained to confirm.

### The fine-tuned ball model's contacts added to today's (12 Nov, evening; both matches, each tracked by the model trained on the other)

Today's track kept for everything; the contacts the fine-tuned track finds (`contacts.detect_contacts` on it) added where today's
sees the ball in under half of ±0.4 s and has no contact within `GAP`. Model B (trained on the second match, 45 min) tracked
the first (`ball_B_M1_t05.csv`, at 0.5, 55 min); model A's track of the second as above. Runs `ctl` (today's code with the
held-out `play.npz`, `bench.py run --play`: 281 / 351, as `play-main`) and `extra-*`:

| Variant | First match | Second match |
| --- | --- | --- |
| Every such contact (`extra-A0.5`; 1.01: every one, whatever today's sees, 361) | | 351 -> 354 (to add 62 -> 30, remove 74 -> 93, types 105 -> 111, players 103 -> 114) |
| Today's gaps filled from the fine-tuned track within 0.5 / 1 s of each contact, for every step after the contacts | | 366 / 363 (players 107, types 126 / 123) |
| Filtered (`extra-filt`): not a contact hidden in a gap, a turn under 2.5 times `THRESHOLD`, the ball by a player's head (from 0.25 box heights under the box's top to 1 above, within 0.8 box heights of the box) | 281 -> 284 (add 62 -> 45, remove 47 -> 55, types 82 -> 87, players 81 -> 88) | 351 -> 343 (add 31, remove 83, types 110, players 113) |
| Filtered, the gaps filled within 1 s for the players' order only (`ball3d.flight_places` of the learned order; `extra-filt-places`) | **281 -> 280** (players 84) | **351 -> 335** (players 105) |
| The same, the extras 0.5 s or more from any contact (`extra-apart`) | 283 | 336 |

The filter was set on the second match's 60 extras in its checked rallies (real 35, false 25: real ones by a head, turns 369-806
px/s but one; false ones low, at the feet, or a track jump): offline it keeps 34 of 35 and 7 of 25 there, 18 of 22 and 6 of 35 on
the first match. End to end the extras find 17 and 31 touches, but each found one brings about half a correction back: a type
(6 of 17 on the first), a player (the players' order reads the flight from today's track, empty there: fixed in part by the
fill) and the false ones (8, half of them 0.1-0.5 s from a real touch).

Not wired in: -1 on the first match is no gain, and it costs a second ball pass a match (about 55 min on the 5080, more on the
Mac) and the fine-tuning of the ball model in "Apprendre de mes réponses" (the labels' frames, 19 GB a match, then 45 min). To
decide on the third match: model A+B (both matches) tracking it, `extra-filt-places` against today's. The pipeline's change is
`outputs/benchmarks/ball_finetune/scripts/extra_contacts.patch` (its `VB_EXTRA_*` variables are the variants above), the offline
scripts beside it.

The training set (11 Nov; `benchmarks/ball/finetune_data.py`, `finetune_labels.py`, `finetune_audit.py`;
`outputs/benchmarks/ball_finetune/MATCH/`, 19 GB a match):

- Frames as the pipeline feeds the model (`decode.piped` at 1280x720, then `ball.preprocess`), 57 and 64 rallies spread over
  the match, 29 and 32 clips between rallies: 45,258 and 44,521 frames. Against `ball.csv`: the ball in the same frames 99%,
  within 8 px at 4K 99.5-99.7%.
- Two teachers' candidates a frame: the model as the pipeline runs it, and the same fed 1024x576 (stride 3: its forward was
  the bottleneck, 79 windows a second).
- Labels (`labels.csv`): per flight between two reviewed touches, RANSAC then least squares on both teachers' candidates, a
  cubic in time from 25 frames (median residual 3.5 px), a quadratic under; tolerance 45 px (the ball is 35-55 px wide at
  4K, about 6 px at 512); a flight accepted with inliers on 40% of its frames, in 3 of its 4 quarters, a path of 100 px or
  more: 450 of 472 and 404 of 422 flights. `ball` 25,598 / 23,697 (65% / 62% of rally frames; 22% / 19% of them only the
  1024 teacher saw), `unsure` 1,637 / 1,454, `offscreen` 484 / 141, `skip` 11,739 / 12,829; between rallies, the model's
  own picks (`clip_ball` 1,584 / 1,278, `clip_none` 4,216 / 5,122).
- Audit by eye (`audit/*.png`): `ball` labels only the 1024 teacher saw 59 of 60 on the ball (1 cannot tell), both teachers
  30 of 30; `unsure` 31 of 40 with the ball there; the model's picks off the path (2.6% / 2.0% of its picks) 16 of 30 false
  (shoes, arms, another ball), 14 the real ball: those frames are left out of the training.

Ball, first test on the second match (model A, trained on the first only; `weights/eval_A_M2.log`), at the threshold 0.2:
labelled balls found 99.4% against 81.3% (97% of those only the 1024 teacher saw), median error 2.9 px against 4.3;
detections in the wrong place 71 against 1, and on 1,160 of 5,122 frames between rallies where the model in use sees none
(252 at 0.5, with 97.9% found): both near zero for the model in use by construction (the labels come from its picks). The
agent re-tracks the second match at 0.5.

### The block right after an attack (12 Nov, evening; runs `block-*` against `ctl`: 281 / 351)

Where blocks cost corrections (`ctl`, first / second match): blocks to add 9 / 6, blocks typed something else 14 / 9 (attack
9 / 8), false blocks 3 / 12. The truth's blocks come 0.02-0.54 s after their attack, most at 0.22 s: the pipeline's spacing
(`contacts.GAP` + 1 frame) the owner kept.

- False blocks (18 in the checked rallies, against 26 real): the pipeline's attack 11-13 frames early and the real attack typed
  block (4), or the attack's turn seen again 0.22 s later as the ball flies on into the defence, a dig 11-13 frames after (most of
  the second match's). The wrists don't tell them (the blockers' hands are up by the ball both times: nearest wrist 0.04-0.8 box
  heights, raised); the turn's strength partly (the second match's false ones 364-480 px/s, but 6 real ones under 650); where
  the contact projects does: real blocks within 1.5 m of the net but 2 of 26 (2.4, 4.1 m), false ones past 1.6 m 9 of 18.
  Typing them as another touch (`block-retype`): 281 / 373, the touches around retyped. Dropping them inside the typing
  (`block-drop`): 279 / 352, the touches the players' reach keeps (`attribution.unreached`, which types first) move. Dropped
  once typed: kept ("Kept").
- Missed blocks: mostly one contact for an attack and its block 4-13 frames apart, under `GAP` (0.2 s): the turn signal
  (0.17 s fits on each side) cannot split them. An attack followed by a touch on its own side with no crossing (only possible
  after a block): 15 on the two matches, 6 with a block. Attacks whose ball does not cross within 1.5 s: 17 of the 23 merged
  blocks, but 44 of 295 clean attacks (mostly into the net); with the next touch on the same side or the rally's end, 16
  blocked against 27: a block put there would make more false than it finds. Not run end to end.

Left: a blocked attack from a picture of the hands at the net (the ball deflected or not), with about 60 blocks a match to
learn from; the attack's timing (4 of the false blocks are the attack found 0.25 s early).

### Players (11 Nov)

The 188 wrong players by cause, each touch at its frame against the tracks and the identity table:

| Cause | First match | Second match |
| --- | --- | --- |
| The touch is another (type also wrong, 18 of them a block credited to the attack beside it) | 25 | 22 |
| Wrong pick: the right player on a track among the first two candidates | 30 | 36 |
| The right player on a far or 3rd+ candidate, or on a track not a candidate | 6 | 12 |
| No track carries the right player at that frame (a wrong identity, or a toucher the tracker lost: not told apart; 5 serves a match) | 23 | 34 |

No runs of errors: 81 and 102 distinct track pieces. In 59 of 97 wrong picks the ball lies inside the picked box, the real
toucher 0.4 box heights away: two players in line with the camera. Of the 57 no-track cases with a pick near the ball, the
right player is seen on another track within 1 s in 31 (court distance under 3 m in 34), and the pick's identity is its
track's dominant one in 26 of 43. The pieces' confidence (median 0.99), the runner-up (the truth in 6 of 188) and the
neighbouring pieces (the truth in 8 of 114 touches within 0.5 s of an edge) tell nothing. Errors per piece edge: 14% within
0.5 s, 4-6% beyond 1 s, with the same neighbour identity.

Kept: a touch on a piece of track with no identity takes the identity of the same track's nearest piece holding one within
5 s (`identity.touch_identity`, `NEAR_TOUCH_S`; "Kept"). Of the 28 touches credited to no one (every one a correction), a
piece of the track within 5 s carries the right player in 16 of 20 (a track's neighbouring pieces share an identity: they
differ in 2 of 420 touches on pieces under 2 s).

| Idea (right players of 761 / 945 named touches with a candidate, one match trained, the other tested) | Result |
| --- | --- |
| The learned order trained on the other match's checked touches (770 / 953 instead of about 180 answers) | 686 / 850 against 687 / 849 as shipped: saturated |
| With the pose (both wrists, elbow, the pose's box IoU), the move toward the ball 0.3 s before, the box seen | 687 / 844 at best, +0..8 in sum: noise |
| With the candidate's distance to the ball's places around the contact (6 to 50 frames before and after, mean, min, share under 0.3) | -3 to +11 over the two, by the window: noise |
| One identity not twice in a row (32 of 188 errors), the touches decoded together by the learned scores, the repeat costing 0.5 to 100 | +3 / +2 at best (684 / 844 from 681 / 842), offline only: the other touch is mostly a third player's |
| A short piece (under 1 s: 19% wrong against 11%) given its track's neighbours' identity | the neighbours agree with it (2 of 420 differ) |

Out of reach then: two players in line (a perfect order would give 729 / 905: a depth cue, in since 13 Nov with the ball's
width, "Kept"), the wrong identity pieces (the identity step keeps 77% of the held-out answers: a better re-identification,
tried in "Re-identification").

### The wrong names, again (13 Nov, night; runs `cross-*` against `block-net`: 279 / 345)

Where the truth's player stands at each wrong name of `block-net` (80 / 102; scripts `where.py`, `holes.py` in
`outputs/benchmarks/corrections/scripts/`, `uv run python SCRIPT block-net`, about 10 min each): candidate #1 4 / 3 (the
learned order moved it), #2 31 / 37, #3+ 10 / 14, on no track 18 / 30, and two new groups:

- On a track the side check leaves out (13 / 8): the contact is put on the wrong side of the net (attacks and sets at the
  net, the ball high over the net line in the picture), the truth's player on their own side 0.2-0.9 m from the net; the
  pipeline names the other team's nearest (19 of 21). Letting the other side's tracks within `-CROSS_M` m of the net be
  candidates for every touch: CROSS_M -1.0 m 287 / 348, -0.5 m 283 / 347: worse (they win touches that were this side's;
  add -3 but remove and players up). Not kept, `attribution.py` unchanged.
- On a track with a hole around the contact (4 / 10, mostly attacks): the attacker's track misses 0.6-2 s around the jump
  (holes of 30-100 frames, longer than `GAP_S`), its interpolated box at the ball (under 0.3 box heights in about half);
  the picked track holds the ball's box: likely the tracker giving the jumping attacker's box to another track for that
  moment. Not run.

Both leads measured offline on `block-net` (13 Nov, day; `sides.py`, `sides2.py`, `holes2.py` beside the two scripts above,
a few seconds each), neither worth a rerun:

- The side check is not at fault. Of the checked named touches, 15 of 781 / 10 of 1006 carry the wrong team: 11 / 7 are the
  truth's block matched to the pipeline's attack 4-9 frames before it (one contact for an attack and its block: "The block
  right after an attack"), 1 / 1 the touch after a missed attack, 0 / 1 a dig right after an attack, 1 / 0 unclear; only
  2 / 1 are a ball 10-60 px past the net line on the wrong side. The camera stands in the net plane (0.1 and 0.33 m from
  it, 7.3 m behind the sideline, 3.9 m high), so the picture's net line holds at any height. The ball's 3D place
  (`ball3d.flight_places`) does not tell those touches either: it agrees with the picture's side on 9 of 13 / 6 of 9, and
  "within 1 m of the net" holds 11 / 7 of them with 86 / 126 touches of the right team.
- The attacker's hole: a same-side track with a hole around the contact (both ends within 1 s) whose interpolated box
  overlaps the picked one. At IoU 0.3 it fires 19 / 15 times: 2 / 4 wrong names made right, 15 / 10 right ones made wrong
  (IoU 0.1: 3 / 7 for 25 / 22; IoU 0.5: 0 for 2 / 1). The picked track never lives inside the hole: it is the player in
  front, the hidden one behind, and the one in front mostly touched.

The early attack (Next, "The block right after an attack"): the blocks the net rule drops are the real attack after a
false early "attack" in 2 of 11 (88521 on the first match, 51436 on the second); the other 9 are false blocks after a real
attack, with the same gaps (11-15 frames), sides and teams: out of a rule's reach (2 corrections at most). Not run.

### A wrong name on the box? (14 Nov, offline on `width-final`, no rerun)

The owner's question after Claude labelled 7 rallies of the first match (90 touches: 16 corrections left against the
pipeline's 15, its own changes 2 right for 3 wrong; Claude trusted the boxes' names). Scripts `nobox.py`, `touchreads.py`
(13 min for both matches on the 5080), `rule.py`, `whose.py` in `scripts/`, the reads in `touchreads/`.

- Where no box carries the truth's player (17 / 30), the jersey step read nothing on the picked piece in 14 / 23: its
  reads (4 boxes a piece of 2 s or more) cannot rename those touches.
- The picked box's jersey read at 5 moments around every touch (±0.4 s, 0.2 s apart; a number on 208 / 340 touches): where
  it reads one number twice or more on a wrong name, it is the pipeline's name's 5 / 13 times and the truth's 3 / 1. The
  boxes carry the right name; the wrong one is the box picked ("Players": two players in line).
- Renaming a touch to the player whose number its box reads (named touches right, 709 / 910 as run): a number read once
  fixes 13 and breaks 27; twice, 4 and 3; three times, 2 and 0 on the first match, 0 and 0 on the second. Not kept.

### Types (11 Nov)

Of the 221 wrong types, 20 are a block the pipeline never saw (one touch serving an attack and a block 0.2 s apart: a touch to
add, counted as a type), 24 follow a wrong team, 26 a false touch just before: 151 are the typing's own.

| Idea | Result |
| --- | --- |
| Attack or relance from the height, the rise, the ball above the head, its rise in the picture, in grids | the rule in place (2.1 m, 6 m/s) is at the best on both matches (±3); trees of depth 1-3 lose 3-10 held out |
| The last touch typed floor made a pass or dig by the ball's height over the nearest player's feet | AUC 0.75 but overlapping: at 0.9 box heights 3 touches for 3 floors (first), 8 for 4 (second) |
| A first touch after the other team's attack, typed relance, made a dig | the owner calls the same flights relance 7 of 9 (first) and dig 8 of 14 (second) |
| A learned model | not built: no other cell has a signal to learn |

Out of reach: the missed blocks (detection: a second contact within 0.2 s), floor or touch (the hand on the ball), dig or
relance (meant or not: "The owner's answers").

A learned type from the gesture (11-12 Nov, `benchmarks/actions/README.md` "A learned type from the gesture"): a clip around
each contact, one match trained and the other tested. Alone every model is far under the rules; stacked with the rules' type
and features, a fine-tuned VideoMAE gains 16 and 15 right types (the bar: 15 on each), the other variants 0 to 14. With the
play model in, which fixes some of the same floors: 14 and 12, under the bar. Not wired in; none tells a false touch. To try
again with a third reviewed match.

Again on four matches (20 Nov, `benchmarks/actions/learned/lomo.py`, clips around the `both-20nov` runs' contacts, `ACT_DIR=act-20nov`):
each match tested on a VideoMAE trained on the other three, the stacking head on their out-of-fold scores. Right types over the
rules: +18, +25, +33, +22 (of 872, 1,126, 1,277, 1,256 touches; the rules 797, 1,034, 1,171, 1,153), +98 in all, about a
fifth of the 447 types to correct (1,501 corrections, so about 6.5%). Alone it is 59-108 under the rules, and over the rules
with a threshold +16. It gains with the training data: 15-16 from one match, 18-25 from three on the same two. Mostly
attack / relance / set swaps, pass or dig the rules typed floor. Its cost: the clips, 7-8 minutes a match on the 5080 and
4-6 GB each kept for training, a second model of 345 MB, about 25 minutes to retrain on three matches (four trainings, the
head's scores out of fold).

Wired in (20 Nov, the owner's call): the stage "gesture" after the wrists (`gesture.retype`), its weights trained by
"Apprendre" from two fully checked matches (`learn.train_gesture`, `gesture_training`: one model a match left out to check
it gains over the rules, then one on all; 50 min for the four on the 5080 once the clips are cut). The production one groups
the contacts by the pipeline's windows (the benchmark by the true rallies). Its own check, each match typed by the model
trained without it on the matches' 18-19 Nov results: +45, +46, +43, +67 right types (+201 of 4,242). The rerun
(`gesture-20nov`): 1,501 -> 1,412 corrections (-6%): types 84 -> 61, 100 -> 76, 127 -> 87, 136 -> 105 (447 -> 329);
players 413 -> 440, every one on a touch newly named (a floor typed pass or dig: 27 more named touches, the player of those
wrong); winners 43 -> 45. 56-85 types changed a match. Its cost on a new match: the clips cut around every contact, about
7-8 min on the 5080 (0.2-0.4 min once cut, `outputs/cache/gesture/`), the model 345 MB beside the play one.

### Rally windows (11 Nov, runs `win-whole`, `win-whole2`, second match only)

The 79 touches outside every window (first 26 / second 53): the rally's last 1-3 touches after the window's end 26 / 29 (the
ball seen under 30% of the time in 4 of 5 of those tails; 5 / 6 of them after a whistle that closed the window mid-rally); the
window starting late 0 / 23 (three rallies of 18, 5 and 3 touches whose server stays behind the end line after serving, so
`served` sees no serve, as the stand ends 2-12 s after the serve; `whistled` finds it but `alone` refuses it as a window lies
inside it); no window 0 / 2 (serve faults with the ball unseen).

| Idea | Result |
| --- | --- |
| A whistled serve holding windows that start over 8 s after it, no whistle between, becomes one window (`rallies.whistled_whole`) | second match 410 -> 412 (the 31 s rally then dropped by `no_play` / `mark_dead`: its low touches near the camera type "floor"); touches in windows (`checked.py`) second +14, first -8 |
| A "floor" the ball crosses the net within 2 s after is a low touch (`classify_rally`) | the 31 s rally typed whole (27 contacts, 7 floors -> 1), but second match 410 -> 429 (to add 97 -> 126, winners 7 -> 15: 8 windows lost to `mark_dead` / `no_play` once their contacts turn to touches) |

Not run: the first match on either idea (the second already lost), the school clips' rally benchmark (their ball tracks are not
in `outputs/`). Out of a rule's reach: the unseen tails (about 40 touches: the ball model), the mid-rally whistles (11: a chain
of 3+ contacts follows 100+ real whistles a match too), the server staying behind the line (23: a serve found from the ball
leaving the server, and `mark_dead` not killing a long rally; a larger change, not tried).

### False touches (11 Nov, offline on the `baseline` runs, no rerun: no rule came close)

What they are (first / second match): 0.2-0.5 s from a real touch 23 / 34, of which a second touch on one the pipeline also
has 14 / 31 and the real one mistimed 9 / 3; no real touch within 0.5 s 23 / 39.

- The main double: a "block" 11 frames (`contacts.GAP` + 1) after a rightly timed attack, across the net: 5 of 14 and about 12 of 31.
  Real blocks at that spacing outnumber them (about 11 real for 1-3 false, 17 for 9): the turn's strength, the ball's direction
  and track jumps do not tell them apart.
- 5 of the first match's 9 mistimed are serves the owner placed 15-36 frames after the ball's first sighting, the ball already
  flying: the truth's time, not a slip (1 on the second).
- Those far from any real touch: often 2-4 relance/dig/set touches between the real attack and the floor; the ball is seen less
  around them (median 0.6-0.7 of ±0.4 s against 1.0) and its track jumps more (p90 270-810 px against 46), but both hit real touches.

| Rule (false removed for real lost) | First match | Second match |
| --- | --- | --- |
| Ball seen under 30-80% of ±0.4 s | 0 for 12 up to 13 for 143 | 4 for 19 up to 48 for 151 |
| A track jump over 80 px near the contact | 7 for 12 | 11 for 14 |
| One track twice within 0.6 s, the second dropped (23 pairs, one false in 17) | 5 for 6 | about 5 for 3 |
| A touch under 1.6x the threshold | 8 for 18 | 28 for 30 |
| A block under 1.25x the threshold | 0 for 0 | 6 for 3 |

Out of a rule's reach: the block after an attack needs the blockers' hands at the net (pose) or a learned filter; the rest a
better ball track.

### The ball's sound where it is unseen (20 Nov, offline on the `both-20nov` runs, no rerun)

The match's sound (mono, 24 kHz, 24 log bands 150 Hz-11 kHz, 5 ms steps; about 1 min a match through ffmpeg, numpy only),
its spectral rises against random moments of the rallies 0.4 s from any touch: AUC 0.78-0.82 on all the truth's touches
(serves, attacks, passes 0.84-0.94; sets 0.68-0.74), 0.68-0.73 on the touches to add where the ball is seen under half of
±0.4 s; the sound comes 30-50 ms after the truth's time (median: its travel). A logistic regression on the peaks' shape
(level, rise and decay per band; trained on three matches, tested on the fourth), the peaks kept in those gaps with no
pipeline touch within 0.3 s, on the four: over 0.85, 41 of the 239 touches to add found for 24 false; over 0.7, 52 for 65;
over 0.5, 74 for 158. At best about 17 corrections of 1,501 (1%) with every new touch's type and player right: dropped. The
unseen touches are the quiet ones (sets, the far court), and the other courts' hits sound like ours. Scripts in
`outputs/benchmarks/ball_audio/` (`hits.py` the curve and AUCs, `hits2.py` the regression, `hits3.py` the net count).

The rally's order, the same day (`grammar.py`, `grammar2.py` there): two pipeline touches in a row that break it (a pass or
set then the other side, a pass or dig then an attack on the same side, a send then the same side, over 2.5 s apart) hold
148 of the 368 touches to add, but most such pairs hold none (a send 56 of 203, a set 16 of 72, a long gap 29 of 48): the
type is wrong there, not a touch missing. A touch put at the surest sound inside a flagged pair, 40 ms before it: over 0.7,
41 right for 16 false (over 0.5, 54 for 41), on the four; each right one still needs its type and player (half a correction
each), so about 5 of 1,501 at best: dropped.

### A renamed player in the truth (20 Nov)

The first two matches' 20 Nov runs said 328 and 432 corrections against 273 and 332 on 15 Nov, players 72 -> 126 and
92 -> 192: a player's name, its spelling corrected in the review after the freeze (11 Nov), stood in their `truth.json` on 56 and 107
named touches, which the runs' names no longer matched (48 and 92 counted wrong). The scorer now takes the truth's `renames`
(`{"old": "new"}`, set on both, applied unless the run still knows the old name) and warns of a truth name no player of the
run bears (`bench.unknown_names`). Rescored: `both-20nov` 281 and 338 (players 79, 98), the four 1,501 (types 447, players
413, to add 368, remove 230, winners 43). Between `add-15nov` and `both-20nov` the first two's players moved 72 -> 79 and
92 -> 98, scattered (7 and 11 new, 0 and 5 gone, no player twice): the learned order of who touched retrained on more answers
(they are not held out from it).

## The owner's answers

- The Mac (11 Nov): the pipeline must still run on it end to end, but it may be a different one, a bit less accurate. So a
  stage with a heavy model or fine-tuned weights falls back to today's behaviour where they are missing (the guard the
  agents already build), and what the Mac's pipeline loses is said each time. One path for both when the results are close.
- Every system (12 Nov, now a rule of `CLAUDE.md`): the project is generic and runs at least on Windows and macOS; nothing
  relies on one system or machine, a more optimised pipeline on some is fine. So the play model's weights moved beside the
  matches, where the backup shares them between the machines, its stage and its training run on any device (measured on the
  PC's card and on its processor alone, and on the Mac's GPU), and "Apprendre de mes réponses" trains it.
- The weights in the repository (12 Nov)? Not as they are: "are they generic enough to improve performance for any new user
  or too specific to me?" was measured, and they do not help the one other match there is (`benchmarks/rallies/README.md`, "On someone else's footage").
- Licences (12 Nov): a non-commercial one is no obstacle, the project is not sold.
- Runtime (11 Nov): the pipeline got much faster, so a model taking more time is fine if it is clearly better; candidates
  that only run on the PC or carry another licence are tested too, and reported for the owner to decide.
- A first touch after the other team's attack that sends the ball straight back over (11 Nov): a relance when the player
  meant it, a dig when not. So no single type for it: only a cue of intent could retype it (how hard the attack came in,
  arms above the head or a low forearm save; not tried, 23 such touches on the two matches, relance 13, dig 10).
- Settled (14 Nov), by what is seen, not intent: one hand sending the ball over is an attack on any touch, both hands a relance
  on the 2nd or 3rd touch only, a dig on the first (`actions.relances_by_touch` since, the review's `relanceFirst` report). On
  `play-main`'s output (types only change; attribution reads dig and relance alike): 281 -> 284 and 351 -> 348 against the
  answers as they are, 289 -> 278 and 357 -> 342 against them with the rule applied (8 and 8 first-touch relances in the
  checked rallies, 3 on the 12 Nov match's, asked again in the review).
- Then (14 Nov) both hands on a second touch make a set, sent over or not (`relances_by_touch`, `relanceSecond`): the owner's
  2nd-touch relances and sets sent over leave at the same height (2.1 and 2.0 m, medians), labelled relance 22 times and set 13.
  On `play-main`'s output: 281 -> 284 and 351 -> 350 against the answers as they are, 286 -> 275 and 356 -> 338 against them
  with both rules applied (24 second-touch relances on the three matches' checked rallies, asked again).
- Changed the same day (the owner: a 2nd-touch ball sent over is often a deliberate relance): both hands on a team's second
  touch make a relance when the other team plays next, a set when its own plays on. The pipeline only turns a 2nd-touch
  relance its side plays on into a set: retyping a 2nd-touch set the other side plays next as a relance gave 291 and 361
  instead of 282 and 350 against the answers with the rule applied (on `play-main`'s output: of its 34 such sets on the
  checked rallies, 14 relances, 19 sets whose 3rd touch it missed, 1 attack). The review reports them on checked rallies
  (`setOver`), doubts of them before.

## The third match (15 Nov): the first numbers on a match nothing was tuned on

`2026-11-12-aspom-1-vs-le-haillan-1`, 165 rallies all checked, 1,416 touches (`bench.py freeze`). Today's code, the play model and the
learned order both held out (the order trained on the two other matches and the clips, swapped in for the run; run `m3-heldout`):
**482 corrections, 2.92 a rally** (271 and 339 on the first two, 2.1 and 2.3): to add 129, remove 65, types 129, players 137,
winners 22. The order trained on this match too (`m3-main`): 479, players 134: it gains 3, so it holds on a new match (held out
set by set, 991 of 1,114 against the rule's 933). The untouched automatic copy (13 Nov, before the teams fix) has no names to
score and 78 winners wrong (the teams on the wrong sides).

What differs (`breakdown-m3-heldout.md`): touches to add 129 against 62 / 62, mostly the ball seen in under half of ±0.4 s (74
against 30 / 39) and 8 checked rallies with no window at all (31 touches): 6 the play model sees all along (P about 0.85), which only
moved windows: now added (`playing.added`, "Kept"); the 2 others a lone serve. `SET_OVER_S` holds: the owner typed no set over the
net on this match; the pipeline's sets crossing in 1.3-1.8 s are 7 relances or attacks and 4 sets here, the other way on the first
two. The play weights are trained on the three matches since the owner's "Apprendre" of 15 Nov, 11:13 (nothing left to test them on).

The fine-tuned ball model's contacts ("Tried and dropped", `extra-filt-places`), today's code, each match tracked by a model trained
on another (third: model B, 2 h on the 5080 beside other runs, `ball_B_M3_t05.csv`), the play model held out, runs
`extra-places-15nov` (third: `extra-B-places`) against `add-15nov`: 273 -> 276, 332 -> 320, **470 -> 444** (to add 117 -> 69,
remove 67 -> 76, types 132 -> 139, players 136 -> 143). 1,075 -> 1,040 on the three. Dropped (the owner, 15 Nov): too dear for 3% fewer corrections, one match worse
(a second ball pass, about 55 min a match on the 5080; "Apprendre" 1 h 10 longer, 19 GB of frames a match kept). Model A+B (both
matches) not trained: the frames were deleted on 13 Nov. The change on today's code:
`outputs/benchmarks/ball_finetune/scripts/extra_contacts_15nov.patch` (`VB_EXTRA_FILL=1.0`, `bench.py run --extra`).

The pretrained ball model on zoomed crops (15 Nov, dropped): why the unseen touches stay unseen (168 to add on the three):
`contacts.hidden_contacts` gives up on gaps over 1.5 s (60), its flights miss (31), too few points (21)... and the far court's
ball is about 3 px in the 512x288 picture `ball.py` feeds WASB from the 4K. The same weights on a 1280x720 crop of the 4K (3
times the detail), centred on the ball's last moving sighting, only where today's track sees the ball under half of ±0.4 s inside
the rally windows (18-21% of each video, 35-37 fps on the 5080 with the 4K decode: 18-26 min a match, no training): around the
third match's 85 unseen touches to add, the ball seen over half of ±0.4 s for 91% of them (0% before). Its false hits: a still
round mark on the far wall, dropped (a point with 8 others within 6 px in ±25 frames). Today's gaps filled from it
(`--extra`, `VB_EXTRA_FILL=1.0`, runs `zoom-15nov` against `add-15nov`): 273 -> 297, 332 -> 354, 470 -> 506 (1,075 -> 1,157; to
add 245 -> 170, remove 181 -> 267, types 316 -> 361, players 300 -> 330). Its new touches are real for 82 of 157 (52%; serves
0 of 7, attacks 43 of 72), and 14 real ones lost. On the third match only the peaks over 0.5 (`zoom5-15nov`) 490, its contacts added
with today's track kept (`zoomadd-15nov`) 501. Scripts in `outputs/benchmarks/ball_zoom/` (`zoomfull.py` the pass, `tocsv.py` the
filled track, `newtouch.py` the new touches against the truth). What it would take: a new touch right three times in four, its
type and player too; the box-based jumps (the best jumper near the net in a gap: the right player 43-58%, timing within 0.2 s
37-54%) do not give it either.

## The fourth match (20 Nov): a second match nothing was tuned on

`2026-11-16-eysines-3-vs-aspom-2`, 181 rallies all checked, 1,414 touches up to the rallies' ends (`bench.py freeze`, 20 Nov).
Today's code (3f6f2a4), the play model and the learned order both held out (the match's own `play.npz`, made on 17 Nov by the
weights of 15 Nov trained on the other three; the order of before its answers, `d5dc92f^`; run `m4-heldout`, 10 min):
**433 corrections, 2.39 a rally** (2.18, 2.34, 2.92 on the first three): to add 134, remove 48, types 140, players 101, winners
10; 34 rallies at zero. Touches found 1,280 of 1,414, kept 1,250 of 1,298, types 1,140 of 1,280, named players 1,051 of 1,152,
winners 169 of 179.

The harness first said 540 (2.98): since 18 Nov a checked rally ends with its last action (`web.closed`), so the review's
bounces after it (106 floors on this match, none on the first three) stood in the truth while the pipeline's there leave.
`bench.in_rally` cuts both at the rally's end, as `learn.from_checked` does since 19 Nov; the first three's scores unchanged.

What differs (`breakdown-m4-heldout.md`): to add, the ball seen in under half of ±0.4 s 66 (74 on the third), outside every
window 37 (5 checked rallies without one, 15 touches), no player at the ball 15 (5); "Balle manquée" (new on 18 Nov) 29
corrections, 15 of them a pipeline floor; types: relance and attack confused both ways 30, attack -> set 11, block -> attack 10;
players: 87 of 101 another named player, 81 on the right team.

## Re-identification: the models compared (11-12 Nov), dropped end to end

The same cached crops for every model (about 4 a piece, so OSNet scores a little under its usual 12). "Kept": the review's
held-out answers kept by the identity step (`benchmarks/identity/answers.py`); rank-1 and AUC: same or another player within
a team, pieces 120 s apart or more (181 and 133 queries).

| Model | Licence | First match kept (of 565) | rank-1 / AUC | Second match kept (of 338) | rank-1 / AUC | Embedding, min a match |
| --- | --- | --- | --- | --- | --- | --- |
| OSNet-AIN as today (12 crops) | MIT | 422 (74.7%) | | not reproduced | | 5.4 / 6.2 |
| OSNet-AIN (cached crops) | MIT | 410 (72.6%) | .80 / .76 | 238 (70.4%) | .77 / .85 | |
| PersonViT-S, MSMT17 (a third party's port) | Apache-2.0 | 437 (77.3%) | .89 / .90 | 259 (76.6%) | .76 / .91 | 0.8 |
| CLIP-ReID ViT-B/16, Market-1501 (ONNX, 345 MB) | MIT | 442 (78.2%) | .91 / .85 | 262 (77.5%) | .88 / .92 | 3.3 |
| SigLIP base | Apache-2.0 | 433 (76.6%) | .85 / .85 | 251 (74.3%) | .80 / .90 | 1.2 |
| DINOv2 small | Apache-2.0 | not run | .74 / .75 | 243 (71.9%) | .64 / .77 | 0.7 |
| DINOv2 base | Apache-2.0 | not run | .69 / .75 | 249 (73.7%) | .62 / .76 | 1.5 |
| PersonViT + CLIP-ReID | | 438 (77.5%) | .88 / .89 | 265 (78.4%) | .84 / .91 | |
| PersonViT + OSNet | | 434 (76.8%) | .85 / .84 | 256 (75.7%) | .75 / .88 | |
| CLIP-ReID + OSNet | | 432 (76.5%) | .84 / .79 | 233 (68.9%) | .80 / .87 | |

PersonViT and CLIP-ReID lead on both matches; DINOv2 does not beat OSNet; joining a model to OSNet does not help. The
weights' training sets (MSMT17, Market-1501) are research-only, as OSNet's in use already are. PersonViT and SigLIP and
DINOv2 run on both machines; CLIP-ReID was run with ONNX on CUDA, the Mac not checked; no time measured on the Mac. No
SOLIDER or TransReID weights found to test. The "77%" of the docs was not reproduced: today's code gives 74.7% on the first
match; on the second, OSNet's own cache lacked pieces and a decode error stopped it.

End to end (12 Nov, runs `reid-*`: the match rerun with the candidate's vectors in `embeddings.npz`, the code of the worktree
with `identity.DIM` read from `REID_DIM`, since removed):

| Vectors | First match | Second match |
| --- | --- | --- |
| OSNet, today (`players-near`; the control `reid-orig` the same) | 283 (players 79) | 389 (players 93) |
| PersonViT | 279 (players 75) | 393 (players 97) |
| CLIP-ReID | 280 (players 76) | 443 (players 147) |

Neither gains on both: not kept. CLIP-ReID's 147 holds 51 touches of one player left with no name on the second match (the
names given in the review no longer land on one of its identities); 96 without them. The candidates' caches lacked 13 of the
second match's 20,983 pieces: given empty vectors, and OSNet with the same 13 emptied scores 389 too (`reid-orig-z13`). The
runs of 11 Nov under these names were invalid (the rerun's subprocess imported the main checkout's code) and deleted. What
the offline scores promised (about 77% of the held-out answers kept against 70-73%) does not reach the touches: most wrong
players are a wrong pick among the candidates at the ball, not a wrong identity ("Players"). Scripts:
`outputs/benchmarks/reid/scripts/` (`e2e.py`, and `reid_all.sh` for the order of the runs).

## The players (28 Nov): where the 440 come from, the rally hold dropped

Run `gesture-20nov` (1,412 corrections, 440 players), each wrong player sorted by where the truth player stands at the
touch (`identities.csv`, `players.csv`; scripts in the session's scratch, not kept):

| Cause | n |
| --- | --- |
| The truth player's track at the ball, another picked | 287 |
| The truth player on no track at the touch (within 2 s: 66, not: 32) | 98 |
| The truth player's track there, its box missing at the touch frame | 54 |
| Same track, another identity | 1 |

- Wrong picks (287): the picked box is the nearer to the ball in the picture for 197 (the ball inside it for 110), the
  truth's for 31; 228 of the same team. Two players in line with the camera, which the learned order's 3D place and the
  ball's width already address.
- On no track (98): for 60 the picked track holds the truth player in another of its pieces, and its pieces around the
  touch are someone else's for 40: the tracker swapping players, not a lone wrong piece (smoothing would fix 5).
- Dropped, a player's habits (each identity's share of the touch's type) as a tie-break in close calls: from the
  pipeline's own picks, 10-28 made right for 48-238 made wrong (gaps 0.1-0.5 box heights, ratios 1.5-3); even from the
  owner's answers, 6-36 for 15-245. Sets lean on two setters a team, the rest is spread over every player.
- Dropped, the jump for attacks (`jumps.measure` on the pick and the nearest other player, 448 attacks: the wrong ones and
  the close calls): "the pick did not jump, the other did" makes 4 right and 7 wrong; the truth hitter is seen jumping on
  7 of the 78 wrong picks (41 have no box at the touch).

Seen on the video (contact sheets of ±2.4 s around 20 of them, picked and truth tracks drawn), the "swaps" are not the
tracker's: the track follows one player and its pieces carry the wrong number, a re-ID error. The identity step's rally hold
made it worse: inside a rally each track took the number of most of its frames, and at the touch that number was more often
wrong than the piece's own. Dropped (`identity.cut`): wrong players 440 -> 378 on a full run (`nohold-28nov`, "Kept"); tried
with the identity rerun alone (457 then, `benchmarks/identity/README.md`): holding only the short or unsure pieces 407-424,
the server's piece held from before the window 473, the vote weighted by confidence 457. The 289 wrong picks with the truth
player's box at the ball show no track swap on the four sheets checked: they stay with the learned order.

## The learned order's wrong picks (29 Nov): a video model of the toucher, not kept for now

The learned order held out by group as `ranker.py` (each set of a match, each clip): 3,607 of 3,941 matches' touches
right (rule 3,440), 101 of the 120 clips' (scripts in the session's scratch, not kept).

- More of the tracks' own features, each as a column of the conditional logit or through a small MLP: the box's rise
  (a jump), speed before and after, height change, place on the court, a weight set per touch type: -5 to +2.
- Retraining the shipped weights now that the fourth match has its ball widths: 3,611 before, 3,609 after (fit on
  everything, scored on everything): the shipped weights already read them. Kept as they are.
- A video model of the toucher: VideoMAE-base (as `gesture.py`) on a 16-frame clip of each candidate, centred on its box,
  the rest of the picture dimmed, trained listwise over a touch's candidates (the right one and two wrong among the nearest
  three), each match scored by a model trained on the other three (11,450 clips, 11 min a training on the 5080, 3 to 4.5
  min to cut a match's clips). Alone, between the two nearest candidates, it is about as right as the learned order
  (first / second match: 644 / 870 of 658 / 908, the learned order 633 / 870) but wrong on other touches. Combined, its
  score in the learned order (the two nearest only, whose clips exist for every touch):

| | first | second | third | fourth | matches |
| --- | --- | --- | --- | --- | --- |
| The learned order today | 638 | 874 | 998 | 1,097 | 3,607 |
| + the video score (stacked, linear) | 647 | 874 | 995 | 1,102 | 3,618 |
| + the video score (stacked, small MLP) | 646 | 874 | 999 | 1,108 | 3,627 |

  +11 to +20 of the 334 wrong picks, all on two matches; the touches where the two models disagree are not told apart by
  either's confidence. Not built into the pipeline for now: a third VideoMAE stage (training and a clip per candidate, a
  few minutes a match on the 5080, far longer on a Mac) for about 5 corrections a match. To reopen with more matches.
  Reopened on seven matches on 18 Dec: "The toucher's video model on seven matches".

## The benchmark pairs touches one to one (29 Nov)

A pipeline touch used to stand for every truth touch within `SAME_S` (found above kept on every match). Now one to one,
nearest first: `score real`, total before / after: 291 / 285, 428 / 420, 480 / 465, 498 / 487 (adds +8 to +32, types and
players lower as many). Older runs' numbers are on the old count.

## A confidence score per rally (29 Nov): not kept, the sure rallies are the short ones

`benchmarks/corrections/confidence.py nohold-28nov`: each checked rally read on the pipeline's window over it (its
touches, `doubts.doubtful`, the learned order's margins, the identities' confidence, the ball seen, P(play) at its
edges, how it ends: 30 measures), a logistic fit on three matches scoring the fourth. 613 rallies, 157 needing nothing
(26%); AUC 0.83-0.85 on each held-out match. The surest 30 still hold 3 wrong rallies (5 corrections), the surest 100,
30 (41); and the sure ones are serve-only rallies (the surest 30 all have one touch: 0.9% of the play time, the surest
150 only 10%). No threshold is "always right", and what it would skip takes seconds to watch. The errors left among
the sure ones are those no measure sees: a winner, a pass missed after a serve, a type. So the owner's time is cut
by fixing faster, not by watching less: the next review's `review_time.jsonl` says how the time splits.

## The fifth match's review time (6 Dec) and a snap of added touches: not kept

The 3 Dec match (`benchmarks/review_time/summary.py`): 5 h 17 over two days; the match tab 3 h 27, the names tab 1 h (mostly
5 Dec afternoon, the names tab's bugs fixed that evening, before its work was logged), the questions 34 min, applies 15 min.
Rallies with nothing to fix took 10 min of the match tab (25 rallies, median 20 s); those with three corrections or more
2 h 11 (76 rallies, median 90 s). Added touches cost the most: 204, a median 17 s since the fix before against 5-6 s for a
player or a type, 55% after frame steps. Frozen (`bench.py freeze`): 184 rallies, 1,608 touches; a rerun with the match's
`play.npz` leaves 517 corrections, 178 to add (blocks 44, attacks 41, sets 31, digs 30), the ball seen around only 79 of them.

A snap tried (scratch, not built): the touch added at the frame of the ball's sharpest change of flight up to 0.5 s before
where the video stopped (`contacts.velocity_change`, the rally's touches left out). The video stopped 0-0.5 s after the
touch, it lands within 3 frames for 58-65 of the 178 and elsewhere for 75-83 (a median 12 frames off); kept only above a
change of 500 px/s, it snaps 46% of the stops and is right 66% of those. A wrong snap is a correction more: not kept. The
touches the pipeline misses are those the ball's flight does not show (unseen, or a block merged with its attack).

## The sixth match's review time (9 Dec): missed rallies, N between two rallies, where the tab opens

The 7 Dec match, 84 of its 113 rallies checked (`benchmarks/review_time/summary.py`): 2 h 10 so far; the match tab 1 h 14
(the video playing 27 min of it), the names 31 min, the questions 22 min. The rallies with three corrections or more take
65% of the match tab (29 rallies), 2.6 corrections a checked rally against 3.3 on the 3 Dec match. Every touch is added by
N, 71% of the players are picked by key; types, results, removals and "Valider" all by the mouse.

- **A rally the pipeline missed costs 20-40 s to find**: "Valider" goes to the next rally, the owner comes back and looks
  for the serve (6 times on this match, 8 on the 3 Dec one). Each lies between two windows 25-90 s apart, and the play
  model sees play there for 1.5 s or more, under the 3 s `playing.added` asked, or over 30 s from a window. Now 1.5 s and
  60 s (`benchmarks/rallies/play_added.py`, four matches, the part reviewed): 19 of the 27 rallies the owner started
  between two windows added, against 8; 1 window on no rally, as before; at 1 s, 24 and 6. The corrections harness
  (PC, 9 Dec, "Kept"): 517 -> 514 and 174 -> 164, rallies missed 12 -> 7; with a second pass over the windows dropped as
  idle, 509 and 164, missed 4.
- **N at a missed rally's serve** filed it in the next rally, 14-19 s later, stretched back and unchecked; the owner
  removed it and clicked "Nouvel échange" (twice). N there now starts the rally (`startsRally`, [review.md](review.md)).
- **The Match tab opened behind the owner** three times, at the first rally not checked or at a place kept by an older
  reload (380-835 s to seek, a touch added twice). It opens where its video stood when last left (`keptPlace`).

Not pursued: the player guessed for an added touch (right first for 26 of 58 here, 133 of 195 on the 3 Dec match; blocks
1 of 14, the blocker's track lost and the referee's on the ball), about 2 min of the match tab; the referee hid the net
the whole match, so it says little of the next ones (the owner). The frame steps before each N (a median 13 taps, 4 min of
the match tab here, 14 min on the 3 Dec match) stay: a touch sits on the contact's frame (the owner; the action model
reads 16 frames, every third from 21 before it to 24 after, `gesture.OFFSETS`). "Valider", the actions and the removals are
clicked by habit, their keys work (the owner).

Pushed, and seen at work in the 10 Dec match's review: one missed rally started by hand, by N, against 8 on the 7 Dec one.

## Done on the PC (13 Dec): the trainings told from the weights in place

Written on the Mac (`trainings.py`, docs/review.md "Applying and learning"): a training is told on a match no weights
saw, from the weights in place and the ones they replaced. Run there on the two matches this Mac holds:

- The order's training whole. Held out by set, 1,769 touches: rule 1,558, learned 1,607, as before the change. The
  2 Nov match whole, 957 touches: rule 845, an order fit without it 877, the one in place 877, kept. Run again, no
  match new to it: no verdict. The order in place said fit on 800 of its touches: told again (873 in place, 877
  before: not clearly apart, nothing back). In place with its weights' signs turned, 1 right: the one of before came
  back.
- The gesture training cut short (40 touches a match, one epoch): the real weights in place and aside both 30 of 31 on
  the 2 Nov match, the short training 25, refused; untrained weights in place, 9: the real ones came back.
- The play training cut short (5 minutes a match, two steps): of the 2 Nov match's 2,069 sure clips, the real weights
  in place and aside both place 1,957 right (94.6%), none 1,930, the short training 1,930, refused; two-step weights in
  place, 1,699 (82.1%): the real ones came back; a training that replaces weights leaves them aside.

Done on the PC on 13 Dec (18:30-20:24), told on the 10 Dec match. Right with no weights / in place / new: order 734 / 782 /
782 of 841, kept; play 28,973 / 29,092 / 29,067 of 30,628 clips, refused; gesture 754 / 810 / 808 of 855, kept. The weights
replaced are in `outputs/learned_previous/` (this machine only). The matches trained on before 12 Dec were all seen by the
weights in place: none is told again.

## Fewer touch questions, a better player for an added touch (17 Dec)

The 10 Dec review (4 h 24, its breaks left out since 24 Dec): its 156 "close" touch questions kept the proposal 142 times (11 min), and 34 of its 84
touches added had their guessed player changed.

- **Touch questions from the learned order's doubt**: the boxes' gap (`attribution.DOUBT`) is measured before the
  learned order reorders the candidates. A run with the order now writes its share for each pick (actions.csv's `sure`)
  and the review asks those under 0.7 ("Joueur incertain"). Held out by match on the 7 reviewed matches (6,714 touches,
  633 picked wrong): 426 asked, 171 wrong (40%), against 994 and 124 (12%) for the gap
  (`benchmarks/attribution/doubts.py`). Matches run before keep the gap until run again.
- **An added touch's player** (`benchmarks/attribution/added.py`, 1,027 added touches but serves): right first 639 ->
  680. Of the 101 whose player was in no list, 81 had their track lost at the touch and seen within 2 s: such players
  now count, by their box nearest in time up to 1 s (`review_questions.LOST_S`; 15 frames +6, 25 frames +8, 50 frames
  +13, a penalty on their distance only loses). The players of the touches either side come last (no one plays twice in
  a row, a block aside: the truth was never the next touch's player, 0 of 304, and 2 of 539 the previous one's): +23.
- Not kept for an added touch: the learned order without the wrists (+5 over the distance, not worth a model in the
  server); with the wrists, poses made at the added frames, +25 more (688 against 663 on the same touches) but a pose model
  in the review server for each touch added; the ball between the two seen either side when none is within 12 frames
  (68 of the 107 with no ball: 26 right, 27 wrong, a field filled wrong more often than right).
- Touch questions with no player ("unknown", 41 of 63 on 10 Dec): the field's first is the review's player 43 -> 49 of
  101 with the lost tracks above (`benchmarks/attribution/unknown.py`); a proposed player not added (right 55 of 101 at
  best, the button wrong nearly half the time).

## Sets sent over, Names tab proposals (17 Dec)

- **A set whose ball crosses the net within 1 s**, the other side playing next in the same rally, the net crossed
  once: an attack under 0.3 s, a relance under 1 s (`actions.sent_over`, after the gesture's types). Replayed on the 7
  reviewed matches (`benchmarks/actions/over.py`): 55 types made right (34 attacks, 21 relances), 3 sets made wrong. On
  the 3 matches typed by the gesture model (weights that never saw them) 7 and 1; the 10 Dec review fixed set -> relance
  9 times, set -> attack 5. Matches run before keep their types until run again.
- **Names proposed with a low likeness: no floor.** Held out by match (`benchmarks/identity/names.py`'s proposals), the
  proposals under 0.8 were right 15 times and wrong 2, those over 0.95 33 and 0; wrong ones sit at 0.7-0.95 among the
  right ones. The 10 Dec Names tab (52 min) went to marking pictures of someone else on the cards (94 marks, 19 min),
  typing the names of a team new to the roster (28, 10 min) and picking the player of a marked picture (90, 7 min: the
  list had them first 38 times of 82, under 20% 36 times; on 7 Dec 48 and 22).

## The Names tab: pictures to mark first, a better list, shorter applies (18 Dec)

Measured on the 608 marks whose player was said, each on its cards as they stood then: the 7 reviews replayed
(`benchmarks/identity/marks.py`). The final cards, which `likely.py` scores, are clean and hid the gap with the live review
(the player first 76% there, 38 of 82 in the 10 Dec review).

- **A marked picture's list**: a card compared by its 24 pieces most like the picture's, not by its mean, which other
  people's pieces pull away while the card is not reviewed. Held out by match, the right player first 59% -> 72%, in the
  first three 77% -> 83%, no match worse. 8 pieces 69%, 16 72%, 48 73%, 150 71%. 99 of the 608 marks had no card of their
  player yet: no list can have them.
- **The pictures least like the others first** on each card. On the 73 cards partly marked, the first picture is a marked
  one 37% -> 67%, the first marked one stands 2.7th -> 1.7th, the last one 5.0th -> 3.8th, of 8.
- Not kept: the roster's looks from earlier matches (first 67% -> 68% beside the other features, its fitted weight a
  tenth of the card's); the pieces marked but not applied yet taken out of the cards (60% -> 60%); a mean
  without the pieces least like it (60% -> 55%). No outline on the odd pictures: at a threshold finding 6 marked ones in
  10, 1 in 10 of the right ones would be outlined too.
- **An apply** works on the boxes' columns: 18.5 -> 10.8 s on the 10 Dec match, the same files written
  ([pipeline.md](pipeline.md)).

## Why the video goes back (18 Dec): missed touches added frame by frame, and saves refused after a restart

`review_time.jsonl` of the 3, 7 and 10 Dec matches, the Match tab's time split by what each stretch ended in, a pause counted
up to 20 s (the 2 h 38 of the 10 Dec match is 97 min so: the beats count a pause up to 60 s).

| | 3 Dec | 7 Dec | 10 Dec |
| --- | --- | --- | --- |
| Match tab | 168 min | 71 min | 97 min |
| Adding missed touches | 73.5 min (198) | 32.3 min (81) | 31.7 min (84) |
| of it, stepping frame by frame | 33.4 min | 17.8 min | 17.0 min |
| Frame steps in all | 7,042 | 4,303 | 3,729 |

Next on 10 Dec: going back and changing nothing 22 min (57 times), results 10 min, removals 7 min; unclear rally ends are a
small part. The video stops a median 0.2 s after the contact: stopped within 0.1 s, a touch takes 3 s; 0.3-1 s late, 7-11 s and
25-47 steps.

- **A step back was slow**: the review plays the import, and a frame back decodes from the keyframe before it. Until its
  picture shows, in Edge on the PC's GPU (median / 9 in 10), on 5 minutes of the 10 Dec match encoded again:

| Keyframe every | Step back | Step forward | Size | PSNR | Ball seen |
| --- | --- | --- | --- | --- | --- |
| 100 frames (before) | 97 / 144 ms | 51 ms | 288 MB | 46.26 | 40.96% |
| 50 | 49 / 73 ms | 48 ms | 312 MB | 46.45 | |
| 25 (kept) | 25 / 39 ms | 23 ms | 351 MB | 46.87 | 41.03% |

  (the source: 40.86%, the ball at the same place within 10 px on 99.3% and 99.4% of the frames both see it.) From the next
  import; the matches reviewed keep their files. A Mac keeps the camera's own, a keyframe every 0.6 s.
- **"Non enregistré : la revue a changé dans une autre fenêtre" with a single window open**, 4 times (54 saves refused), each
  right after the server restarted: the restart pins the checked rallies' winners and locks, which changed the state the
  page saves from. Those entries no longer count (`review_answers.fingerprint`). One time had none: a save written whose
  answer the stopping server had not sent yet, most likely; it now stops a moment after the last one (`app.stop_after`).

## The toucher's video model on seven matches (18 Dec): 4% fewer corrections, dropped

The video model of 29 Nov again (VideoMAE-base, a 16-frame clip of each of the nearest three candidates, the rest dimmed,
listwise), on the seven reviewed matches, each scored by a model trained without it, its score as three more columns of the
learned order, also fit without the match. The right player is among the candidates for 320 of the order's 637 wrong picks.

| Touches right | 29 Oct | 2 Nov | 12 Nov | 16 Nov | 3 Dec | 7 Dec | 10 Dec | all |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Answered | 692 | 957 | 1,114 | 1,178 | 1,286 | 646 | 841 | 6,714 |
| The learned order | 635 | 869 | 998 | 1,097 | 1,134 | 562 | 782 | 6,077 |
| + the video score | 646 | 883 | 1,003 | 1,112 | 1,152 | 581 | 795 | 6,172 |

132 picks made right, 37 made wrong. Trained on top of the order's own score: +43 only; the two averaged: +98, no better.

The pipeline run again with and without it (`corrections/bench.py run`, both orders held out, the scores found by track within
12 frames of each contact; the play and gesture weights those in place, the same for both):

| Corrections | 29 Oct | 2 Nov | 12 Nov | 16 Nov | 3 Dec | 7 Dec | 10 Dec | all |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Without: total (players) | 236 (71) | 342 (106) | 370 (106) | 353 (90) | 428 (160) | 134 (49) | 212 (72) | 2,075 (654) |
| With | 226 (61) | 330 (93) | 358 (94) | 339 (74) | 412 (144) | 126 (41) | 200 (59) | 1,991 (566) |

Better on every match: 12 corrections less each, 13% of the players'. The doubts are told better too: the touches asked under
`SURE` 390 -> 186 over the seven (29 a match), the wrong picks not asked 185 -> 166.

What it gives the owner: a player's fix takes 4-5 s and a touch's question 3-4 s (`review_time/summary.py`), so 2 to 4 min of
the 3 h 30 to 5 h 20 a match takes. What it costs on the 5080: 2 to 3.5 min a match to cut the clips, then their scoring, and a
training of about 10 min five times at each "Apprendre" (four held out for the order's columns, one on everything), more with
each match, far longer on a Mac; 345 MB of weights to share. Dropped (the owner, 18 Dec): too dear a learning phase. The scripts and the held-out scores are in
`outputs/benchmarks/toucher/`.

## A toucher for the contacts the gesture makes touches (18 Dec), kept

**Problem**: a contact typed "floor" gets no toucher, and the gesture, read after the touchers, then makes a pass or a dig of
some of them: a touch without a player, each a correction. **Fix**: those get their toucher after the gesture, as the others do
(`match.py`, `late`), their poses read in the same pass over the video. **Result** (run `late`, the orders held out, the four
matches run): 29 Oct 236 -> 221, 2 Nov 342 -> 315, 12 Nov 370 -> 359, 16 Nov 353 -> 341; the players alone move (373 -> 308),
nothing else does.

## A set's last rally won by the set's winner (18 Dec), kept

**Problem**: a rally's winner comes from its end and, when they differ, from the next serve. A set's last rally has no
next serve: 8 of 21 were wrong over the seven matches. **Fix**: `points.set_winners` gives it to the set's winner, from
the final score given, else to the team ahead once it has 18 points (under that the recording may have stopped mid-set:
`side_holdout` ends at 11-10). **Result**: winners right in 916 of 951 rallies against 909, none made wrong; the four labelled clips
unchanged (45 and 43 of 48). It costs nothing.

## Who touched the ball: the whole pose read by a small network, and each team's six (18 Dec), kept

Two changes, both without another pass over the video.

**The order of the candidates** (`ranker.py`, `benchmarks/attribution/README.md`). **Problem**: 574-640 of the 6,714 touches
answered were credited to another candidate than the right one; the order saw only the wrists of the poses it had
made. **Fix**: each candidate's whole pose round the ball, the ball's speed before and after, the candidate's own moves, read by
a small numpy network instead of a straight line. **Result**: each match held out whole, 6,077 -> 6,140 right; its
training takes 3 s. A linear order trained on a machine before 18 Dec gives way to the code's. The doubt asked in the
review (`SURE` 0.7) holds: 422 touches asked, 182 wrong, against 426 and 171.

**Each team's six** (`identity.line_up`). **Problem**: a piece of track is sometimes given a player who is not on court then (a
substitute, or a double of one seen elsewhere). **Fix**: the six longest seen identities of each team over the 10
rallies either side; a piece of another identity takes the one missing of the six, if there is a single one, or its
runner-up when that is a missing one. **Result**: at the touches answered, 43 names made right and 5 wrong over the seven
matches, more right than wrong on each; the same with every constant moved.

The pipeline run again on the seven matches (run `abf`, the two with the toucher above, the orders held out by match, against
`base`), corrections and players among them:

| | 29 Oct | 2 Nov | 12 Nov | 16 Nov | 3 Dec | 7 Dec | 10 Dec | All |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Before | 236 (71) | 342 (106) | 370 (106) | 353 (90) | 428 (160) | 134 (49) | 212 (72) | 2,075 (654) |
| After | 206 (42) | 309 (73) | 344 (80) | 327 (62) | 374 (106) | 117 (32) | 183 (42) | 1,860 (437) |

A third fewer players to correct, a tenth of everything; two more types, nothing else moved.

Dropped on the way:

- **Who serves from the rotation** (a hidden Markov model on each team's serving order, read from the identities' confidence):
  12 made right for 3 alone, 3 more after the six above. Not worth 60 lines.
- **The touches either side read with each one** (the order's network fed with the sequence, or an attention across the
  candidates): no more than the network alone.
- **Blocks merged with their attack** (107 missed right after an attack, under `contacts.GAP`): a network on the ball's path
  0.3 s before to 1 s after, the crossings and the next touch, each match held out: at best 25 right blocks put for 37 false.
- **False touches dropped by a network** (the same columns, the touches and the windows around, each match held out): on the two
  newest matches' reruns, at 0.7 of it, 20 dropped for 10 real ones lost, ten corrections of 557. The gain is the noise's size.
- **The types' heads fed more** (the VideoMAE scores of the two touches either side, the toucher's pose, the ball's path; the
  four held-out models trained again on the seven matches, 7,102 touches): the rules 6,340, today's heads 6,704, the best
  of twelve others 6,727. The touches' types are near what these clips can tell.
- **Windows ending too early** (95 touches after 65 rallies' end): the same unseen tails and mid-rally whistles as on 11 Nov.

## A model that looks for the touches on the whole court (18 Dec), dropped

**The idea**: a third of the corrections are touches to add, mostly with the ball unseen; a model that watches the court
rather than the ball could place them. RegNetY-800MF with the features shifted between 64 frames of the court 1,280 px wide,
trained on five matches for a heat map of the touches and their kind, told on the two it never saw (3 and 10 Dec), beside the
runs with the two changes above (557 corrections). **The bar, set before**: 10% fewer corrections on these two and 10 min more
per "Apprendre".

| Kept from | Touches it adds, 3 Dec | right | 10 Dec | right |
| --- | --- | --- | --- | --- |
| 0.3 | 112 | 65 | 34 | 17 |
| 0.4 | 73 | 54 | 14 | 9 |
| 0.5 | 52 | 40 | 6 | 5 |

At 0.4, 63 touches found for 24 false ones, and the kind is right on 40 of the 57 inside the windows; its score also tells 17 more false
touches than real ones from the pipeline's. In all 35 to 40 corrections of 557 (under 7%), nearly all on the 3 Dec match, whose
footage is the worst. Its first training takes 2 h 15 on the 5080, and each match 5 to 7 min more. Under the bar: dropped, the short
training not tried.

## The touches the ball's track misses or tells twice (19 Dec), kept

**Problem**: most touches still added by hand (739 of 1,860 corrections) have no contact: the ball is unseen there. But what is
played around them often says one is missing: a set the other side answers had an attack, a rally opening on a reception had a serve.
**Fix**, three parts, without another pass over the video:

- **Missed** (`unseen.missing`, `touches`): an attack missing after a set, a serve before a reception, a set between a pass and an
  attack too far apart. A small numpy network reads the players' moves in that gap for who touched the ball and when;
  nothing is put under 0.5-0.6 of it.
- **Told twice** (`unseen.doubled`): of two sets or two attacks in a row the one that network does not see is dropped, and the second
  of two touches by the same running player.
- **Rallies cut in two** (`rallies.joined`): two windows under 1.5 s apart are one; no one serves that soon (1.9 s at least).
  Four over the seven matches.

**Result**, the seven matches run again (run `un4` against `abf`), each one's weights trained without it. The thresholds were set on
these same matches:

| | 29 Oct | 2 Nov | 12 Nov | 16 Nov | 3 Dec | 7 Dec | 10 Dec | All |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Before | 206 | 309 | 344 | 327 | 374 | 117 | 183 | 1,860 |
| After | 201 | 287 | 332 | 308 | 343 | 111 | 182 | 1,764 |

| | To add | To remove | Types | Players | Winners |
| --- | --- | --- | --- | --- | --- |
| Before | 739 | 341 | 276 | 437 | 67 |
| After | 627 | 335 | 289 | 455 | 58 |

Touch by touch, 118 more are found, 15 of them with a wrong type, and the players more to correct are on them: no touch found
before changed its player for another. Three changed a right type for a wrong one, each after two windows joined.
In these three the review keeps as the attack a contact with the
ball in flight, and as "net" the hit itself (seen on the frames): the run is right. Three attacks told twice on 3 Dec keep the other of the two.

The cost: 2.4 s on the longest match, nothing at "Apprendre" (the weights are shipped; `benchmarks/actions/unseen.py` trains them in 5 min).

Dropped on the way:

- **The toucher's network fed with where each player stands**: 6,136 right against 6,141.
- **A serve, set or attack already seen moved to that network's moment**: more right ones lost than gained.
- **That network's opinion added to the toucher's**: 1 to 3 more right of 3,280.
- **Other gaps** (an attack after a set followed by anything else, a set after a rally's last first touch, missing digs and passes):
  few, mostly wrong; the sequence does not tell them.

Trained again on 24 Dec, below: the training hid the wrong columns.

## The rally's winner from the next server up to 40 s after it (19 Dec), kept

**Problem**: when a rally's end and the next server disagree on its winner, the next server is the surer, but was believed only
within 25 s; the page already went to 40 s. **Fix**: 40 s in both, one constant (`points.NEXT_S`). **Result**, replayed on the
seven matches: winners right 932 -> 938 of 973, the score's drift 114 -> 104 points over 24 sets, at no cost; 43 -> 44 of 48 on the
labelled clips (`benchmarks/points/README.md`, "Since", with what it loses when many rallies are missed). The page shows the
same winners as before: only points.csv, and so this harness, change.

Measured the same day and dropped:

- **Serves placed late** (about 110 of 950, 0.12 to 1 s after the hit) moved to the server's hit: the hits found are right on
  the 24 looked at, but it gives 14 more serve speeds over the seven matches and 4 corrections fewer, and the
  review's answers are kept by exact frame: those on the moved serves would be lost at an update.
- **The gesture read several times** (flipped, closer, both, averaged), weights that never saw the match, four matches:
  4,233 right types of 4,503 -> 4,238 at best, for two to four times the model's time.
- **The gesture model's weights averaged along its training** (a moving average, at no cost), the seven matches in four folds:
  6,734 right types of 7,161 -> 6,738. The noise's size.
- **The types read as a sequence** (Viterbi over the model's scores, each type following another as in the other matches):
  4,233 -> 4,228 at its lightest weight, down to 4,155: the heads already read the types either side.
- **A false rally told by the short gap before it**: of some 55 rallies opening within 10 s of the one before, 11 are false
  (a ball thrown back), and their gaps and contacts look like the real ones'.

## The missed touches' network trained with the ball's own columns hidden (24 Dec), kept

**Problem**: `unseen.py`'s network is trained with the ball hidden on most touches, as it is where the network is asked. On 19 Dec
the columns hidden were one off (`unseen.BALL`): the player's distance to the ball stayed seen, the time left in the gap was hidden instead. **Fix**: the
right four, the shipped weights trained again. **Result**, the seven matches run again without the step (`base`), with the weights as
trained on 19 Dec (`old`) and as now (`new`): 7 corrections fewer, no match with more. A small gain; the step itself is worth 90.

| | 29 Oct | 2 Nov | 12 Nov | 16 Nov | 3 Dec | 7 Dec | 10 Dec | All |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Without the step (`base`) | 215 | 327 | 362 | 342 | 404 | 126 | 203 | 1,979 |
| Columns of 19 Dec (`old`) | 212 | 309 | 351 | 325 | 382 | 116 | 201 | 1,896 |
| Right columns (`new`) | 212 | 309 | 350 | 323 | 379 | 116 | 200 | 1,889 |

| | To add | To remove | Types | Players | Winners |
| --- | --- | --- | --- | --- | --- |
| `base` | 742 | 340 | 419 | 424 | 54 |
| `old` | 630 | 339 | 432 | 444 | 51 |
| `new` | 628 | 335 | 433 | 442 | 51 |

Every model reading a match was trained without it, the gesture's too; only the play model's `play.npz` is the match's own.
So the totals do not compare with 19 Dec's 1,764, whose gesture weights knew the matches (289 types to correct against 433).

## The order of who touched the ball fit on the types it is asked with (24 Dec), dropped

**Problem**: the order learns with the touches' final types (actions.csv, after the gesture model), while the pipeline ranks the
candidates before it, on the rules' types (gesture.json): they differ on 6 to 8% of the answered touches of the three matches that have the file.
**Tried**: the types of gesture.json by frame, the matches without it left out; then all seven, the four older ones' types from the
run `base`. **Result**, each match held out whole, right of 6,714, three trainings each:

| Fit on | Right |
| --- | --- |
| Final types, seven matches (today) | 6,140-6,141 |
| Final types, the three with the file | 6,128-6,133 |
| The types it is asked with, those three | 6,127-6,134 |
| The types it is asked with, seven matches | 6,140 |

Tested on the types it is asked with, seven matches give 6,140-6,143 either way. In corrections, the three matches' order on those types
against `new`: 1,889 -> 1,894 (players 442 -> 444, to remove 335 -> 337, types 433 -> 434). The types make no difference, four matches fewer lose about ten touches.

## A bad rally tapped again at half speed (24 Dec), not built

**Problem**: the rallies with six fixes or more take a third of the Match tab's time on the three December matches. **Tried**, on paper: the rally
played again at half speed, an action's letter pressed at each touch; the taps and the touches found paired in order (those paired keep their
frame and player, the rest are added or removed). Simulated on the seven matches (1,009 rallies, run `new`), the presses late, uneven and sometimes
wrong; the pause before a touch added, on the logs, comes 0.14 s after it at the median. The time by a fit of the 362 rallies logged: 13 s a
touch added, 11 s one removed, 5 s a type, 4 s a player.

| On the 208 rallies with 3 fixes or more (touches, types) | Added | Removed | Types | Players | Minutes saved a match |
| --- | --- | --- | --- | --- | --- |
| Today | 464 | 158 | 317 | 318 | |
| Tapped to 0.05 s | 31 | 3 | 72 | 421 | 2.2 |
| To 0.09 s | 101 | 47 | 124 | 413 | -1.6 |
| To 0.15 s | 229 | 128 | 198 | 408 | -8.6 |

**Result**: the pass costs what it saves (15 s of play take 30 s to tap), and the players, a third more to fix, still ask for a look at the rally.
At six fixes or more, 1.5 minutes at 0.09 s. Of about 140 minutes a match in the tab, not worth a second way to correct.
A rally with nothing to fix takes 12 s at the median, "Valider" to "Valider": 2 s before the serve, 4 s of play, 1 s after, 1.4 s to press.
Nothing to gain there.

## A set's sides swapped by balls hit before it (25 Dec)

**Problem**: teams alike change ends at a set's start by the rule; on the 10 Dec match, tracked anew without its answers, balls hit before the
teams had changed made a false rally there, then the tracks showed them changing ends: counted twice, sets 2 and 3 had their sides, and so 63
winners, wrong. **Fix**: a change seen within 8 rallies of a set start whose change was taken from the rule is that one
(`teams.SET_CHANGE_RALLIES`; a deciding set's own comes at 8 points). **Result**: 74 winners to correct -> 12; the seven matches' sides are the same as
before, with their set starts given or not.

The same day, a rally two seconds longer swapped the last set's: whether the teams look alike was asked of the few rallies before each break,
and three rallies (14 tracks) stood 68 apart, over the 60 of `KIT_GAP`, on a match whose other stretches stand 22 to 60. A whole match now
tells it once (`teams.look_alike`): 30 more winners and every player of the set right again, the seven matches' sides and the labelled clips' the same.

## The touches read from the video itself (25 Dec)

**Problem**: the touches to add cost the owner the most (628 of `new`'s 1,889 corrections, 22 s each), and most lie inside a rally found, where the ball's track
shows no contact. The gesture's model (VideoMAE, fine-tuned) only typed the contacts found, took 76 minutes of "Apprendre" and kept 5 to 7 GB of clips a match.

**Tried**, each match held out:

- A frozen video model instead of a fine-tuned one: V-JEPA 2 (ViT-L, `facebook/vjepa2-vitl-fpc16-256-ssv2`, MIT), small networks on what it sees of the
  same clips. Types right of 7,102: the fine-tuned one 6,705, the frozen one 6,731, both 6,762. So nothing big is left to train.
- **The same model watching all through the rallies** (`gesture.views`): 0.96 s round the ball every 0.24 s, 5,000 to 10,000 views a match. Small networks
  tell each 0.12 s what is there (a type, or no touch), and the heads read that with the rules' types, order, timing and flight, for the contacts and
  for the moments told a touch where there is none.

**In the pipeline** (the stage "gesture", `gesture.read`): a contact told no touch is left out, a touch told without a contact is added, a rally goes on to a touch
found within 1.5 s after its end (`gesture.LATE_S`), and the types come from the same heads. The seven matches run again, their weights held out
(`outputs/benchmarks/held-25dec`, runs `new` and `dense2`):

| | 29 Oct | 2 Nov | 12 Nov | 16 Nov | 3 Dec | 7 Dec | 10 Dec | All |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Before (`new`) | 212 | 309 | 350 | 323 | 379 | 116 | 200 | 1,889 |
| After (`dense2`) | 207 | 296 | 305 | 310 | 341 | 110 | 201 | 1,770 |

| | To add | To remove | Types | Players | Winners | At 22 s a touch added, 13 one removed, 5 the rest |
| --- | --- | --- | --- | --- | --- | --- |
| Before | 628 | 335 | 433 | 442 | 51 | |
| After | 443 | 308 | 454 | 521 | 44 | 9.4 min less a match |

Touches found: 7,291 -> 7,476 of 7,919, more on every match (235 missed before found, 50 found before missed). The types and players to correct grow with the touches found: a
touch found with the wrong player takes 5 s to put right, one to add 22.

| | Before | After |
| --- | --- | --- |
| "Apprendre", seven matches | 76 min | 4 min, and 4 min once for a match not watched yet |
| Kept on disk a match | 5-7 GB | 0.2 GB |
| The weights | 345 MB | 5 MB, over the video model as Meta gives it (1.5 GB, downloaded once) |
| The stage on a new match, on the 5080 | 3 min | 3-5 min |

**How sure is right**: a contact is left out and a touch added at even odds (`gesture.SURE`). On the runs, those told 0.5 to 0.6 no touch were real for
20 of 101 contacts and 21 of 87 touches not added; from 0.4 to 0.5, 62 of 100 and 44 of 68.

**Tried and dropped**:

- Views at 320 pixels, a view every 0.48 s (47 fewer types, 32 fewer touches), five networks for three, 20 epochs for 14: nothing, or worse.
- A second look at each contact, the view centred on it with its player's box: 46 types and 31 false touches more, about 1.5 min a match, for one view more a
  contact and a second set of networks. Not built, the next thing to try here.
- The block right after an attack (98 of the 443 left to add) from the same curves: 41 right for 28 false at best, 1 min a match.
- The unseen touches' network (`unseen.py`) fit again on the new stage's runs: 1,774 against 1,770, the shipped one stays.
- Only leaving out the contacts the old model saw as no touch (run `none50`): 1,793, but 47 more touches to add.
- The axes what is seen is kept on (`gesture_basis.npz`, 128 of 1,024): found on the views themselves (`benchmarks/actions/gesture_basis.py`, 88% kept) instead of
  the contacts' clips (82%), 24 more touches right.

## The names read again, with what tells this match's players apart (25 Dec), kept

**Problem**: 521 of the 1,770 corrections left put a touch's player right, and most of them are a name gone to the wrong player, not the wrong person picked: two
players cross and leave with each other's name. The look's model (OSNet) was trained on strangers in the street: what tells two teammates in one kit apart is a
faint part of what it sees.

**Fix** (`reread.py`, right after `identity.group`): the names given are taken as they are, and what tells *these* players apart is learned from
them (the directions a player's own pieces spread along count less). A piece that then looks clearly more like another player's changes hands, two who swapped
swap back whole. What the owner said never moves, nor does a player lose their last piece. No model to train or download, 3 to 6 s a match, on the processor.

**Result**, the seven matches run again (`reread` against `dense2`), nothing else changed:

| Players to correct | 29 Oct | 2 Nov | 12 Nov | 16 Nov | 3 Dec | 7 Dec | 10 Dec | All |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Before | 54 | 83 | 87 | 79 | 132 | 42 | 44 | 521 |
| After | 38 | 68 | 73 | 55 | 114 | 36 | 42 | 426 |

- The two clips labelled by hand, which it was not made on: IDF1 0.888 -> 0.902 and 0.794 -> 0.812. The first match's answers held out: 437 -> 451 of 567 kept.
- The names from one apply to the next: the first one after it moves 1% of the played time (0.4% before), the ones after 0.1% (0). No card loses
  its time: the most one lost is 128 s of 2,895.
- How near is near (`MARGIN`, `LOSS`) was set on two matches, the five others gain as much; settings around them gave 79 to 98 fewer.

## The whole rally read at once (25 Dec), kept

**Problem**: the networks reading the video tell each moment alone, from the second round it, and the heads read each contact with only the rules' types of the
two beside it. 454 types and 308 false touches were left to correct.

**Fix** (`gesture.readers`, between the two): small networks read what is told at every moment of a rally at once, with the contacts there, and tell
each moment again knowing what comes before and after it, 3.6 s either way. The heads then read both, for the contact and the two either side of it. Trained with the rest by
"Apprendre", 16 s more on the 5080 for seven matches (24 networks at once); nothing more to watch or download. The weights of before still serve, without them.

**Result**, the seven matches run again with weights that never saw them (`outputs/benchmarks/held-25dec2/gestures`, run `whole` against `reread`):

| | 29 Oct | 2 Nov | 12 Nov | 16 Nov | 3 Dec | 7 Dec | 10 Dec | All |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Before (`reread`) | 191 | 281 | 291 | 286 | 323 | 104 | 199 | 1,675 |
| After (`whole`) | 189 | 262 | 275 | 270 | 296 | 96 | 174 | 1,562 |

| | To add | To remove | Types | Players | Winners |
| --- | --- | --- | --- | --- | --- |
| Before | 443 | 308 | 454 | 426 | 44 |
| After | 477 | 251 | 366 | 422 | 46 |

At the training's own check, 774 right touches over the rules for 626 before, more on each match. At even odds 34 more real touches were told no touch, though: a contact is
now dropped from 0.6 of "none" on (`gesture.SURE`), run `final`, with the servers of the section below. On the stage alone the owner's time is the same from 0.5 to 0.6.

| | 29 Oct | 2 Nov | 12 Nov | 16 Nov | 3 Dec | 7 Dec | 10 Dec | All |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Before (`reread`) | 191 | 281 | 291 | 286 | 323 | 104 | 199 | 1,675 |
| Both (`final`) | 188 | 261 | 277 | 275 | 296 | 101 | 174 | 1,572 |

| | To add | To remove | Types | Players | Winners | Real touches found | Owner's minutes a match |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Before | 443 | 308 | 454 | 426 | 44 | 7,476 of 7,919 | 43.7 |
| Both | 433 | 304 | 379 | 410 | 46 | 7,486 of 7,919 | 42.0 |

**Tried and dropped**:

- A recurrent network (GRU) in their place: the same (37.3 min a match on the stage alone against 36.9), and one network at a time. The two contacts either side given to the heads
  without the readers: half the gain.
- **The block right after an attack**, told apart by a linear reading of what the video model saw then: 54 found for 56 made up. Watched again frame by frame round
  each contact (0.32 s, 1.5 to 2.5 min more of video a match): 49 for 44. As many made up as found: not built.
- That same frame-by-frame look given to the heads for every contact: 29 fewer corrections of 1,098 on the stage alone, 0.8 min a match, for a second reading of the video.
- More heads (8, 24 for 5): nothing.

## A serve whose server the camera did not hold (25 Dec), kept

**Problem**: a server standing out of the picture left the serve to the player nearest the ball, a teammate on the court: wrong 29 times of 33.

**Fix** (`servers.py`): someone over a metre inside the end line, the ball out of reach, is not the server. The serve then goes, without a track nor a place on the
court, to the one whose turn it is: the likeliest order of six over the team's other serves of the set, a turn missed or told twice allowed.

**Result**: 39 such serves on the seven matches, 27 players put right and 3 made wrong (run `servers` against `whole`: 422 -> 398). The order used on the servers who are seen as well: 32 put right for 26 made
wrong, not built.

## The touches added after a rally's end (26 Dec), kept

**Problem**: two in three touches the video alone shows after a rally's end are none (41 of 64), and the harness did not count them: it read each rally up to its end.
Counted, as touches to remove, `final` has 1,634 corrections, not 1,572.

**Fix**: such a touch is left out from 0.5 of "none" on (`gesture.LATE_SURE`), 0.6 inside the rally.

**Result** (run `late26` against `final`, the reference from now on): 1,634 -> 1,611, 366 -> 344 to remove, 433 -> 434 to add, 7,485 real touches found for 7,486; 44.0 -> 43.3 min of
the owner's time a match.
