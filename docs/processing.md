# Processing a match

Every command and option, from the camera's card to the hosted page. The app (`uv run stats`, `app.py`)
does each step from the browser: the list of the matches imports one ("Importer un match"), finds its court or has it
clicked once per gym, shows the sides and the court's lines to check, runs the pipeline, then opens the review. The
short path is in the [README's getting started](../README.md#getting-started).

1. [Import a match](#import-a-match)
2. [Map the court](#1-map-the-court)
3. [Run the pipeline](#2-run-the-pipeline)
4. [Review and name the players](#3-review-and-name-the-players)
5. [Build the match page](#4-build-the-match-page)
6. [Host the matches](#5-host-the-matches)

## Import a match

```bash
uv run python -m volleyball_stats.import_match /Volumes/SD_CARD --teams "NAME_1[:COLOUR],NAME_2[:COLOUR]" [--from TIME] [--to TIME] [--date DATE] [--recording N] [--net M]
```

The source is the card, a folder of chapters, or one or more videos; `--recording` picks one when the card holds several,
`--net` gives the net's height in metres (2.43 men, 2.24 women).

It joins the camera's chapters, cut at the times given in the joined video, into
`data/matches/MATCH/MATCH.mp4`, where `MATCH` is the name of the match's hosted page (date and teams), and starts
`outputs/matches/MATCH/` with `teams.json`. The first team is the one on the left at the first rally: check
`outputs/matches/MATCH/start.jpg`. The card is only read. All its files say of themselves is kept in
`outputs/matches/MATCH/recording/` (since 17 Dec; the joined video keeps only its video and sound): `metadata.json` with,
for each chapter, its name, size and date, ffprobe's every field and tag, and the camera's own MP4 boxes (`udta`, `meta`,
`uuid`, base64), beside its data streams gzipped (a camera's per-frame metadata, its timecode). For later questions, such
as the shutter and ISO a match was filmed with, never read from the video again. About a second for an hour's card.

On an NVIDIA GPU a video above 40 Mb/s (the camera's 4K is 95) is re-encoded in HEVC at the same size, frames and
timestamps (`decode.compact`): about 6x smaller, 2.6x quicker than the match lasts on an RTX 5080, the analysis as good (4
Dec, 4 matches against their review: 355 of 399 touches found against 357). It has a keyframe every 25 frames (100 before 18
Dec), so that the review steps back 4x quicker, for a file 22% bigger. Elsewhere it is copied as it is (a Mac: see
[easier.md](easier.md#8-installers)).

The joined video starts on its first frame, its sound moved with it (`import_match.start_at_zero`, 24 Dec): the app counts a
time from a frame's number, and NVIDIA's encoder left 60 ms before that frame, so that the review showed each touch 3
frames early. The matches of 3, 7 and 10 Dec keep that gap: the 361 touches added by hand there were placed with it, and
the copies online were cut with it.

In the app, the import plays the recording (`RecordingPlayer`: the camera's own files, chapter after chapter; a browser
that cannot decode HEVC gets the pictures of a slider, `import_match.frame_at` through `/app/preview`) and sets the start and
the end where it stands ("Début ici", "Fin ici"); a time typed moves it there.

Change a team's name in the review and the match follows: its folders, video and backups take the new name, and the next upload moves
its hosted page, with a redirect from the old address. `uv run python -m volleyball_stats.rename outputs/matches/MATCH [NEW_NAME]` does the same without the review.

## 1. Map the court

```bash
uv run python -m volleyball_stats.court click VIDEO          # once per court: a click on each landmark
uv run python -m volleyball_stats.court fit outputs/court/VIDEO_clicks.json VIDEO --court NAME [--lens src/volleyball_stats/lenses/dji_osmoaction3_3840x2160_50.json]
uv run python -m volleyball_stats.court auto VIDEO [--gym NAME]   # next matches on a known court (only NAME's views)
uv run python -m volleyball_stats.court grid VIDEO [--frame N] [--crop X,Y,W,H] [--scale N]   # a frame with a labelled pixel grid
```

- **First match on a court:** `click`, then `fit`. It writes `outputs/courts/NAME/VIDEO.json`, a view of that gym
  (`NAME` as typed, lower case ASCII: `court.gym_name`; the name as typed, its case and accents, in `NAME/.name.json`,
  `court.shown`), its lines drawn beside it (`VIDEO.jpg`, the app's picture of the gym): a camera placed elsewhere in
  the same gym adds another, under the same name.
- **Next matches on that court:** `auto` recognises it, even when the stand moved a little; with the camera elsewhere
  in the gym (the court up to ~120 px from a view at 720p, its perspective changed), it searches the camera's turn
  (`court.camera_moved`) and writes `outputs/court/VIDEO_gym.json` (`new`: the app adds the court as the gym's view
  once its analysis starts, `app.keep_view`). `--gym` looks only in that gym's views, with a lower bar (the owner
  said it was filmed there: the app's "Chercher ici"). It writes `outputs/court/VIDEO.json`.
- **Gyms:** the app's "Gymnases" (and the court dialog) renames, merges (renamed to a name taken) or deletes them
  (`court.rename`, `court.forget`). A view moved or deleted leaves `{"moved": GYM}` (null: deleted) at its old path, as
  the backups and the other machine keep every file: the newer note replaces their copy. A rename to the same folder
  ("dorat" to "Dorat") changes only `.name.json`.

Either file is the `--court` of the next steps. `fit --out` and `auto --out` write elsewhere; `auto --background` saves the median
frame, which `fit --background` reads instead of the video again (the app does so when no court matches).

## 2. Run the pipeline

```bash
uv run python -m volleyball_stats.match VIDEO --court outputs/court/VIDEO.json|--net-x X [--force] [--anyway] [--no-page] [--players [--teams "NAME_1[:COLOUR],NAME_2[:COLOUR]"] [--date YYYY-MM-DD] [--title TITLE] [--sets M:SS,...] [--scores 25-21,...] [--squad N[,N]]]
```

`--net-x` gives the net's position in frame pixels instead of a calibration (no floor contacts). `--force` tracks again
even if tracks exist, `--anyway` even at a low priority or on a busy machine, `--no-page` leaves the review's page to the
review. `match` writes to `outputs/matches/VIDEO/`:

- the ball track, rallies, typed contacts, net crossings and a report;
- the actions CSV: each contact with its type and side of the net.

`--players` adds the players, from the same reading of the video as the ball:

- **Teams:** each contact gets the team on its side (actions CSV `team`), each rally the team on the
  left and its set (rallies CSV `left`, `set`). The report counts per team and per set instead of
  per side.
- **Identities:** each player gets one identity for the whole match, numbered 1, 2, ... per team
  (`identities.csv`, actions CSV `identity`; see the
  [identity benchmark](../benchmarks/identity/README.md)).
- **Score:** each rally's winner and the running score of its set (`points.csv`; see the
  [points benchmark](../benchmarks/points/README.md)).
- **Attack jumps:** the attackers' poses around each attack (`jumps.json`), from which the page's build measures each
  jump ([jumps benchmark](../benchmarks/jumps/README.md)); its build poses only the touches the review moves.
- `--squad` gives the number of players of each team when known (team 1 first): the identities to
  find.

### Teams, date, title, sets and scores

Team 1 is the team on the left of the camera at the first rally. Teams keep their names when they
change ends, at a set break or a timeout. Kits may differ within a team: a player's team is their
side of the net. Two teams in the same kit (two teams of one club) are taken to change ends at every
set break, as the rules say, and only then: a break of 90 s or more leaving sets of 30 rallies or more (a timeout
of the same length leaves smaller ones).

`outputs/matches/VIDEO/teams.json` holds:

| Field | Value | Default (`null`) |
| --- | --- | --- |
| Names | Team names | "Team 1" / "Équipe 1" |
| `colour` | Team colours | The detected `jersey` colour |
| Date | `"yyyy-mm-dd"` | The video's recording date |
| Title | The match's title | "Match NAME_1 vs NAME_2", translated on the page |
| Set starts | `"m:ss"`, the first set 1's: the rallies before it (the warm-up) are left out | The detected set starts, the first `"0:00"` |
| Final scores | `"25-21"`, team 1 first | Unknown |
| `end` | `"m:ss"`, the end of the match ("Fin du match", the "..." menu of the review's Match tab): what follows is left out | The end of the video |
| `net` | The net's height in metres (2.43 men, 2.24 women), asked at the import | The lowest net's (`web.LOWEST_NET_M`) |

The first run writes it, from the first source available:

1. **The flags:**
   - `--teams` for the names and colours: the first name is the team on the left at the first rally;
     a colour is `#rrggbb` or a name such as `white`, `navy`, `rouge`, `marine`;
   - `--date`, `--title`, `--sets` and `--scores`.
2. **Questions on a terminal:** it opens an image of a few players of each team and asks for their
   names and colours, then the date (dd/mm/yyyy or yyyy-mm-dd), the title, each set's start and its
   final score. Enter keeps the default.
3. **The defaults.**

Later runs reuse the file. To fix something, either:

- edit the file: a name, a colour, the date, the title, a set start or a score (a set start also from the review's
  Match tab, "Nouveau set à …" or "Retirer le début du set N", which runs the pipeline again);
- or pass the flags again (`--title ""` goes back to the default title).

A new set starts when the teams change ends after a set break (see the
[teams benchmark](../benchmarks/teams/README.md)). Teams that keep their ends between sets get no new
set: give the set starts with `--sets` or at the prompt. The final scores show on the page once a set is
over, and the report gives the estimated score's drift from them.

## 3. Review and name the players

```bash
uv run python -m volleyball_stats.review_server          # opens on the list of the matches
uv run python -m volleyball_stats.review_server outputs/matches/VIDEO   # opens on this match
```

The list shows the matches `match --players` has run on (`outputs/matches/VIDEO/source.json` holds their video and court), one still
being processed greyed out; "Changer de match" goes back to it from a review. Choosing another match opens it in the same server
(`review_server.Server.open`), refused while an apply runs. `--video`, `--court`, `--squad` and `--roster` override what is saved; the match is also given by its name.
`--outputs` is where the list looks, `--theme` the pages' club, `--port` the server's, `--no-browser` opens no page,
`--with-window` stops it once the app's last window closes, `--with-app` once the Mac app that started it quits.

The review opens, on this machine only unless "Réseau local" is on, on the first of "Noms" (below), "Questions" and "Match"
with something left ("Noms" when none has). "Questions" asks about what the pipeline is least sure of, most at stake first. Each question shows the player outlined on a looping video, zoomed on them ("Voir toute
l'image" for the whole frame), and pictures of the players they could be, with the names already given.

| Question | Answers (the keys 1, 2, 3… pick them in order) |
| --- | --- |
| Who the outlined player is (a name typed in the field) | not a player, the person changes here, don't know |
| Two numbers never on court together | the same person, two people, don't know |
| Who touched the ball (or a name typed in the field: any player of both teams) | the player proposed, nobody touches it in the frame, not play, don't know |
| A stretch with no touch found | a rally, not play, don't know |

- **Answers** are saved at once to `identity_answers.json` and hold as hard constraints. Undoing one
  not applied yet is instant.
- **"Tapez son nom"** answers a question with any player of either team: type part of a
  name, Enter picks the one left. **"La personne change ici"**, the clip paused when the outlined
  person changes, cuts the piece of track there into two players.
- Only doubts with 20 s or more at stake are asked (a touch counting as 10 s): the questions end.
- **A warning** shows the players holding two names after an apply, with the answers joining them:
  a filmstrip of each piece (two people: cut between them; one: forget the answer whose name does not
  match), and every answer pinned on those names, each correctable. An answer that would join two
  named players asks first.
- **"Plus d'images de …"** on a card shows the 24 pieces looking most like the player (same team,
  never on court at the same time as their card's pictures): click those showing someone else and
  confirm, the rest are them.
- **The keyboard** in "Noms": ↑ ↓ between cards, ← → between pictures, Space marks a picture (type the
  name, Enter), N names the player.
- **The shortcuts** of each tab are listed by its keyboard button, where a letter can be changed and the letters and digits
  turned off.
- **Jersey numbers** (footage of 1440p or more) join the pieces read with one number and part two
  numbers: a step of `match`, about an hour on 4K, writes `jerseys.csv`, kept for the next runs and
  read by every apply. "Noms" fills the number read and suggests first the roster's player wearing
  it; a card without one takes what its pictures read (`jersey_pictures.json`).
- **Names proposed**: each unnamed card shows one ("Proposé", `review_answers.propose`), each roster player on one card: the
  one wearing the number read, then the most alike left (not one who last wore another number than the one read, often
  a jersey changed hands, nor a roster's "Joueur N"), else "Joueur N" from the number read; a team the roster knows by no
  name (opponents never named) gets "Joueur" and its card's number (the owner typed them on every card, 9 Dec). After an
  apply, a team's roster players on none of its cards then (`present_names.json`, `review_answers.note_present`, each
  apply's names added to those before) did not come: never proposed again, still suggested and listed (the owner's rule,
  9 Dec: 8 absent players' proposals were cleared by hand on Gradignan, 2 of them after an apply). A proposal counts as a name: the next apply gives
  those the page still shows unchanged (none written by opening the tab; the owner's call, 9 Dec: "Valider" on each card
  was forgotten), two cards showing one name joined as if typed. A name removed from a card (cleared, given or only proposed, or every picture of the card
  marked as someone else) is absent from the match (`absent_names.json`, `review_answers.name_absent`): never proposed nor
  suggested in it again, until typed on a card (a card of others' pieces otherwise took the same absent player again
  and again, 17 Nov). Each match left out of the roster (`benchmarks/identity/names.py`): 40 of 53 cards right
  (15/18, 11/16, 14/19), 5 wrong, 3 "Joueur N" to rename, 5 none, against 23 with the first suggestion right before.
  Each team's numbers are its own. RapidOCR reads the torsos; a piece keeps a number read
  twice and never contradicted, and a number seen on two pieces at once (two people wear it) joins
  nobody.
  A piece your answers give another number's player follows the answer alone.
- **The score board** the scorer flips near the camera is read before each serve (RapidOCR, a step of
  `match`, `scoreboard.csv`, kept for the next runs): the review reports the rally after which the
  running score parts from it ("Score après l'échange différent du tableau", `review_questions.board_off`).
- **Apply** shows its steps on a progress bar; pictures are cut ahead and kept in
  `outputs/matches/VIDEO/crops/`.
- **Apply** comes back without waiting for the players' pictures and the jersey numbers they read:
  they follow in the background, each kept (`photo_moments/`, `jersey_pictures.json`) under a stamp of
  the video, the code and the locked dependencies, so a change of any of them makes them again.
- **A picture showing someone else**, in a question or in "Noms": click it, then say who it is if you
  know, or that it is not a player. On "Apply", that piece of track becomes that player (or someone
  else, or no one) and leaves the other pictures' player. A player whose pictures are all marked is
  shown "Retiré" at once (the card's name and photo gone, out of the names to give; a picture clicked again brings it back) and
  no longer offered, and players with the same name are offered once. A name or a choice pinned on
  a picture marked as someone else moves to the player's first picture left.
- **"Apply"** (or "undo") reruns the identity step and rebuilds the match page in seconds, keeping
  the other numbers.
- **The identity step also reruns alone:**
  `uv run python -m volleyball_stats.identity outputs/matches/VIDEO --video VIDEO [--squad N[,N]]`.

The **"Noms" tab** names the players: pictures of each one, a name and an optional jersey number,
which the page then shows instead of the match number.

- Names are saved at once to `player_names.json` and apply like answers: one name is one player, two
  names two, so naming two numbers alike joins them.
- A named card stays whole through an apply: its pieces keep the name unless an answer names them or the player would
  be in two places at once; a piece reading a named player's jersey number joins them, one reading another named
  player's number leaves the card (`identity.kept_cards`). A card's picture stays on the player it shows until the new
  ones come (`pictures.kept_photos`, `photo_shown.json`), marked as being updated meanwhile; each apply is counted in the app's log.
- Applying also updates the roster (`--roster`, `outputs/roster.json` by default, outside the
  repository since it names people): each named player's appearance over their last 5 matches. Its players follow a team's name
  however it changes. The app's "Équipes" tab edits it ([review.md](review.md)).
- "Noms" offers both teams' names: one of the other team moves the card there on "Apply".
- The next matches suggest names from it, to confirm with a click. On two clips of the same club,
  the right name came first for 7 of 12 players, and among the 3 shown for 9.
- Answers and names refer to pieces of player tracks: tracking the players again (`--force`) drops
  them.

## 4. Build the match page

```bash
uv run python -m volleyball_stats.web outputs/matches/VIDEO --video VIDEO --court CALIBRATION_JSON [--club 1|2|both] [--footage none|full] [--pictures] [--copy-video] [--theme NAME] [--out DIR]
```

`web` builds the page in `outputs/matches/VIDEO/site/`: open `index.html` (French by default). What it shows
is described in [The match page](match-page.md).

| `--footage` | The page shows |
| --- | --- |
| `none` (default with `--out`, else the previous build's) | No video: every moment replays on an animated top view of the court |
| `full` | The video |

- **The hosted copies' options** (`--light-video`, `--small-video`, `--feedback`, `--video-page`) are in
  [hosting.md](hosting.md#the-video-and-its-password).
- **`--pictures`** puts your team's players' pictures on their cards. Without it, the cards show a
  silhouette.
- **`--theme`** picks the club the pages show: by default `club`, the app's "Club" dialog (`outputs/club/`,
  none until set; the list, the review and the match pages share it), else a theme of `branding/NAME/brand.json`
  with its logo, or `none` (see [`branding/brand.example.json`](../branding/brand.example.json)): logo and club name
  in a band at the top linking to `url`, accent colours, page and card styles per colour scheme, the sponsors on the
  3D view's boards. The app edits the name, site, logo, two colours (the others follow), teams and sponsors, or starts
  from a theme of `branding/` (its teams kept).
- **Choices are saved** in `outputs/matches/VIDEO/page.json`: rebuild with only the flag to change
  (`--no-pictures`, `--footage none`...). A build with `--out` (to host) neither reads nor saves
  them: no video nor pictures unless its own flags ask.
- **The review page** builds its own copy with the video in `outputs/matches/VIDEO/review/`, and rebuilds the
  published page on "apply".

## 5. Host the matches

The same files open from disk and host well (Lighthouse mobile performance 82 on a whole match without
footage, desktop 99).

The hosted page has no password, so it never carries real footage or player pictures (nor anything
cut from them) without every player's consent. To host the matches:

1. Build each one with `--footage none --no-pictures --out SITE/NAME`, any NAME.
2. List them, newest first, on `SITE/index.html`: `uv run python -m volleyball_stats.matches SITE`
   (again after each new match; its other options, `--host`, `--all`, `--export`..., are the app's upload and export:
   [hosting.md](hosting.md)). It renames each folder after the match's date and teams' names,
   its address: `SITE/2026-10-25-aspom-begles-vs-talence/`. A new build of a match replaces its
   folder.
3. Copy `SITE` to a server that supports gzip (nginx does).
4. Set long cache headers on `assets/`.

With every player's consent, `--footage ... --copy-video` adds the video: the server then needs HTTP
range requests too.

The app does all of it: "Exporter le site" (the Site tab, the review's menu) zips the site for any host, "Mettre en ligne"
uploads it to a server set in the Site tab, nginx configured as [hosting.md](hosting.md#your-own-server) says.
