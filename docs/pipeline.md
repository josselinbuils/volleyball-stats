# Pipeline

How a video becomes statistics, step by step. Each step is scored against hand labels in
[`benchmarks/`](../benchmarks) and against the review's checked rallies (`benchmarks/corrections`).

- [Steps](#steps)
- [Status](#status)
- [Prior art](#prior-art)

## Steps

| Step | What it does | Starting point |
| --- | --- | --- |
| 1. Rallies | Find when the ball is in play, drop dead time | Ball-track runs closed by the referee's whistle; where its weights are (`outputs/learned/play/`, trained on the reviewed matches), a play / no-play clip model moves the ends and starts and keeps a rally going after a bounce played on ([benchmark](../benchmarks/rallies/README.md)) |
| 2. Court | Map pixels to court coordinates | Lens undistortion + homography: clicks once per court, snapped to the painted lines within a few pixels, the attack lines where the gym painted them (Bègles: 3.1 m); known courts recognised automatically when the stand moves a little ([benchmark](../benchmarks/court/README.md)) |
| 3. Ball | Track the ball, detect contacts and net crossings | WASB, pretrained ([benchmark](../benchmarks/ball/README.md)); contacts from velocity changes with gravity removed ([benchmark](../benchmarks/contacts/README.md)) |
| 4. Actions | Classify each contact: serve, reception, set, attack, block, dig | Rules: contact order per side of the net + floor position; where its weights are (`outputs/learned/gesture/`, small networks trained on the reviewed matches), V-JEPA 2 watches round the ball all through the rallies, and what it sees, read over the whole rally at once with the rules' types, tells each contact's type, those that are no touch and the touches the ball's track shows no contact for; then a set sent over the net within 1 s is an attack or a relance; last, the attacks, serves and sets the ball's track misses are found from the players' moves, those told twice dropped ([benchmark](../benchmarks/actions/README.md)) |
| 5. Players | Detect and track players, tell the teams apart, attribute each contact | YOLO11m + BoT-SORT + an offline pass joining and filtering tracks ([benchmark](../benchmarks/players/README.md)); teams from the side of the net, followed from rally to rally by the tracks crossing each break and, after a long break, by the players' looks (by the rules when both teams wear the same kit), so kits may differ within a team; sets from the changes of ends ([benchmark](../benchmarks/teams/README.md)); toucher = nearest box on the contact's side, an arm above for serves, attacks and blocks, then on the camera's 4K footage a learned order (a small network) reading each candidate's whole pose round the ball, the ball's speed, 3D place and width in the picture, and the candidate's own moves, which tells two players in line with the camera apart ([benchmark](../benchmarks/attribution/README.md)) |
| 6. Identity | Merge tracklets into one identity per player for the match | Tracks cut at crowd episodes, OSNet re-ID embeddings whitened per team, a time-ordered assignment under cannot-links (seen together, too far to run); the names then read again with what tells these players apart, two who crossed and swapped put back (`reread`); a serve whose server the camera did not hold goes to the one whose turn it is (`servers`); a piece given to someone outside their team's six of the moment takes the one missing (`identity.line_up`), but one the user named; jersey numbers read on 4K footage as constraints; dimensions weighted by how well they tell apart the players the review confirms ([benchmark](../benchmarks/identity/README.md)) |
| 7. Naming | Name each identity once, names proposed across matches | The review page's "Noms" tab; a roster of re-ID embeddings per named player |
| 8. Stats | Per-player counts and outcomes, reception ratings, balls dropped between two players, strengths and things to work on | The page's "Statistiques" table: each touch's outcome from the next contact (the ball landing in, out or in the net); an ace counts against the receiver nearest to where it lands; a reception's rating from where the next touch is played; the players' positions where an untouched ball lands; a player's rates compared with the rest of their team's; each attack's jump from the attacker's pose (takeoff, landing, run-up: [benchmark](../benchmarks/jumps/README.md)) |

`players.csv` (the player boxes, 2-3 M rows a match) and `ball.csv` are read as numpy columns through `tables`, cached
beside them in `players.npz` (~110 MB) and `ball.npz` (a few MB), never backed up nor synced, made again once their file
changes: identity, the questions, the page and the timeouts take players.csv in 0.1-2 s instead of 1-12 s of parsing each
(18 Nov, the four matches: an apply 54.9 -> 44.6 s, the two hosted pages 22.2 -> 16.6 s, the same outputs to the bit).
Identity then compares each frame's boxes at once (`covers`), places the segments by team from the sides' bounds found
once (`teams.side_bounds`), finds the questions' segments by index (`Refs`) and the previous numbers by track (`Previous`):
24.5-35.3 -> 11.0-16.4 s a match, its memory unchanged (3.1 GB), the same outputs to the bit (18 Nov). It then works on
those columns all through (`identity.Boxes`) instead of an object per row: 9.9-14.0 -> 3.2-6.2 s on the 7 matches; with the
page's players' motion and its poster (kept while its frame stays) an apply of the 10 Dec match goes from 18.5 to 10.8 s,
the same outputs to the bit (18 Dec). `embeddings.npz` is written uncompressed and keeps the pieces an answer cut: one
taken back needs no new pass over the video (9.5 s).

## Status

Seven real matches filmed in 4K at 50 fps, processed and reviewed (October to December 2026), each scored by weights
trained without it. On 25 Dec: 1,572 corrections left (188, 261, 277, 275, 296, 101 and 174 a match), 7,486 of 7,919 touches found, the right name on
6,366 of the 6,776 a named player made, the right winner on 944 of 990 rallies. In detail, on older code (7 Nov for the first two, 20 Nov for the
fourth):

| Measure | First match (129 rallies) | Second match (150 rallies) | Fourth match (181 rallies) |
| --- | --- | --- | --- |
| Touches found | 890 of 955 (93%) | 1,073 of 1,199 (89%) | 1,280 of 1,414 (91%) |
| Touches found that are real | 881 of 926 (95%) | 1,065 of 1,136 (94%) | 1,250 of 1,298 (96%) |
| Touch types right | 799 of 890 (90%) | 956 of 1,073 (89%) | 1,140 of 1,280 (89%) |
| Touches given to the right named player | 678 of 769 (88%) | 832 of 932 (89%) | 1,051 of 1,152 (91%) |
| Rally winners right | 117 of 128 (91%) | 127 of 145 (88%) | 169 of 179 (94%) |

The third match (165 rallies), scored the same way on the code of 15 Nov: 482 corrections, 2.92 a rally (2.39 on the
fourth). The corrections left to the owner, match by match: [corrections_log.md](corrections_log.md).

The weak spots are rally ends and how a rally ends (in, out, fault), and the ball when it leaves the
frame or stays unseen near the floor. Most rules were tuned on the first match. For reference, a fixed-camera semi-automatic system reached 77% agreement
with human scouting ([UFP thesis, 2026](https://bdigital.ufp.pt/bitstreams/9e2cbd9e-89d4-4191-a1bc-7a0533e97f9f/download)).

What is next, with the numbers: [state.md](state.md) and [corrections_log.md](corrections_log.md); what was done,
[history.md](history.md).
Ideas for later: attack efficiency, and a second camera on the opposite sideline if the far side proves
unreliable.

## Prior art

- [shukkkur/VolleyVision](https://github.com/shukkkur/VolleyVision) (AGPL-3.0): ball tracking,
  court detection, action recognition.
- [Shaamallow/VolleyVision](https://github.com/Shaamallow/VolleyVision): ball tracking, YOLOv8
  action model.
- [masouduut94/volleyball_analytics](https://github.com/masouduut94/volleyball_analytics)
  (GPL-2.0, models MIT): ball and action detection, a play / no-play clip classifier.
- [haotianxia/VolleyStats](https://github.com/haotianxia/VolleyStats) (no licence): stats on top of
  [tprlab/vball](https://github.com/tprlab/vball) (Apache 2.0).
- [SFU Volleyball dataset](https://github.com/mostafa-saad/deep-activity-rec): annotated frames
  with player actions.
- [DL-Volleyball-Analysis](https://github.com/DL-Volleyball-Analysis/volleyball-analysis) (MIT):
  the same goal, with per-stage numbers.
- Commercial: Balltime / Hudl Assist.

Scientific literature per pipeline step, with recommendations: [literature.md](literature.md).
