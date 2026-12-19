# Where the project stands

The pipeline's weak spots and what is left to do, most useful first.

- Weak spots: touches and rally ends. On the first match: touches found 890 of 955, 881 of 926 real, types 799 of 890, named players 678 of 769,
  checked winners 117 of 128; the second, 1073 of 1199, 1065 of 1136, 956 of 1073, 832 of 932, 127 of 145 (7 Nov, `pipeline.md`). Rallies on its two labelled 10 minutes (`benchmarks/rallies`): pipeline F1 ±1 s 0.90 on the span the `served` fixes were
  tuned on, 0.58 on the other; the school match's held-out clip 0.86. How a rally ends (in, out, fault) is the least reliable measure.
  Attribution is right 76-87% of the time on the labelled clips (held out on the first match's answers, the learned order 622 of 691, the rule 603): its
  doubts, a player twice in a row and spot checks are asked in the review as "Qui a touché le ballon ?"; `benchmarks/attribution/answers.py` scores the
  picks. Identity IDF1 0.81-0.89. Relances (free balls) rest on the 7 reviewed matches' (512) and the learned gesture. The ball often leaves the frame (high serves and sets): the false touches
  that makes are dropped (`attribution.FAR`) and no net crossing is lost (`contacts.MAX_GAP`); carrying the flight across waits for a match where it shows.
- Rally ends now carry on through contacts (`rallies.carried_on`); most touches still added by hand have no contact: the ball is unseen near the floor.
- Attack jumps (`jumps.py`, 7 Nov): takeoff, landing, the hit and the run-up from the attacker's pose; on 40 labelled attacks
  takeoff within 2 frames for 22 of 24 jumps measured, landing 21, timing within 60 ms 22 (`benchmarks/jumps`). About two thirds
  of attacks get one (a foot hidden loses the rest). It feeds "Le saut d'attaque" in the coach's corner, the "Détente" of "Mon match", the trophy "Le Ressort" and the 3D figures' jumps.
- `docs/history.md`: what was tried, kept and left from 1 to 11 Nov, with the numbers, and what was done until 22 Nov ("Done,
  5-22 Nov", the numbered items other notes cite); `corrections_log.md`: fewer corrections since 11 Nov.

## Open

0. Easier for anyone (agreed 25 Nov): the plan, its order and where it stands are in [easier.md](easier.md). Step 8's
   PC checks were done on 28 Nov (two Windows bugs fixed, `start.ps1` switched on). The fresh-account
   tests were dropped (the owner, 6 Dec). Step 9 waits on Netlify's client id.
0b. Sharing on social networks (16 Dec): no video (blurred, they looked dirty); a picture per match and an endpoint for
   the owner's AI (done 17 Dec, the Site tab's "Données pour IA et applis"); the picture in the review's "..." menu ("Image du match", downloadable). The plan,
   its order and where it stands are in [social.md](social.md).
1. The camera's shutter, settled (18 Dec, in [recording.md](recording.md)): 1/250 to 1/320 at the lowest ISO that exposes
   it. The 3 Dec match at 1/500 ISO 6400 kept about half the fine detail of the others, the camera's grain cleanup making it
   waxy. The two matches since are as good as the first ones; the 10 Dec one, about 1/320 to 1/400, has the ball nearly as sharp as
   1/500 with most of the detail kept (exposure read from the ball's blur, 1/200 measured 0.42 of a frame and 1/500 0.13):

   | | 29 Oct | 2 Nov | 12 Nov | 16 Nov | 3 Dec | 7 Dec | 10 Dec |
   | --- | --- | --- | --- | --- | --- | --- | --- |
   | Ball found, rally frames | 72.6% | 74.7% | 68.9% | 71.5% | 62.5% | 69.5% | 73.6% |
   | Ball's blur, of a frame | | | 0.42 | 0.42 | 0.13 | 0.38 | 0.16 |
   | Detail (Laplacian variance) | | | 52-55 | 52-55 | 25 | 56 | 43 |

   From the next import on, the camera's own metadata is kept (`recording/`). On 2 Nov the camera stood behind the end line,
   not on the sideline as the guide says (the attacker about 115 px tall at the far net).
2. Fewer corrections: 1,764 on the seven matches (19 Dec), 2,075 on 17 Dec: the toucher read from the whole pose, each team's
   six, a toucher for the touches the gesture makes, the touches the ball's track misses or tells twice (`unseen.py`). Left: touches
   to add 627, players 455, to remove 335, types (289 with weights that know these matches, 400 with held-out ones), winners 58 (six fewer since, the next server believed up to 40 s).
   Tried on 18 Dec and dropped: a model watching the court for the touches, a network dropping the false ones, the types' heads fed more, the rotation, the toucher's video model (its
   training too dear, the owner). [corrections_log.md](corrections_log.md) "Next (29 Nov)" is the hand-over, its last sections the newest. The
   ball unseen around touches and how rallies end are not pursued (22 Nov): only a new idea with a credible gain
   brings them back.
2b. The owner's time correcting a match, the goal half of it (29 Nov): the 3 Dec match took 5 h 17, two thirds in rallies with
   three corrections or more, added touches the costliest fix; a snap of added touches to the ball's flight was tried and
   not kept ([corrections_log.md](corrections_log.md), "The fifth match's review time"). The 7 Dec match's log (9 Dec): missed
   rallies added from 1.5 s of play, N between two rallies starts one, the Match tab opens where it was left ("The sixth
   match's review time"). The going back in the video (18 Dec): mostly the missed touches added, half of it frame by frame;
   the steps back 4x quicker from the next import, and corrections no longer refused after a restart ("Why the video goes
   back"). After each review, run
   `uv run python benchmarks/review_time/summary.py MATCH` and `outputs/app.log`'s "page error" lines.
4. The play model on someone else's footage: the owner's weights are worse on the one other match and never leave the
   owner's machines; a newcomer's first model is trained on their first checked match alone, and on ours one match gains
   on the next every time, near a model trained on three (28 Nov, `benchmarks/rallies/README.md`). Footage under 1440 rows
   (a 1080p camera) never gets the play model nor the learned order (`playing.wanted`, `ranker.MIN_HEIGHT`): left so
   (the owner, 28 Nov).
4b. The next "Apprendre" cuts again the play frames and gesture clips of the four first matches, their videos re-encoded on 4 Dec
   (78 GB in `outputs/cache/`, stamped by the videos' size and time): about 1-2 h on the 5080, its bar counting the clips.
4c. The trainings are told from the weights in place on a match none saw, the ones of before back when they lose
   (12 Dec, docs/review.md "Applying and learning"): tried on the Mac whole for the learned order only, the play and gesture
   ones cut short; what to look at after the next "Apprendre" on the PC: [corrections_log.md](corrections_log.md),
   "To do on the PC (hand-over, 12 Dec)".
5. Ideas, not planned: the blockers' jumps on the page (measured, `benchmarks/jumps/ground_truth/blocks.csv`); in the 3D
   looks, the shoes' colour, leggings, long sleeves, glasses (the parsing model's unused classes); the limits of the 3D ball
   and TV mode (history, "The page").

Dropped by the owner (22 Nov), not to be proposed again: a job queue the machines pull from, logins and the review on the
VPS, other people's matches (a club sends a video, the owner processes it); a fine-tuned ball model in any variant; the
phone checks left and the hosted video copies' leftovers. Dropped on 28 Nov: the play model and learned order for 1080p footage.

The audit of 21 Nov (`plans/`) was removed on 6 Dec, done or superseded; it is in the git history.

`data/benchmarks/` holds the benchmark clips, `outputs/benchmarks/` their outputs.
