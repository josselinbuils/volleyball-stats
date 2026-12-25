# The review

How it runs, what it asks, its Match tab. Hosting: [hosting.md](hosting.md).

- [Running it](#running-it)
- [Applying and learning](#applying-and-learning)
- [The statistics' reading](#the-statistics-reading)
- [What it asks](#what-it-asks)
- [The match list, renames, timeouts](#the-match-list-renames-timeouts)
- [The Match tab](#the-match-tab)

## Running it

- A match's review: `uv run stats server MATCH` ([running.md](running.md)): http://127.0.0.1:8765/review, `#questions`,
  `#match`; its page without the review at http://127.0.0.1:8765/page; http://127.0.0.1:8765 is always the list. Each
  page links back at its top (the app's window has no back button): the page to the review (at `/page`, whatever the
  address: "Réseau local" too), the review to the list.
- "Réseau local" (the list's app panel, `network.py`, off by default) opens the review to the other devices of the local
  network until it closes (the server's own restarts keep it, `network.SESSION`), at every start only when "À chaque
  démarrage" is ticked (`outputs/network.json`), no code (the owner's calls, 16 Nov): the server starts again listening on
  every address and takes requests named by an IP address, a `.local` name or the machine's name (any other name stays
  out: a site rebinding its domain to this machine), other sites' requests still refused, and no answer readable by their
  pages (`Cross-Origin-Resource-Policy`). It is switched only while no run goes on, and shows how the server listens. The dialog gives the address
  to type there, first by the machine's name (`network.local_name`, `http://pc-de-josselin.local:8765/`: it stays when the
  router changes the address, so a bookmark keeps working). Under WSL, "Configurer Windows" first adds WSL's firewall rule for the port (`New-NetFirewallHyperVRule`,
  an administrator's approval asked), then once it is in sets `networkingMode=mirrored` in `.wslconfig` (its old copy
  `.wslconfig.bak`), then the computer restarts.
- `uv run stats stop` refuses while an apply runs (`curl -s 127.0.0.1:8765/progress` gives `{}` once none does).
- A run (an apply, the films, an upload) holds the review's lock until it ends, but nothing waits on it: a page opened
  meanwhile gets the review as the run started (`at_start`, `running` naming its request), follows its progress and
  reloads once it ends; `/photos` says its pictures pending, and a request that would change something gets 503 `busy`.
- A films step can be stopped ("Arrêter" beside the bar while it runs, `/stop`): [hosting.md](hosting.md#films-and-voice).
- The progress names each step and the pipeline's stage. Only counted work moves the bar (the owner's rule, 15 Nov):
  each step tells its own share (`shared`, `eta`'s `own`: the apply's rows of `players.csv` and page parts, the films'
  frames searched and shots made, the copies' ffmpeg time, the pipeline's stages theirs: `learn.rerun`'s `on_part`), else
  it holds; steps and stages weigh their last duration (`outputs/matches/MATCH/review_timings.json`, kept as the run
  started). The time left: the counted pace, else the last duration; past that duration with nothing counted it is
  unknown ("Plus long que prévu", `late`), as for the app's jobs (`jobs.Stages`).
- A run that fails opens an alert with its step and error, even after a reload, until closed (`/failure`); the traceback
  is in the app's log.
- The app's log: what the server prints, kept in `outputs/app.log` too (`applog.py`, each line stamped with its time, trimmed past 2 MB as it writes), shown by
  "Journal de l'app" in Diagnostic and by "Voir le détail" beside a failure (`/app/log`): the shortcut starts the app
  with no terminal.
- The owner's time in the review is measured (29 Nov, the goal: half of it): every 10 s the page sends a beat while it
  is visible and worked on (a key, click or scroll within a minute, a video playing or a run waited on within 5 min:
  `helpers/beat.ts`), with its tab and, on the Match tab, the rally its video is on; every save is noted too (its
  rallies checked, how many corrections it holds by kind). One line each in `outputs/matches/MATCH/review_time.jsonl`
  (`review_time.py`), backed up with the match; `uv run python benchmarks/review_time/summary.py` sums it per match.
  The Progrès tab tells it (the owner, 12 Dec): "Temps de relecture", a row per reviewed match with the time worked in
  the Noms, Questions and Match tabs and their total (`review_time.by_match`; a run waited on and the Règles tab left out).
  A question's clip loops on by itself: its beats count for a minute after the last thing done there (`review_time.beats`,
  24 Dec), the log kept whole: five breaks on it had counted 13 min of the 10 Dec match's 4 h 37.
  What was done is noted with the beats (`helpers/did.ts`, `/did`): each fix on the Match tab (its kind, the key, mouse or
  touch it came by, the seconds since the fix or pause before it; since 6 Dec its touch's frame and the value before and
  after, an added touch's guessed type as before), the video's plays, pauses, seeks (a burst of frame steps one) and the
  speeds the owner picked (an input under a second before, and none the page set itself, `pageRates`: Blanquefort 2's
  961 "speed changes" were mostly the slowdown near touches). The summary gives each fix's cost and share by key, what
  the fixes changed, the rewinds and frame steps, the questions' answers by kind (the time worked since the save before each),
  and the fixes per checked rally match after match (the pipeline better or worse). Since 9 Dec a touch question's answer
  notes why it was asked (`review_questions.doubtful`) and whether it kept the player proposed: a kind kept 95% of the time
  fixes little the Match tab would not, and goes. Estimated before (the track's player now): touches with another player
  as near kept 87% (92/106, Gradignan) and 75% (139/185, Blanquefort), the others 38% and 29%: none goes yet.
  The 10 Dec match's 156 "close" questions kept the proposal 142 times (11 min): since 17 Dec a run with the learned order
  asks instead the picks it gives under 70% of its softmax share ("Joueur incertain", `unsure`, `review_questions.SURE`,
  actions.csv's `sure`); held out by match on the seven reviewed matches, 426 touches asked, 171 picked wrong (40%), against
  994 and 124 (12%) for another player as near (`benchmarks/attribution/doubts.py`).
  Since 25 Dec the Questions tab asks only the touches nobody is known for: every touch is watched in the Match tab anyway, where a wrong
  player takes 4-5 s to put right, as long as an answer, and a right one nothing. The unsure picks are flagged there ("Joueur incertain",
  `unsurePlayer` in `checks.ts`). On the seven matches run again, a match had 56 unsure ones (half to correct), 15 of a player twice in a row (71%,
  flagged there already) and 19 asked at random (9%): 90 questions, about 8 min, for 40 fixes, about 3.
  The Names tab's too (5 Dec): each picture marked or unmarked with its card and how many are left, the player picked
  by their rank in its list and the chance shown, each name as proposed, a suggestion (its rank) or typed; each apply's
  seconds, cards and cards left unnamed (`"applied"` lines). A beat keeps the page's time: those sent during an apply
  used to land at once.
- A failure a page of the app meets or shows (an uncaught error, a rejection, an `ErrorNote`) lands in `outputs/app.log`
  ("page error on /review: …", `lib/pageErrors.ts`, `/app/page-error`), 20 a page at most, each once; off on the hosted page.
- `outputs/feedback/feedback-conflicts.log` is no viewer's: Claude's note on two answers that disagreed (merged).

## Applying and learning

- Each apply rebuilds the pages. Its button shows while something differs from the last apply (`review.waiting`); its tip
  lists what (`to_apply`: the answers not applied by what they are about, jersey numbers, time-outs, names). The rallies
  checked that a start locks (`locked`) say what the page shows already: they count as applied (`applied_too`).
- "Mettre en ligne" uploads the hosted ones when the owner wants, the first time asking with the video, behind the videos' one password
  ([hosting.md](hosting.md#the-video-and-its-password)), or without it (`outputs/matches/MATCH/publish.json`). Its video's copies come cut by the automatic zoom
  and shorter than the match ([hosting.md](hosting.md)): once their rallies have moved since they were made (`timeline.moved`:
  a rally's start or end over 2 s from the copies', a rally added or gone, a close call added, gone or moved; or copies
  made before 16 Nov), it asks "Refaire les vidéos ?" first; "Plus tard" uploads with them as they are (the page keeps the
  copies' own time), and "Refaire les vidéos" (the "..." menu, while they wait) makes them again and uploads (the owner's call, 16 Nov:
  never on its own, hours of encoding). Any upload also gives the app's code to every other match online
  ([the pages' code](hosting.md#the-pages-code)); the button's tip, once late, lists why: the match's data alone,
  the code shared by all the pages late only on the Site tab's "Code des pages" (the owner's rule, 7 Dec). "Mettre à jour tous les matchs en ligne" (the "..." menu) rebuilds
  every match online and uploads them at once. "Exporter le site" (the same menu, a server set or not) zips the pages for
  any host ([hosting.md](hosting.md#without-a-server-the-export)). "Image du match" (the same menu) shows the match's
  picture for social networks, drawn from its page as it stands (`poster.of`, `/social.jpg`), with "Télécharger"
  ([social.md](social.md)).
- A card of the list (`MatchCard`, online too) shows its teams as a scoreboard: the sets each won and each set's points
  once every set has its score, the winner in bold. A match known by its folder alone (one to download) gets its teams'
  names from it, written as the list's other matches write them (`helpers/listed.ts`). In the app it adds how many
  rallies are checked (`match_list`'s `checked`).
- "Réanalyser" (the list of the matches, above its tabs) brings every match waiting up to date in one job of the
  app (`learn.update`, `app.LEARN`, it outlives the review switching matches). In a review, beside the reason it waits,
  it asks "Réanalyser ce match ?" and updates that match only (`/app/learn` with `here`: `learn --update MATCHES
  --only NAME`); the others keep their badge. A match waits (`review.due`, a dot and the reason on its card: the owner's
  naming, 15 Nov) for its answers given since its last learning (`review.learned`, `learn.json`'s `answers`:
  "Réponses à apprendre", no count: the learning keeps only their hash; a report marked "Traité" without a correction
  teaches nothing and does not count, `review.silent`) or for other code or models than those its
  analysis was made with ("Nouvelle version de l'analyse", "Nouvelle version" on the card:
  `analysis.py`'s fingerprint of the pipeline's modules, comments and docstrings left out (and `jobs.py`: a run's progress), of the learned order of who
  touched and of the play and gesture models, kept in the match's `analysis.json` by each run; web.py is not part of it, an apply
  rebuilds the pages). The job trains the learned attribution once on every match's answers (each match's held-out
  scores in its `ranker.json`; its bar counts the touches read, those whose poses and ball width are not kept yet
  weighing a second each: a newly reviewed match takes some 20 min on the M4), then reruns the pipeline of each match waiting (the open one alone from a review),
  those the new learned order makes older included (`learn.rerun`: 3 min on the M4 with the poses cached, 40 without),
  rebuilds its pages and applies its answers (`review.rebuilt`). It moves the answers onto the new windows itself
  (`rekey`; a rally the review added that the pipeline now finds moves onto its window; a correction on a touch follows it to where the rerun
  finds it, within 0.24 s, and stays as an added touch when it no longer does). A match that fails leaves the others theirs, told at the end. While it runs a review
  refuses every change (409 `updating`) and waits; once it ends the review's server reads its match again (`follow`,
  by its page's time) and the page reloads.
- A match whose every rally is checked keeps its labels: only new answers make it wait, and the update only measures it
  (`learn.measured`), then trains the play model again when such matches' checked rallies changed since its last training
  (`learn.train_play`, `play_training`: half an hour on an NVIDIA card, hours without), its new weights kept only when the
  same training without the newest such match places that match's rallies better than no model (`play_training.check`);
  then the gesture model (`learn.train_gesture`, `gesture_training`: 4 min on the 5080 for seven matches, each watched once, 4 min, by its analysis), kept
  only when it finds more touches right than the rules in matches it was trained without, over all of them.
  Both trainings are in the update's plan from its start: its time left counts them.
- No training may make a model worse unseen (`trainings.py`, 12 Dec; the learned order's, the play model's and the
  gesture model's alike). Each is told on the newest match the weights in place never saw, else the newest changed since they learned from it (`trainings.held_out`; the order's, which learns
  from a review still going on: one with 100 touches or more it was not fit on, its `ranker.json`'s `fit`): right there with no model, with the weights in place, with the ones they
  replaced (kept in `outputs/learned_previous/`, on each machine) and with today's training without that match. The
  ones of before come back when those in place clearly lose to them, and today's training replaces nothing when it
  clearly loses to them (`refused.json`, as when it does not gain on no model); a training that replaces weights told
  so keeps them aside. Clearly (`trainings.worse`): fewer right, and of the answers only one of the two gets right,
  two standard deviations of chance more for the other (the play clips by 10 s, a misplaced end spoiling many in a
  row); no margin to tune. Every verdict stays in `outputs/learned/trainings.json`, shared by the backup. Nothing
  promises a gain on a match not filmed yet: a loss shows and is undone at the next match.
  The match stays as reviewed (`review_answers.reviewed`), and the review asks only what teaches the next matches: who made a
  touch, a piece or two players whose answer may mend a touch the training reads (`review_questions.untaught`).
- The list's "Équipes" tab (`Teams/Teams.tsx`, in `app.js`: never hosted, `#equipes`; online a copy to read only, behind
  the videos' password, docs/match-page.md) shows the players of the club's
  teams, those of its dialog only (the owner, 12 Dec; none: "Ajoutez vos équipes dans « Club »"): picture, name, jersey
  number and the club's other teams they play in. The players are edited there: one added or removed, a name (changed in
  every match), a number (kept until a later match shows another), a picture (a match's or one uploaded,
  `outputs/players/`). "Voir l'équipe" on a team's bar in "Noms" opens the same beside the cards, on that team, another
  club's too.
  A team is a panel there (the owner, 12 Dec: a clear separation), its bar holding its colour's dot, its name, a title to
  type in, and how many are named.
  One name in two of the club's teams is one person (name and picture shared, a number per team) unless "c'est quelqu'un
  d'autre" is ticked. Only their own team lists them (the owner, 12 Dec): the one picked as "Son équipe" in their
  dialog, else the one naming them in the most matches, each of them on a tie (`roster.home`); the review still offers
  them in every team they play in. A player removed keeps their name in their matches and stays out, whatever a later
  match names, until added again (the owner, 12 Dec: some only come to help; before, back at their next match, or at a
  sync with a machine holding another of their matches). A team unticked in "Joue aussi en" whose matches name them
  keeps the one named there, as someone else; so is a player added under a name another team has, unless that team is
  ticked (`roster.py`).
- The list's "Progrès" tab (`Progress/Progress.tsx`, in `app.js`: never hosted) shows every run's scores on the answers of
  all the matches measured so far (`review.pooled_runs`) and what the last update changed on the same matches and the
  same answers (each run's `before`: the matches its update analysed again as it found them, `learn.json`'s `before`
  and `update`; none when it analysed none again, a fully checked match being only measured). A tile's arrow is that
  change, never the run before: a match joining moved every share by itself (seven tiles down on 14 Nov for a third
  match whose own run had four measures better, none worse). "Les modèles sur un match jamais vu"
  (`Progress/Trainings.tsx`) is each model's last verdict from `trainings.json` (`/app/learning`'s `trainings`), all of
  them at the end of the history.
- `uv run python -m volleyball_stats.learn outputs/matches/MATCH --video VIDEO --court COURT` scores every step on the
  answers and the checked rallies, against its last run (`learn.json`).

## The statistics' reading

The review's "Règles" tab (`Review/Rules.tsx`) lists these rules and the Match tab's, each with its reason: a rule changed
here changes there too.

- Attack or relance by what is seen, never by intent (the owner's rule, 14 Nov): a ball sent over with one hand (a hit, a tip,
  a placed ball, jumped or not) is an attack, on any touch; one played with both hands (forearm or overhead pass) is a dig (or
  reception) on the first touch; on the second, a relance when the other team plays next, a set when its own plays on (by
  what follows: a set gone over by mistake counts as a relance); a relance on the third (`actions.relances_by_touch`,
  `relanceFirst`, `relanceSecond`, `setOver`).

- A serve, an attack or a block the other team's next touch, the rally's last, loses is a point for it, that touch staying
  the other team's fault (both count; a serve's is an ace). An attack blocked for a point is an error (`web.credited`); the page counts it as a blocked attack, not a fault of its player (the owner's call, 7 Dec: the block won it).
- That is the statistics' reading only: the labels stay what happened, the attack in play (the owner's rule, `label` on
  the page's touch, `web.labelled`), so a label's point or fault before another touch warns.
- A fault may be put on one of the team's two touches just before it, a bad set or reception (the Match tab, under the fault's
  player: "Sa faute" or "À cause de" that touch, an older one picked before still shown; `cause` in the `action` answer, `web.blamed`): the statistics count it for that
  touch's player, graded 0, and no longer for the one who made it, whose touch is left ungraded (the owner's rule, 13 Nov).
- "Faute partagée avec" (the person icon beside a fault's player, `partner` answers, `web.partnered`): a second player of the
  team shares the fault, a full one each in their statistics, once for the team (the owner's rule, 18 Nov).

## What it asks

- Who a piece of track is (pieces and merges, most at stake first) comes before the other questions: one answer names
  every touch on it, and a rally checked in the Match tab answers the rest. Answer them and apply before the Match tab.
  Only pieces worth more than about two touches are asked (`review_questions.MIN_IMPACT`; the rest, a touch each, the Match tab
  answers faster), and the pieces answered leave the list (`identity.doubts`): one round, a few new after an apply.
- A question's video has full screen at its bar's right end, as the Match tab's: no card, the video as large as the
  screen allows, the question, name field, answers and outlined pictures in a column right beside it
  (`hooks/useFullscreen.ts`, shared; the status badge and an error follow it there). In both tabs the video's column
  takes its width (`--video-w`, set by `ClipVideo` on the full-screen block): the Match tab's timeline and rally bar
  are as wide as the video, the column beside starts where it ends, the whole centred.
  Out of full screen too, a question's name field, outlined pictures and answers sit in a column beside the video
  (the owner, 12 Dec: no answers under the video; on a phone the pictures under the video, seen before answering).
  In full screen, the column's head counts the questions left and undoes the last answer.
  The question is repeated over the video, in the Match tab's caption (dragged elsewhere, it stays there in both tabs), with
  the player proposed and its key under it, then the answer given; the other answers, the same each time, stay out of the picture, and
  a phone, its buttons right under the video, shows the question alone.
  The keys 1, 2, 3… answer the buttons, first to last (the button shows picked a moment before the next question), until the player field is picked: by a click, Enter, or a letter, typed
  there. In the field every key is typed, a jersey number too; Enter twice picks the first one of the list. Escape leaves it, and only then
  the full screen: Brave (the owner's browser), Safari, Firefox and a page over http leave the full screen at that key without
  telling the page, so the question keeps the whole window and takes the full screen back (`useFullscreen`: a blink). Space plays or pauses the video, ← → move it.
- Every player field and list of the review ranks the same way: a whole number typed lists first the card with that
  number and the jersey with it ("2": Joueur 2, #2, before 12); arrows scroll the list and Enter takes the one they reach.
  A piece question's "C'est…" field lists the players looking most like the piece first with their chance
  (`Questions.likely`, `GET /likely` without `identity`), as a marked picture's list does; a touch question's, those
  nearest the ball.
- A Names card is headed by one number (the owner's call, 10 Dec: they name players from their jerseys): its jersey's
  when its field holds one ("#9", read or typed), else its own in the match ("Joueur 4"); the note about a card of the
  same name says it so too. What a click on a picture does is said once, above the cards. Its pictures show those least like
  the others first (`review_questions.odd_first`, 18 Dec): the ones to mark.
- A marked picture's list ranks the players by their cards' 24 pieces most like it (`Questions.likely`), not by the cards'
  means: while reviewed, a card still holds other people.
- A card named as another card of its team is (two cards one person) joins it by its one pin, and the name it had goes
  absent unless another card holds it (`review_answers.name_absent`): player B's card was player A's, B never came
  (5 Dec). Pinning every piece of it pushed 10 min of his first card out to two cards of no one, 34 touches; renamed
  alone, the card empties, player A 103 -> 106 touches, no card left over after two applies.
  A name absent leaves the other cards at once (no reload, `Names.save`) and the list under a name field
  (`review_answers.typed_names`); typed in full it is still given.
- A card whose every picture is marked as someone else is no one: bits of several players. Its pieces leave with its
  pictures (`scattered` in the answer, `odd_entry`, `post_odd`), each to join a player nearer than `identity.LOOSE_FAR`,
  else no one (its touches then asked): before (5 Dec), only its 8 pictures left, the rest of it made a card again after
  the apply. Replayed on 2026-12-03 (the first round's 5 cards of no one): the cards left unnamed after the apply 5 -> 1,
  their touches given to the right player 62 -> 81 of 110, wrong 0 -> 0, asked 2 -> 27
  (`benchmarks/identity/README.md`, "Cards of no one").
- A picture marked as someone else without saying who (nor "Pas un joueur", nor "Je ne sais pas") turns its card and its field orange, with how
  many are left to say; the team's bar, on top while its cards scroll, counts them all, a click goes to the next. Only a reminder: an apply still takes them.
- A picture (or a piece) said "Pas un joueur" takes its whole track out (`identity.not_players`, between the owner's cuts),
  but the pieces an answer ties to a player (a "same", a team, a name, a picture left unmarked on a card) and those a named
  card held: before (9 Dec), only its piece left, and a referee's track came back as a card after each apply (Gradignan:
  25 of 41 pictures said no player were on 3 tracks). Replayed on the final answers: touches right 264 -> 264 and
  1136 -> 1136 (Blanquefort: one gained, one lost as the clusters moved); without the named cards' guard, 264 -> 261 and
  1136 -> 1107, 10 and 22 min of named players gone.
- The toolbar over a picture's bottom: a button marks it "Pas un joueur" in one click, without the list.
- Its play button (the look-alikes' pictures have it too) opens the video in a dialog, paused on that frame, the player outlined
  (`/piece`, `InVideo.tsx`): the match plays on from there, whole, with the Match tab's controls.
- "Pas un joueur" on a Names card marks all its pictures so at once (`Pictures`' `discard`), "Rétablir" puts them and its
  name back. Every picture said no player, the card's other pieces are no player either (`odd_entry`'s "card" ones), each
  alone, not its track, but those tied to a player as above. A name only proposed stays offered on the other cards.
- A review opens on the first step with something left among "Noms", "Questions" and "Match", on "Noms" when none has
  (`firstStep`; the owner, 12 Dec); a tab's own address (`#match`) first.
- A click on a Names card's picture lists its other moments to pick one (`PhotoPicker.tsx`, `/photo`; the owner, 12 Dec:
  no button for it).
- The cards keep the order they had when the tab opened, and leaving a proposed name's field as it is saves nothing: a
  click in one sent its card to the bottom (12 Dec).
- Nobody comes in or goes out during a rally, nor in a short break between two with the same six: once all six named
  players of a team are seen in one, a piece no named player holds takes the one off court while it is on
  (`identity.fill_in`, each apply), and is no longer asked. A card made of other players' pieces empties by itself (17 Nov).
- The viewers' "Signaler" reports ([hosting.md](hosting.md)) are the main source of corrections. "Charger les
  signalements" fetches them; record the clear ones (a named player on a replayed touch, "pas une phase de jeu") as
  pending review answers, leave the rest (no comment, unsure) to the Match tab, which lists each rally reported; then score
  and fix the steps they point at.
- Every touch its page credits to no named player (a player on court under `web.BRIEF_S` of a set is a tracking slip;
  an unnamed identity under a tenth of its team's median time, `identity.leftovers`, gets no card in the review and no
  number on the page, `web.unjoined`: one rule for both, so no touch names a player the review cannot offer), and
  who missed every ace its page counts as a missed reception (`review_questions.aces`, read from the page): the page should show no
  unidentified player. An ace's clip starts just before the ball lands, slowed, those nearest it then listed first (9 Dec:
  from the serve, it took 16 s an answer); a landing unseen (5 of 9 aces) keeps the flight from the serve.
- A player's card has "Silhouette 3D", a man's or a woman's figure, and "Cheveux", the hair colour guessed from the
  card's picture (`likeness.py`) to correct, or bald (never guessed) (`/look`, saved at once in `likeness_choices.json`
  by name, else by card: the player's other matches take it too, their pages patched at once, their hosted copies then
  late; not a "Joueur N" name, another player in each match; no rebuild). The hairstyle and
  skin stay the guess's alone (the owner's call, 16 Nov).

## The match list, renames, timeouts

- The review opens without a match on the list of the matches (`review_server.match_list`, those with a `source.json`); opening
  one loads it in the same server (`review_server.Server.open`), refused while an apply runs. Its page is built again only when a file it is built from
  changed since (`web.review_kept`: the match's files, the other matches' looks, video, court, club, code; `review/built_from.txt`):
  a restart then serves it in about 3 s instead of 13. A file rewritten unchanged would look changed (`files.write_changed`).
  A card says how far its match is: its rallies checked and, once its page is on the hosting server, "En ligne" or
  "En ligne, en retard" when the match changed since it went up (`online`, the review header's own state). The list left open reads its
  cards again as it is come back to and as a task ends (`AppList`): until 13 Dec a match put online from its review stayed
  "en retard" there.
- The list's "Saison" tab reads each match's `review/data.js` (`/matches/NAME/data.js`); hosted, each match's `data.js`
  ([history.md](history.md)), shown there only with the video password's key, "Ma saison" first
  ([match-page.md](match-page.md#les-exercices-and-ma-saison)).
- A match is named by its date and teams (`rename.target_name`): changing a team's name in the review renames its folders,
  video and backups, and opens the review again on them (`rename.py`); the old name stays an alias (`source.json`) for reports and
  viewers' choices. The hosted page follows on its next upload, with a redirect from its old address
  (`matches.write_redirects`).
- Timeouts (`timeouts.py`): found from the empty court or a long gap in a set (`timeouts.csv`), shown as dashed bands on
  the Match tab's bar (green once their team is known) and in its list between the rallies. Pick the team, move its start or end to the video's moment,
  remove one, add one (the whole gap of `rallies.csv` the video is in, the rallies added in the review not counted).
  Kept in `timeouts.json`, in frames: a rerun keeps them; a change waits for the apply. The page shows them
  ([match-page.md](match-page.md)).

## The Match tab

`#match` holds the reports and opens where its video stood when last left (`localStorage`, kept as the tab or the page
goes; `helpers/report.ts` `keptPlace`), else on the first rally not checked; so too once rallies were checked elsewhere
since (another machine), but on a reloaded page (the header's "Annuler", an apply). Its video starts right under the
tabs: what the tab is for sits behind the info icon by its bar's controls, in full screen too (10 Dec; a line above
the card before, with the other matches' reports, 140 px in all).

### The video

- It plays the match freely, with its sound (a button cuts it), the arrow keys moving it by a frame, held at half speed either way. Its controls sit in a
  black bar under it, as on the match page (`VideoButton`, shared), full screen at its right end.
- Its seek bar goes frame by frame on a small drag (a frame every 3 px, ±12, the count above the thumb; it pauses the
  video), the bar stretched around the press meanwhile so the thumb stays under the pointer; past that it moves at the
  bar's scale from there, skipping no frames, until released. A press on the thumb grabs it where it stands
  (`helpers/scrub.ts` `stretchedTime`). The rallies are in yellow, 1.5 s at least (`bandsOf`): one added, of a serve fault
  alone, starts and ends at that touch and showed nothing.
- Zoom: buttons, ⌘ or Ctrl + wheel or a pinch, a drag moves the view; the wheel alone scrolls the page, zoomed or not. "Zoom auto" frames all the players: a view for the
  serve, from the rally before's end and showing the server by the ball (often too far back to be tracked), and one for
  the exchange, each kept while it fits (`framing.py`; on the two matches 1.1 changes a rally at 1.4× median). Zooming by
  hand overrides it until the next rally, its button resuming it sooner.
- The snail beside the speeds ("Ralentir à chaque touche", kept in the browser): the video plays at 0.5× from 0.3 s before each touch
  to 0.15 s after it, the touches as corrected (`helpers/slow.ts`, the match page's snail too); the caption over the video and the list's lit row
  change to that touch as it slows down (0.3 s before it, slowed or not), a space apart from the zoom's buttons; the sound's
  button at the right end, beside full screen.
- A click on the caption opens under it (the video paused) the touch's action and result, as in its card, and a player
  field: the touch named takes what is picked; a drag moves the caption.
- Keys, outside the fields (their tips say them; on a computer, the "Valider" buttons and the named touch's action list show
  theirs): Space plays or pauses; the touch named over the video takes its action by
  its French name's letter (S service, R réception, P passe, A attaque, L relance, C contre, D défense, F faute de jeu, M balle manquée); V
  validates the rally on the video, N adds a touch at its moment, Enter opens the named touch's player field and
  its list as in the questions, ↵ shown in that field (the video stopped), Delete or Backspace removes it, Up and Down stop the video on the touch before or after, T goes to the next
  rally to check, Z switches the automatic zoom (the owner, 12 Dec), B plays the last action again, from just before it, and the one before when
  pressed again at once, into the rally before too (the owner, 13 Dec: going back to see an action again; `replayed`). A held key acts once. A player picked in a touch's field leaves it, for the keys to work again; a touch added focuses
  nothing, for them to work on it (the owner, 12 Dec: its player field took every key as a name; Enter was J).
- Space and Enter press the button that has the focus when it came there without the mouse (Tab, arrows, a screen reader), and do
  their own action otherwise: after a click on a speed, Space still plays and Enter still opens the player field (`lib/keys.ts`,
  `pressable`, 13 Dec).
- The shortcuts are managed in the keyboard button's dialog, one for each of Noms, Questions and Match (`Shortcuts.tsx`,
  `helpers/shortcuts.ts`, the owner, 13 Dec: WCAG 2.1.4, a one-character key must be changeable or turned off, as voice
  control and an accidental press set them off): a click on a letter then a key changes it, a key already taken on that tab swaps with it;
  "Lettres et chiffres" turns them all off (the questions' digits too) and hides their hints; "Touches par
  défaut" puts them back. Kept in the browser (`review.shortcuts`). A new letter key goes in `DEFAULTS` and is read with
  `actionOf`, never compared by hand; its hint comes from `shownKey`.
- Shortcuts leave the browser and the system theirs (the owner, 13 Dec): a key held with Ctrl, Alt, AltGr, Cmd or Windows is never
  the page's (`combined`, on every key listener of the review; `Tabs`, the match list's too, on its own), nor can it or F5, F11… be taken as a shortcut, and they work while
  the dialog waits for a key; the number pad's arrows (its lock off) are arrows, not answers; Firefox's search from "/", "'"
  or any letter does not open on a shortcut's key. Between the review's own, one key does one thing per tab: Noms' hidden J and K
  (↓ and ↑) are gone, as N changed to J took one over.
- A player field lists first the players with touches in the touch's set, its team's first, most touches first: those
  likely on court; then everyone, as before. A touch added lists first its team's players nearest the ball there.
- Played past the end of a rally not checked, the video stops 1.5 s after it (the ball may still be up at the end found), once until moved back, to check it; "Valider" plays
  on from the next one.
- A touch with a warning shows on the video too (the owner, 12 Dec: two touches that near pass unseen): its usual
  caption with the warning on a line inside, only its icon orange (the owner, 13 Dec: never the whole caption), an
  orange tick at each warning on the video's bar, and, played onto a touch that may be one seen twice (`doubleTouch`), the video
  stops on it, once until moved back.
- The touches' list shows whole the rally the video is in, or last left between two, on a card; the others are folded
  (`FoldedRally`): their header and a pill per action, its team's colour and its warning on it. Each has a light border; one checked is light green, its border too, folded or whole (the owner, 13 Dec). A click on a pill plays it
  and opens its rally; on a header, the play sign plays the rally from its start, the name only goes there, the video stopped
  (the owner, 13 Dec). The current touch is on a light grey (the owner's pick, 13 Dec: a
  ring around the rally, a red or a bordered header were too aggressive, and all rallies whole left one or two seen).
  The red line on the left says what is played and what is to come, wherever the list is.
- The list scrolls to any rally of the match (the owner, 13 Dec: it stopped two rallies from the video's): it
  holds the eight around the video's, or those around where the user scrolled, twelve more joining at the edge come near and
  the far ones leaving (`listedAt`; all 120 whole at once made 39,000 elements, the video at 8 pictures a second), until it
  follows the video again, 3 s after the last scroll, or at once by the button "Échange n" shown while its rally is out of view.
  Meanwhile the match's bar shades the part of the match it shows (`viewAt`), zoomed in going there too (the owner, 13 Dec; no outline, too heavy).
  What is seen stays in place when rallies join, leave, open or fold (`shiftOf`). A field being filled keeps its rally open while
  the video goes on into the next.
- A set's last rally stops the video so even checked, and its "Valider" plays nothing on (the owner, 12 Dec). Before a
  timeout nobody took, it plays on into the timeout, the caption asking who took it ("Qui l'a pris ?"), the answer on
  the timeout's card in the list, the video then going on to the next rally (the owner, 13 Dec: a dialog asked before the
  video showed who, and held it). A timeout answered takes one line, light green as
  a rally checked, unless the video is in it; its play sign and its name do as a rally's.
- Under it, a zoomable bar of every rally, touch, report (red flag) and warning (orange flag: on its touch, else the
  rally's start; an automatic report only where the editor finds no warning on its rally, in orange too). It colours each rally (orange
  warning, green checked, grey to check) and its arrows go to the next one to check. Both bars show the rallies as
  corrected (an end moved, a rally started, joined or deleted) before they are saved.

### Correcting

- A report about one touch (a record, a point without crossing the net, a relance played high, a viewer's on the touch
  replayed) sits under that touch, its card edged in red (an automatic one's in orange, "Vérification automatique" said once
  in its header); a touch with a warning says it under its fields, its icon orange; an automatic report the editor's warnings find as well
  (`LIVE_PROBLEMS`, `unwarnedReports`: the rally's structure, serves, gap) shows only as that warning, gone once fixed,
  checking the rally handles it; "Ne commence pas par un service" offers "En faire le service"; the rally's warning
  sign says each warning's touch by its moment (the owner, 15 Nov: what a warning was about was hard to find).
- Beside the video, the touches around it: correct, add (a serve before a rally starts it, and the touches added after it
  are that rally's), remove, end a rally (`end` answers; its touches after that start a new rally at the first of them,
  `helpers/report.ts` `splitAfter`), join two rallies (`join` answers), start a rally at a moment
  (`split` answers: one missed, or the second of two taken for one; `web.rally_table`), with its serve (none within 1 s
  there yet) by the rally before's winner, its player field ready.
- A touch added where a serve is guessed, in no rally and over 8 s before the next one, starts a rally there as "Nouvel
  échange" does (`startsRally`, 9 Dec: filed in the next rally, it stretched that one back and unchecked it; on six
  matches the serves added to the next rally lie at most 1.9 s before it, those starting a rally 13.7 s or more, one
  apart each).
- A touch added guesses its action from the one before (`nextTouch`): after an attack, a block under 0.4 s later (on the
  three matches blocks came 0.02-0.54 s after it, median 0.2 s; digs 0.1-1.7 s, median 0.8 s), else a dig.
  After a point, the losing team's touch (the ball fell on their side): a reception after an ace, a block or a dig after
  an attack, else a dig.
- A rally checked puts its server on the next one's serve too (25 Dec, `keptServer`): its team won it, or it is to replay, and the next
  unchecked rally of the set starts with that team's serve by someone else. Never over a player said or answered (`said`, the server's list).
  Replayed on the seven matches run again: 32 servers put right, 2 made wrong. The rotation's next server is not carried (19 right, 12 wrong).
- A touch added comes with its player (the owner's, 19 Nov): a serve's as the set's serves before it say (`nextServer`:
  the same server when the team kept the serve, else the one after them in the rotation; on the first ASPOM match 82 of
  82 and 41 of 43), else the nearest named player of its team to the ball (`Questions.nearest`, `GET /nearest`, as the
  pipeline picks a touch's player, the ball seen up to 12 frames from it: on that match the right one first for 117 of
  the 193 touches added, against 32 for the field's first name), never over a player picked meanwhile; the field is
  empty when the ball is not seen. Since 17 Dec a player whose track is lost at the touch, seen up to 1 s from it, counts as
  near as their nearest box (`LOST_S`: the blocker at the net, the attacker in the air), and the players of the touches
  either side in its rally come last (`notTwice`, a block aside): on the seven reviewed matches' 1,027 added touches but
  serves, the right one first 639 -> 680 times, not listed 101 -> 49 (`benchmarks/attribution/added.py`).
- Rallies are named by their `rallies.csv` start (`key` on the page). A rally starts at its first touch kept, its serve
  (`web.started`, never before the one before ends; the editor's `startOf` as the touches are removed or added): on the
  three matches, 55 of 444 started 0.5-11 s before their serve (touches removed in the review), most others 0.33 s after
  it. Its automatic reports keep the id of its window's start (`window` on the page), so none handled comes back.
- A touch added after a point or a fault in its rally puts that touch back in play (a playing fault stays one) and is
  the fault instead (the owner's, 19 Nov): after a point the losing team's, after a fault the ball touched on. The
  other way round, a rally's last touch removed, the touch in play before it ends the rally as it ended: a point if its
  team won it, else a fault (the owner's, 19 Nov: 19 of the 27 results changed on the first ASPOM match came after a
  touch removed after them); put back, that touch is in play again. Each rally's
  header shows the score after it, an orange sign with a warning, a green one once checked, its card light green then.
- A rally's winner follows its last touch (`web.followed`).
- "Faute de jeu" (`fault`): a fault without the ball (net, centre line, rotation), only added in the review: always a
  fault, no touch of the ball in the checks, counted in its player's faults, never put on a touch before it.
- "Balle manquée" (`missed`, `web.NO_BALL` with `fault`): a ball its player should have played, let fall untouched, only
  added in the review, at the moment it passes them. A fault as a playing fault is; the touch before keeps its result: the
  other team's serve or attack stays their point (`web.credited`), and it counts for its player as a missed reception after a
  serve, a missed dig after another touch of the other team (stats.ts), so the ace needs no receiver (`review_questions.aces`). Shared
  ("Faute partagée avec"), it is between both players in place of the guess from where it landed (`between.ts`, its column off for now); "Le
  coin du coach" counts it as "Les ballons laissés" when shared or after the team's own touch, else as what beat it.
- "À rejouer" (`redo`, beside the winners): the rally stays, its touches in play, nobody scores; picking a winner takes it
  back.
- "Erreur d'arbitrage" (`referee` answers, `wrongCall` on the page): the winner stays the team that got the point, the
  score follows it, the last touch keeps what really happened: the true winner is the other team. Nothing trains on how
  rallies end yet: such training reads these answers.
- "Commentaire": the owner's note on a rally, in the review only (`rally_comments.json`, moved by a rerun; on no page, so
  never hosted), saved on leaving the field.
- The star on a touch puts it in the films, the match's and its player's (`film.PICKS`, by frame, saved at once; a rerun's
  touch within 0.3 s takes it).
- "Fin du match à …" (the video's moment) and taking it back are in the "..." menu.
- So are "Nouveau set à …" and "Retirer le début du set N" (the set the video is in; `review_answers.set_start`, teams.json's
  `sets`): a set starts at the rally playing or the next one, its start the middle of the break before it, a start
  already in that break giving way. The pipeline runs again then (no training; on a reviewed match too): the sides of
  teams in one kit change at each set start.

### Checking a rally

- Corrections save by themselves, 1 s after the last edit, at once on moving to another rally, another tab or leaving the
  page (a reload or a closed window too: `keepalive`); the saves go one after the other (`inLine` in `Review.tsx`), each with
  all the corrections. Stars, timeouts and "Supprimer" save at once, a comment on leaving its field, the match's end and the
  sets' starts with an apply. While an apply (or another run) holds the match, the Match tab's checks and corrections wait in
  the browser (`useAutosave`'s `held`, kept with the unsaved corrections, `kept.ts`) and save once it ends, after its reload
  too, which asks nothing: no "busy" error, the rallies green meanwhile.
- "Valider" in a rally's header, or beside the video's caption on its rally's last touch, checks it: green, its reports handled, until a new report. With a warning that
  checking leaves (not a doubt), it asks first ("Valider quand même"). A press in the list holds it still 3 s, as leaving a
  field does: scrolling to the video's touch moved the button from under the pointer, and the click was lost. The button then
  becomes "Invalider", which unchecks it.
- An edit on a checked rally (its touches, winner, join, end, wrong call, replay; not a star, a comment or a timeout)
  unchecks it, to be checked again (the owner's call, 25 Nov: no change by mistake). "Annuler" in its header then puts it
  back as it was when last checked and checks it again: the edit's log entry carries the corrections on the rally's frames
  as they stood (`was`, `sliceOf` and `restored` in `helpers/report.ts`), `review_answers.restorable` gives them back until
  the rally is checked or an apply runs.
- A rally checked ends with its last action: where its ball first lands after it (seen), at most 2.5 s after it, at once
  after a playing fault, never later than the end found (`web.closed`, `closedEnd` in the editor; it starts at its first
  action already, `web.started`). On the four matches (18 Nov) that landing came 1.1 s after the action at the median, 90%
  within 2.85 s; the ends found ran up to 17 s past it.
- A rally checked is locked as it showed: its winner (`pinned`), touches (`locked`: a rerun loses or adds none), their
  players and actions (`touch`, `action`); no question its check answers is asked. Unchecking unlocks it. Split, the whole's
  lock and winner go (`web.on_parts`); its parts checked are locked by the apply that shows them (`review.lock_parts`).
- Joined (`liveReports`), rallies are checked as one, at once: their automatic reports wait for the next apply, a player's
  jersey apart. An end said once they are joined is the whole's (`web.ends_said`).
- Any rally not joined can be deleted (the bin in its header; on one with no touch and no end said, "Supprimer" takes the
  place of "Valider"): saved at once, no play (`play`), or its split undone if the review started it. "Rétablir" takes it
  back until the apply.
- Corrections not saved yet stay in the browser (`kept.ts`) through a restart of the app, a reload or a closed tab, and are
  sent once the app answers; when the saved ones changed meanwhile (another window), "Reprendre les corrections non
  enregistrées ?" asks. While the app restarts, a badge says so ("L'app redémarre…", `useAppDown`); still gone after a
  minute, "Pas de réponse de l'app". Leaving with a save failed asks first (`useLeave`). Saved corrections not yet
  in the review's page show in the editor (the last report answer carries them all,
  `review_answers.superseded`).

### Automatic reports and flags

Automatic reports (`review_questions.unusual`) flag:

- no serve first, two serves, a reception not right after a serve (not as a rally's first touch: no serve says it), a serve not followed by a reception, four touches in a
  row, the wrong server, no touch, no winner, over 2.5 s between two touches, a server out of rotation order;
- a relance as a team's first touch (`relanceFirst`, after the other team's touch but a serve, or after a block) or as its
  second its team plays on (`relanceSecond`): a dig or a set by the owner's rule (14 Nov), on checked rallies too; on a checked
  rally, a set as a team's second touch the other team plays next (`setOver`): a relance (before, its 3rd touch is often
  missing: the editor's doubt "a set going to the other team" stands for it);
- a set ending off the score given (`scoreOff`, asked again once the score moves; the list shows the running score);
- the score board gaining more points than rallies played between two readings, the next one keeping that lead, a rally to
  replay allowed to explain one (`missedPoint`, `review_questions.missed_points`: none on the first match, 26 of its 129 rallies
  found hidden in turn, for lack of readings);
- the running score parting from the score board's for two readings in a row (`boardOff`, `scoreboard.py`: the board read
  before each serve, a misread one dropped, its sides fitted set by set);
- one jersey on two players of a team (allowed, the owner's: both may wear no team jersey; handled once).
- each trophy's record (`review_questions.records`, `auto.record.KEY`: the fastest serve and attack, the highest jump, from 5 measured; ties
  each), on its touch, its own question: the trophies take the best single reading (the owner, 15 Nov), which a wrong one
  wins, and the numbers alone do not tell a wrong one (on the three matches the outstanding ones were not all wrong).
  "Juste" (or checking its rally) keeps it; "Fausse" (a `wrong` answer: the key and frame; pending, it asks for the apply) takes that reading off the
  page at the apply (`web.wrong_measures`), and the next best one is asked then.

A rally between two equal board readings (`boardStill`, to replay or false) and a last touch scoring with no net crossing
after it, a block apart (`notOver`, `review_questions.crossings`: `net.csv` stops with the windows) are reported too, but never on a
rally checked: a new check reopens none. No winner, a set's score, the board and a missed point sit at the rally's end,
after its touches; the others at its start or their touch.

The editor also flags what may be right after all, on its touch and gone once the rally is checked (`checks.ts`,
`doubtful`): a player the pipeline is unsure of, until another is picked, a touch seen twice, a team playing on after its attack or relance, a set going to the other team, a set as
first touch, a dig or reception after the team's own touch, two sets in a row, a rally ending on a set, a point on a
reception or dig (not a relance: it happens). Scored on the pipeline's rallies against the corrections: a flag sits on a
correction 82-100% of the time on both matches, 40% by chance (4 Nov); on 14 Nov's pipeline against the answers with the
relance rule applied (`benchmarks/corrections/doubts.py`), 58% of 53 and 60% of 103, 20% and 22% by chance (a set going to
the other team 40% and 48%, a rally ending on a set 40% and 31%). Dropped: an ace (1 of 11 on the first match). Rejected: over 2 s between touches (61% on the first match), a floor contact on a player (47%), a team change without a net crossing (37 left on checked rallies:
crossings go unseen).
