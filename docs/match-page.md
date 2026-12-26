# The match page

What the generated page shows, section by section. Every number and chart element replays its
moments.

- [Replay](#replay)
- [Mon match and L'histoire du match](#mon-match-and-lhistoire-du-match)
- [Les exercices and Ma saison](#les-exercices-and-ma-saison)
- [Apprendre: le quiz and the drills](#apprendre-le-quiz-and-the-drills)
- [Les trophées](#les-trophées)
- [Mode TV](#mode-tv)
- [Le coin du coach](#le-coin-du-coach)
- [Statistics](#statistics)
- [Display](#display)
- [Change the page](#change-the-page)

## Replay

- The match's title and date head the page.
- Every number and chart element plays its moments in the video or on the animated court. Started from elsewhere on the
  page, the player waits at the first one, "Lire" over the picture, for a tap (the page scrolls or the sheet opens there
  meanwhile); started from the player's own controls, a card under it or "Regarder le match", it plays at once.
- Above the video: the set and its score (estimated, or the final score you gave once the set is
  over; nothing said in a set whose rallies add up to its final score, `exactSet`). A set's final score is the one given,
  else its counted one once every rally of it is checked in the review (`web.settled_scores`): no "Score estimé" then. A last set
  the recording cuts short stays estimated and counts for no team (`setsWon`, `points.won_sets`). Where the video
  shows the score itself with the teams' names ("Vidéo augmentée" on, the video 448 px wide or more), that bar is only read aloud. During a timeout, "Temps mort" and its team over the video and beside the court; in TV mode its card, the
  rally before it held 3 s for it.
- The video's bar: the timeline on its own row, as wide as the video; under it play, the time, 10 s back and forward, then
  the commentary, the sound, the options (⚙: "Vidéo augmentée", "Ralentir à chaque touche", "Rejouer
  l'échange en boucle", each named and ticked; then "Qualité", where the page has the video's two copies) and full screen. "Qualité" (`helpers/quality.ts`, kept in the browser): "Auto" plays the 720p copy while the player is small and the 1440p one in full screen or over 1600 screen pixels wide, "Haute" and "Basse" always the one; a 1440p copy the device cannot play gives way to the 720p one, the choice gone. "Ralentir à chaque touche" (kept in the browser) slows it to 0.5× around each touch only (`helpers/slow.ts` `SLOW_RATE`, the review's too). The video zooms by itself, always (no switch since 16 Nov: the owner's call), framing the
  players as the review's (`framing.py`'s views: during an exchange one a second, of the players around it), widening only
  to keep the ball in, the view easing there by a spring (`framing.camera`); between rallies the whole picture, the
  server's view 3 s before the serve (`SERVE_LEAD_S`, 15 Nov; [benchmark](../benchmarks/framing/README.md)). The hosted
  copies come cut by that camera from the 4K source (`match.zoomed`, [hosting.md](hosting.md)), the page drawing on them by
  it (video.js's `camera`, `helpers/zoom.ts` `cameraAt`, `throughCut`); on this machine (the review) the page zooms the
  source by the same camera, and so copies made before 16 Nov. A close call's zoom is in it (below). A viewer zooms more by hand, over it, where they point:
  ⌘ or Ctrl + wheel (a trackpad's pinch) or two fingers, a drag (mouse, one finger) moving the view; the wheel alone
  scrolls the page, zoomed or not, as in the review and the app's pictures (`useHandZoom`); "Dézoomer" under "Signaler"
  goes back to the whole picture. Playlists and the loop fade through black (0.3 s, picture and sound)
  around each jump. A wait for data 2.5 s without more loaded reloads the copy where it stood, its play and speed kept,
  each try twice as long after the last up to 20 s (`useUnstuck`; a request held by the server, 15 Nov: back in 3 s; asking
  again for the same moment waited on the stuck request). One hidden copy of the video, kept for the whole playlist, loads the next 3 clips' starts one after another, once its first clip has started, each until the browser can play it; not on a page served from this machine (the review, or opened from the disk). A spinner shows over the picture while the video waits for its data over 0.3 s; the seek bar
  shows in a lighter line what the browser loads from where the video stands (the rallies in yellow on it, as in the review's video, brighter where loaded), and in a playlist only what it holds of
  the clips to play: on a fast network it loads up to 70 s past each one, which the player jumps over (what it loaded
  once elsewhere may be gone). Read every 0.5 s and at each jump (`video.buffered`). Chromium reports
  each loaded byte at its share of the file, off by up to 65 s on the copies, read back through each file's own index
  (a point every 10 s, `web.frames_index`), beside the exact seconds where each copy stood: the playing copy's range
  around it ends at the lesser reading; the hidden copy's own downloads are told by growing while it stands there and
  starting, read back, at its keyframe (`seekBar.isDownload`). Against the bytes the network delivered (headless Chrome,
  on the host and locally, 720p and AV1 copies (the AV1 one made until 11 Dec), early and late in the match, plain play and jumps, playlists of rallies
  and of touches): each part within 1 s of what is loaded; loaded parts drawn late or short in 3-13% of samples, up to 5 s.
- "Vidéo augmentée" (`Watch/Overlay.tsx`, `helpers/overlay.ts`; on unless turned off, kept in the browser) draws on the
  video what the pipeline knows, as the films show it: the ball's trail over its last 0.5 s, as long as the ball is
  fast, warm with a soft glow; the score in the upper left corner as the films' timing tower (`Tower`: teams, points,
  set; the point just won gold 1.5 s; on a narrow video the teams' colours alone; the playlist's title goes below it);
  and a card in the lower left corner ("Signaler" and the court's inset hold the others) for each measured serve's
  speed (with a gauge) and attack's speed (with a gauge, its height and "Détente" below when measured), else its
  height ("Détente" below when measured), from the serve's hit plus 0.15 s or the attack's hit, until the next card,
  2.4 s at most (`statCards`). The films' card (`film.telemetry`): slanted dark panel, red edge, the number slamming in
  (`outBack`) and counting up to gold over 0.55 s, sized by the picture's width (`cqw`) up to 80rem: in full screen on a
  1920 px screen two thirds of the whole width's size (the owner, 15 Nov: that too big, 56rem too small), placed on the picture, not its black
  bars. All on the video's clock: paused,
  it shows that moment. Names at each touch were tried and dropped (the owner, 15 Nov). A close call (`web.line_calls`, in data.js; `helpers/lineCall.ts`, 15 Nov; on the hosted video, 16 Nov: its bounce
  held 2 s while the camera closes in 5x on the ball: [hosting.md](hosting.md)):
  a rally ending on the ball landing (its first bounce, within 2.5 s: 31 calls on the seven matches for 22 on its last one, 2 of them another ball's, 26 Dec) within 0.4 m
  of a line on the other side from its last touch, or any such landing the
  review marks as a wrong call, zooms 2.5 times on the bounce (from 0.6 s before it to 2.2 s after, where the ball is seen
  then: `framing.bounces`, in the camera, so cut into the copies since 16 Nov and shown with "Vidéo augmentée" off too) and,
  with it on, shows "Dedans" or "Dehors" at the bottom's middle (its right corner on a narrow video) for 2.4 s, on the
  measured numbers' card (its slanted panel, a green or red stripe, the line told against above the word where the
  measure agrees; the drawing of the mark seen from above dropped, 16 Nov: the video itself shows the ball), and "Erreur
  d'arbitrage" in gold on a wrong call. In or out is told by who won
  the point (the other team on a wrong call), not by the measure: the line is named only where it says the same, and a close
  landing where it does not is left out (13 of the 17 landings within 0.5 m on the three matches agreed). 4, 0 and 5 calls
  on the three matches, the Le Haillan wrong call (an attack called in, 0.92 m out) among them. The films show it too.
  A playing fault the review tells (`fault`: the net touched, the centre line, a rotation) has the same card from its
  moment (the owner, 10 Dec: the picture rarely tells it): "Faute de jeu" in red under its player's name, their team's
  without one (`Fault`, `callAt`). A canvas in the video's box, drawn by the zoom's loop for the frame
  on screen (`requestVideoFrameCallback`), so it moves with the zoom. `video.js` (`ball.js` until 16 Nov) holds the ball's place by each frame's
  real seconds (`web.ball_track`, `ball_path.frame_times`): the camera drops 5 to 10 frames a match, a frame's number then
  runs up to 45 ms off the video, one to two balls for a fast one, and the hosted copies play 50 frames a second at most (25 until 11 Dec) on the
  source's timeline. A place every 0.08 s, and the frames between where a straight line would miss the ball by 0.004 of
  the picture's width, the corners at touches: on the Avia match a line between the 0.08 s places alone misses it by
  2.6 px in 4K at the median but 60 at the 99th percentile; the corners add 11% of places (`ball.js` 246 to 305 KB, 80
  to 93 compressed; with the camera, 543 KB, 165 compressed). Seen on paused frames of its 720p copy at 114 s, 2658 s and 4434 s: the trail ends behind the ball.
- What plays is listed under the player (`Watch/RallyCards.tsx`, `useWatchList.ts`): the set's rallies, or while other
  moments play (a number, a chart, a trophy...) one card per moment, its touch lit among its rally's letters, under the
  playlist's title. The bar under the player names what plays and counts it ("3 sur 10"); the video carries that title
  only where the bar is out of sight (full screen, a short window). The one playing stands out, kept in view; a card plays from it. On a phone it stands
  under the player's controls, in the sheet too. In full screen, where the bar under the player is out of sight, the
  control bar adds previous and next, and "Liste" opens the same list over the picture (`Watch/WatchPanel.tsx`); on a
  phone held upright the bar's buttons take two rows, previous, play, next, the list and full screen on the first.
- In full screen the video takes the whole screen's height, its control bar over the picture's bottom on a shade, as
  YouTube's (`Watch/useAutoHide.ts`): still for 3 s while it plays, the bar, the title over the video, Signaler,
  Dézoomer and the mouse's cursor fade; a move or a key brings them back, a menu, a dialog, the list or the mouse on the
  bar keeps them. A touch on the video shows them, or hides them when shown (play from the bar); a click still plays or
  pauses. The replay in the corner rises over the bar while it shows.
- Full screen's "Disposition" (`Watch/LayoutMenu.tsx`, kept in the browser) shows the video alone, the court's replay
  beside it (under it on a screen held upright) or in its bottom right corner. The page's own replay moves there, its
  2D/3D/TV choice and 3D view kept, dark as the video around it; only full screen has a layout (the `multi-view-layout`
  branch's resizable four views were too complex).
- Beside it, the court seen from above follows the play: the players, the ball with a trail as long
  as it is fast, and a ring around the player touching it. Above it a bar with the teams' colours and the 2D/3D/TV
  choice: the bar under the player tells the rally and its last touch, which the court shows over its view in full
  screen only (and a timeout where there is no video to show it).
- Each player keeps one mark for the whole match: their number, then once named their jersey number, or without one
  their initials, two letters at most (the second when two teammates without a jersey share the first; look-alike
  names share theirs: the owner's call, 10 Dec); a "Joueur 10", the name a card gets from its number alone, shows 10.
- **3D view:** a switch turns the court into a 3D scene to turn around with the pointer (three.js, in
  its own `scene3d.js` loaded only then):
  - the players as figures jumping to attack and block, each with their hair (colour, and short, mid-length, a ponytail
    or long; never bald: hair the picture does not show is short and black) and skin guessed from their card's picture (`likeness.py`: a human-parsing model, SegFormer trained on
    ATR, MIT licence, downloaded on first use; [benchmark](../benchmarks/likeness/README.md)), a man's or a woman's figure
    and the hair colour (or bald) as set in the review's Names tab (a woman's short hair drawn as a long bob, to mid-neck); only on a page with the video (the review, a local one, the hosted one behind its password):
    elsewhere made-up looks;
  - the ball's height reconstructed, each flight rising as high as gravity requires for its duration,
    and over the net when it crosses it, each touch at a typical height for its action;
  - "Voir en VR" (in the 3D view, not TV, where the browser offers `immersive-vr`: Quest Browser, Chrome or Edge with a PC
    headset, Safari on Vision Pro) puts the scene in a headset (WebXR, `scene.enterVr`), standing at the side line, the eyes at
    the figures' (1.39 m, whatever the viewer's height, measured at the first pose). One moves as in Half-Life: Alyx:
    the left stick pushed forward throws a dotted arc from the left hand, blue where it lands on the floor, red on a
    wall or near one, and released blinks the viewer there (a 0.1 s fade out and in); the right stick snaps 45° turns
    around the head. The video's controls ride the
    left hand (`scene3d/vrPanel.ts`: previous and next rally, 10 s back and forward, play and pause, the timeline and
    time, from `VrControls` in `Scene3D.tsx`), the right hand's ray lighting the button the trigger presses; the trigger
    elsewhere plays and pauses. The hover tip hidden, the orbit and camera back on leaving. The page's loops take
    their frames from the headset meanwhile (`lib/frames.ts`: a browser may hold the window's back). It draws in the
    plain `XRWebGLLayer`, never a projection layer (Brave on a PC headset sends those no frame), and leaves VR with an
    error when the headset sends no frame in 5 s. WebXR needs HTTPS or localhost: a standalone headset only on the hosted
    page.

## Mon match and L'histoire du match

"Mon match", the first section under the score (the owner, 10 Dec: the page is the players' first, on their phone): the
viewer who said who they are ("Who the viewer is", below) sees what they did, their touches
to replay, their best points, their run on serve, who sets whom and their card to save. "Copier mon lien" copies the
page's address with the player in it (`?me=KEY#mine`, `lib/me.ts` `myLink`): opened, the page shows their "Mon match",
their name picked and kept on the device unless it has another (a player the match has no more falls back on the
device's); hosted pages only, never the review's preview nor a page on the disk. Their measures: the fastest
serve and the median speed (from 3), the fastest attack and its median speed (from 5: spikes and tips mix), the median hitting height and the median "Détente" (from 5 measured jumps), each median named so on the page (the owner, 15 Nov: a plain number reads as a best). "L'histoire du
match": the score gap rally by rally, a few plain sentences per set and the key moments (runs of 5 points,
deficits of 4 caught up, set points saved, the longest rally, a timeout after 3 points in a row against its team that
wins it 4 of the next 6), each replaying; the timeouts (`timeouts.py`, the review's) as dashed lines on the curve, each
replaying the 6 points after it. Both follow the set filter. A set is played to 25, the fifth to 15, as one whose given score
ends at 15 (`targetOf`, `helpers/plays.ts`): set points, late ties (from 5 short of it) and points when it counts follow it in
the story, the commentary, the strengths, "Mon match", the voice and the films (`points.target`); a recording cut short stays a
set to 25, and its last point wins neither the set nor the match (`endsSet`, `points.ends_set`).

"Mon match" also shows a "Ma saison" link to the list's Saison tab on that player, shown only when
the list holds a season for their team (`SeasonLink`, read from `matches.js`, or `/matches.json` in the review) and the
browser holds the video password's key.

## Les exercices and Ma saison

The drills (`components/Drills/helpers/drills.ts`, texts in `drills.items`, all listed on the list's Apprendre tab): 2-3 per skill the coach's corner names
(serve, reception, set, attack, block, defence, free balls, faults, balls left), each with the fewest players it needs,
a short how-to, its key point (a lit box) and a court diagram (players, the feeder, the balls dashed, the runs, the targets).
Five are done alone at home (`home`: a serve toss, digs, sets and hits against a wall, block steps along it): "Seul, à la
maison" on their card, a room with its wall in place of the court (in metres, drawn 3 times bigger). Four more, "Physique"
(`fitness`, at home, without a ball: one-leg balance against sprains, jump landings, the shoulder's Y-T-W, plank), have
no diagram: an icon in its place beside other cards, nothing on a phone's one column. A card's key point sits at its foot,
level with the cards beside it.
The diagram plays the drill while a mouse is over its card (not with reduced motion) or from its play button, a tap on a phone:
the ball flies each path in turn and the players run theirs, a run with the ball it meets, or just before the ball it
starts (`helpers/motion.ts`'s `beats`), in a loop. The coach's
"what cost the most points" cards open them from their last row (`DrillsButton`'s `row`), "Ma saison"'s goals from a button; written by Claude, checked by the owner (6 Dec).

The list's Saison tab shows only with the video password's key (`Matches.tsx`: a stored key, checked with a request to up to
3 matches' `video/`, `keyOpens`; a refused key hides it). Without it, a lock button in the list's header, named after what
it opens ("Saison · Équipes"), asks the
password (`ListUnlock`), kept for the whole site as a match page keeps it, and opens the tab. So does the list's Équipes
tab (the owner, 12 Dec: online too, logged in only, edited in the app only): the club's teams as the app's "Équipes" has
them, a chip per team, a card per player (picture, name, number, other teams; `OnlineTeams.tsx`, the card shared with the
app's, `SquadCard.tsx`), from `teams/video/teams.json` and its `players/` pictures, named by their content
(`matches.write_teams`). That folder goes up with a video's upload, as it stands in the app then, and only to a server
guarding it (`protected`; `docs/nginx.conf` guards any folder's `video/`); none in an export nor on a host without a
server. Tried on a local server with nginx's rule, not on the owner's. Its "Ma saison" card, for the player picked (remembered by name
or jersey, `lib/mySeason.ts`, from "Mon match" too): their match pages' strengths added up over the season (2 at most), a tile per measure (points per set, winning attacks,
serve and attack speed, hitting height, jump, hit timing), its last value, the change from the match before (none for the timing: neither
way is better), a line through the matches
(a dot's match and value on hover or focus), the speeds' and the jump's record; then at most two goals to aim at (`goals`), on winning attacks, serve speed and jump: back to
the season's best what fell from it by more than usual (10 points, 5 km/h, 5 cm), else one next step (to the next 5), each with its drills. It replaced the list of every player's season (6 Dec): anyone can pick any player. The per-match
numbers stay public on each match page.

## Apprendre: le quiz and the drills

The match list's "Apprendre" tab (`#apprendre`, the old `#quiz` sends there; online only, and in the Site tab's
"Aperçu": the app's list is for the work on the matches) holds the quiz, then every drill (`DrillList`): small chips by skill ("Tous" first; a skill with nothing to show leaves
unless picked) filter them, grouped by skill under "Tous" (a title per skill, the chips' name, with its count); on one
line under them a "Vous êtes" menu (Peu importe, Seul, 2 to 5) keeps those needing no more players, an "À la maison"
toggle those done at home (then in one list, each card's chip naming its skill), and the diagrams' legend.

The matches tab has chips by the club's teams (`club.json`'s, those with a match in the list), when it has two or more:
the pick is kept in the browser (`TeamMatches`).

The ball, wherever it is drawn (the 3D court, the replay from above, the court charts' landings, the drills), looks like a
Molten match ball: its panels twist around it, white, red and green (`lib/molten.ts`'s `moltenAt`, the 3D ball's skin; the
2D views draw it once, seen as the brand's pictures show it, `moltenPicture`). The 3D court's roof beams show only to a
camera under the roof (`underRoof`): the quiz's high camera stands above it, where the beams crossed the court.

The quiz, a game to learn the game on no match's data (`components/Game`): four themes, each a match of eight points (`helpers/scenes.ts`, each round scripted then drawn on the 3D court,
`helpers/play.ts`), for a leisure team's textbook system. Each theme has its colour (its touch's on the match page) on its
card (a tile with a "Jouer" button), its play's progress bar and its results; a card shows its stars and its best (a
trophy), the stars won over all themes beside the title. A right answer is our point, a miss the opponents': the match's score is on the court and on the
gym's board, the last question is announced ("Balle de match" when it can decide or tie, else "Dernier point"), and 4-4 goes
to a ninth, deciding one. In play, the court carries the game's head-up display: back, the score, the streak, the sounds'
mute, the question, then the outcome (Bien joué / Raté) in its place; the answers sit in thick buttons under it. The results
tell the match won or lost, count the points up, pop the stars and name a new record.
A point won, the team gathers and cheers, the camera moving in (`referee.ts`'s `cheerView`), the first referee pointing to
its side; a match won brings confetti (`Confetti.tsx`; neither with reduced motion). The sounds (whistle, ball, crowd) are
made in the browser (`helpers/sounds.ts`, no file), the mute kept in it (`game-muted`).
On a phone (narrower than 640 px, or under 500 px high) the game takes the whole screen (`.game-screen` in `index.css`): the court
fills it above the answers, or beside them with the phone turned. An upright court keeps its sidelines in at the full width
(`fit` in `GameScene.tsx` widens the camera's field, no higher camera: it would show the hall's beams); turned, it is biggest.

- Défense, Réception, Couverture: the play drops into slow motion (seen from behind our team), "Vous" over one of our
  players; a tap on the floor makes them run there (`floorAt`), another changes their mind, and where they stand when the ball
  arrives answers. The 10 s to the opponents' hit run faster once they are placed (`PLACED_S`). Within 1.5 m of the textbook's spot it is
  right: the ball comes to them and the team counters; else it falls on the spot, shown on the floor, and the team turns on
  them as in a cartoon (`Clip.missed`; the scene's `mood` and `faces`): red faces under a frown, a vein throbbing over each
  head, fists shaken, feet stamped, a finger pointed; the player small, a hand behind the head, under a drop of sweat.
  Spots: the
  perimeter defence of "Placement en défense" (`spots.perimeter`, `defense.py`'s), reception by the three back-row
  players in a line 6 m off the net, the setter and the other front players at the net (out of the passers' way), cover
  around the hitter. A game gives each spot once before one comes back, never the same player twice in a row. The player starts 2.5 to 3.5 m from
  the spot: staying put never answers, and no tap before the time is a miss.
- Règles: two answers, 8 s: a ball on a line (in, on it, out, seen from outside the court), touches (three, four, the block
  and three), a back-row attack (from behind the 3 m line or not), positions at the serve (`spots.overlap`, shirts'
  numbers shown), a block-out (the camera behind the block, the ball off its hands then out, or missed then out). All
  five topics come before one comes back, never one twice in a row. The answer given, the referee whistles, points to a team
  and makes the rules' signal (`helpers/referee.ts`), then the key moment plays again in slow motion: the feet it is about
  marked, the touches numbered.

Points: 100 for right (a spot: 100 within 1 m, 70 to 1.5 m, 30 to 2.5 m), up to 50 more for a quick answer, ×2 from three
right in a row, ×3 from five (`helpers/score.ts`); a star for the match won, two from 6 right, three for 8; each theme's best stays in the browser
(`game-best`). Each answer says why in a line. The list loads `scene3d.js` as the match pages do: the shared copy its meta
names (`matches.build`).

## Les trophées

Awards for what players did well, never for faults, from a minimum so that none goes to next to nothing;
a tie shares one. Each replays its moments. Most touches, winning attacks, winning blocks, aces, digs, sets
and perfect receptions, the longest run on serve, the fastest serve, the fastest attack ("Le Canon", from 5 measured), the highest jump ("Le Ressort", from 5
measured jumps; each speed and jump trophy a record, the best single value: the owner, 15 Nov; the review asks to confirm each record;
a reading far from its player's others or from everyone's is left out of the whole page, trophies and cards included: `web.unlikely`), the setter and attacker with the most winning attacks, and the longest rally.

## Mode TV

The view's "TV" switch films the match like a broadcast, in a 3D model of the first match's gym, with no footage, so the
whole match can be public without anyone's consent. "Regarder le match" plays every rally of the set shown, one after another.

- **Ball:** after a rally's last touch in the air (half the rallies: no floor contact seen), it falls to the floor: a point
  into the other court (an attack 5 m past the net in 0.5 s, a block 1.5 m, a serve 6 m), an attack or serve fault past
  the end line, a ball in the net straight down, else on 1.5 m the way it came (`flight.fallAfter`). Each flight is an arc under gravity between two touches, each touch placed in 3D where the path best matches
  the ball in the video (`ball3d.py`, `ball3d.js` on the page, loaded with the 3D view). It needs the camera's lens: without
  it, typical heights per action stay. `benchmarks/ball3d/bench.py` scores it. The net's height, asked at the import ("Hauteur
  du filet", the last match's at first, teams.json's `net`), is the lowest attack height shown; a match where over a quarter
  of the flights cross the net under its top (`ball3d.court_off`: a court placed wrong) shows no 3D, speed, height or jump.
- **Director** (`Watch/helpers/director.ts`, a function of the time alone, so pausing and jumping just work): behind the
  server, then a wide shot following the ball, a cut to the net's side from each set to the attack.
- **Players** (`Watch/helpers/pose.ts`, in the plain 3D view too): they run as fast as the tracking says and make each
  action's gesture around its real contact: jumping to the ball's height (an attack with its jump measured, `air`, from its
  real takeoff to its real landing), lunging up to 1.2 m towards it when it is within 2.5 m. The gestures are
  illustrative, not the player's own technique. A serve starts in the server's hand. Knees bend with the crouch and the run
  (two-bone legs, feet flat, `scene.ts`), elbows with each gesture (`Arm.bend`: cocked before an attack or a serve, the
  hands' bend of a set), arms swing bent while running, waiting players bob in their ready stance, and heads look at the
  ball. Cartoon look, lit as a hall: figures and ball take the soft light of a room (`RoomEnvironment`, on their own
  materials only: the hall keeps its colours), round soft shadows, and a panelled ball spinning with its flight.
- **Replays:** in the real pauses between rallies, slowed down, through the eyes of who scored: aces, winning blocks, attacks
  ending a long rally or a set, and one winning attack in four otherwise.
- **Commentary** (`Watch/helpers/commentary.ts`): generated from the touches, in French then English, shown as captions, naming who
  did something, who scored and who gave a point away; in the coach's fault playlists too, whose clips name their players
  as every playlist does (the owner, 28 Nov: the video shows them anyway).
- **Voice:** a script for speech (`speech.py`), in French, calling every named touch, in full when there is room before the next and
  else by the player's name, each a different way from the last of its kind (`Ways`), the score saying who took the lead,
  levelled or pulled away. Between rallies, once the end is said and before the next serve, a remark (`Story`): a set's
  summary, a comeback, a streak's end, a player's milestone (second ace, fifth attack point), the match's fastest serve or
  attack, a streak, the longest rally; a welcome, a goodbye, and each timeout. A joke now and then (at most every 8 rallies
  and once per timeout, never twice in a match, never naming a player): about 15 a match. A line is written as the page
  shows it ("ace", figures, "km/h") and spelled for the voice; the index keeps those words, which the TV view shows in French
  with the recorded voice (the page's own lines otherwise). Spoken by a voice generated on this machine: Kokoro,
  the SIWIS voice at 1.2 times its speed. Heard with the video and the court's replay in any view, by the microphone of the
  video's bar (`Commentary.tsx`): on at first where the match's recorded voice speaks the page's language, the choice kept in
  the browser; the match's sound drops to 30% under each line, back after 0.8 s of silence (the player's loop sets the volume,
  `setUnder`). Muting the video mutes it. iPhones ignore a video's volume: no ducking there (Web Audio on the
  video would need it served with CORS). `uv run --group voice python -m volleyball_stats.voice outputs/matches/MATCH` makes the audio missing
  in `outputs/matches/MATCH/voice/` (`spoken.json` there spells names for it, never committed), from the review's page, else the built one;
  each upload runs it first. A build keeps the lines still true of the match. Without audio, or in English, the browser's voice.

## Le coin du coach

Team by team, following the set filter. Advice for the team: no player is named for a fault or a weak number, but in
the reception and defence placements and the attack jump (the owner's call).

- what cost the team the most points (each lost rally goes to one cause: its own last touch's fault, on the teammate's
  touch the review puts it on when it does, or the other team's last touch scoring), with the other team's count and a tip;
- who sets whom: each setter from 5 sets and who attacks right after, the winners in green;
- "Le saut d'attaque": each attacker with 5 jumps measured on a teammate's set (`jumps.py`, `benchmarks/jumps`) and a
  tip from their medians: jump later (the contact 120 ms or more past the flight's top) or earlier (as much before it),
  up rather than forward (carried over 0.8 m towards the net); the row replays those attacks. No run-up tip: a player's
  run-up changes too much from one match to the next (the owner's call, 7 Nov);
- "Placement en réception": a reception system with 3 receivers and, if picked, a player. One card, its court showing
  the system's receiving spots (green dots) and the zone at the net where the other three stand. At each serve with the
  six players seen (`web.received`, their places at the hit), the three nearest the net stay there and the others go to
  the spots by the least total distance (`reception.receivers`). With a player, each spot they took from 3 serves adds
  their usual place and an arrow, and their place at the net a dot alone; the card replays the serves they stood 1 m
  off a spot. The systems differ by the middle receiver's depth only, the side ones where the owner's team stood on 2
  Nov, centred (5.5 m off the net, 2.5 m aside): as deep as them in a line, 1 m deeper in an arc (theirs), 2 m in a V.
  Sources give shapes, not depths: those depend on the serve expected; the owner's team stood 0.3 m deeper against the
  fastest third of serves. A depth picker moves the receivers 1 m shorter or deeper, kept out of the 1.5 m by the net
  and the last metre before the end line, where few serves land (`reception.deeper`).
- "Placement en défense": a defence system, the setter's position (at 2, the team's, or at 3) and, if picked, a player
  (nobody at first). A card per side the other team attacks from (left, middle, right) and block (one blocker, then
  two), its court showing the attacker 1 m off the net, 3 m aside or in the middle (`defense.ATTACKERS`), and every
  position's spot in the system against them (green dots, numbered, `defense.table`). With a player, each position they
  defended there from 3 attacks adds their usual place at the hit (a dot in the team's colour, numbered too) and an
  arrow to its spot where the two dots part; the card replays the attacks they stood 1 m off. The systems: the perimeter
  the owner's team plays (its corners 2 m inside the sidelines 6 m off the net, 6 at 7 m: the owner's), Laëtitia's
  version of it (a teammate's diagrams: the block inside the attacker, the off-blocker in the middle short, the line
  digger deep on the line, the cross digger forward, 6 deep toward the cross), the middle up and the rotation (AVCA's
  descriptions, distances approximate). At each attack, the players within 1.2 m of the net make a single block (by 3,
  the middle, the setter at 2; the page swaps it with the outside on the attack's side, who then blocks, the setter at 3
  covering behind) or a double one (3 and 2, or 4 and 3) in front of the attacker; the perimeter's spots go to the
  defenders by the least total distance: a position is the perimeter spot defended, not the rotation's, the same in
  every system, which moves its spot only. `benchmarks/defense/bench.py` scores the systems.

## Statistics

The "Statistiques" table gives, team by team, each player's and the whole team's, one view of its columns at a time,
picked above it (`Stats/PlayersTable.tsx`): on a computer "Vue d'ensemble" first (time, touches, points, faults, "Mesures", "Points forts"),
then a view per action and "Tout", the whole table; a phone has a view per group, "Bilan" (the one it opens on), "Points forts"
and "Mesures" first.

- touches;
- serves: aces (nobody touches it, or the first receiver loses it with no touch after) and faults;
- receptions and digs: faults (an ace counts against the receiver nearest to where it landed; one the review says nobody
  missed counts in the team's total only, so the rows do not add up to it), and those after which the team did not attack;
- sets: attacked right after, assists (a teammate's winning attack right after), faults;
- attacks: winning, faults, blocked for a point (not a fault of the attacker, nor in their faults: the block won it);
- free balls: faults;
- a fault the review puts on a teammate's earlier touch (a bad set, a bad reception: [review.md](review.md), "Stats") counts in
  that touch's faults and not in its own touch's: an attack lost on a bad set is the setter's fault;
- blocks;
- "Bilan": points and faults. "Entre deux" (the balls that landed in untouched within 2.5 m of two teammates about as
  close as each other, or that the review says two players let fall) is counted (`between.ts`), its column taken off on
  1 Nov for now.

Its "Mesures" group (`helpers/measures.ts`; "Mon match" and "Ma saison" read the same) holds the share of attacks won, from 5
attacks, and medians: the serve speed from 3 measured serves, the hitting height, the jump and when the ball is hit against the jump's
top from 5 measured attacks. It replaced on 26 Dec the ratings out of 5 (serve, reception, attack, dig) and "À travailler", a player's largest
gap with the rest of the team, which told of the match and not of the player. From one match to the club's players' next, on the seven
hosted matches (r, 16 to 36 pairs):

| Kept or added | r | Taken off | r |
| --- | --- | --- | --- |
| Hitting height | 0.86 | Attack rating | 0.15 |
| Hit timing | 0.81 | Dig rating | 0.01 |
| Jump | 0.79 | Serve rating | -0.01 |
| Points per set | 0.76 | Reception rating | -0.04 |
| Serve speed | 0.72 | | |
| Winning attacks | 0.53 | | |
| Attack speed | 0.48 | | |

Of 13 things to work on followed to the player's next match, none still showed. The grades themselves stay under the "perfect receptions"
and "tough serves" strengths: a reception is perfect when the next touch is within 1.5 m of the setter's target (1 m off the net, between zones 2
and 3), good within 3 m (`rating`).

Its "Points forts" column lists, the rarest in their team first, two strengths at most, beside the MVP's badge:
the rates at least 20 points above the rest of their team's; how present they are for their time on the court (on every ball,
in defence); how reliable (serve, attack, few faults: 10 points above); tough serves (15 points above); sets followed by an attack (10 points above); assists, winning blocks, points when the score is
high and close, the most points in the team, and playing all around. Each is earned from a minimum, from 5 attempts on each side
for a rate, so a player can have none.

"Mon match" shows the picked player's FIFA-style card, with their picture from the
video (`site/players/`: the clearest moment of their longest stretch on court, 3 wide for 4 tall).

"Sur le terrain" puts the touches on the court from above, each touch a dot in "Toutes les touches", counted by
zone in "Par zone", serves and attacks as arrows in "Services et attaques", the view it opens on (a phone: "Par zone"; `CourtChart/`): the
attacks alone until an action is picked, both together hiding each other over a match; past 40 flights, the players'
marks show on the one pointed at only (a touch screen points at a flight by a first tap, the next replays it; the caption
says so).

Without player tracks, everything counts each side of the net instead of each team.

## Display

- **Team colours:** everything is split by team, in each team's jersey colour. A colour too close to
  the background is outlined in grey; Team 2's changes when the two look alike.
- **The top:** one card (`Header/Header.tsx`): the score as a scoreboard, a row per team (sets won, each set's points, the
  points won directly and on the other team's faults; with a set picked, that set's score), and beside it the video's
  length, the rallies, the time in play and the touches. A phone has the two kinds of points under the scoreboard.
- **Set filter:** with several sets, one filter at the top of the screen shows a single set. Every
  section follows it, and the video's timeline then covers that set only.
- **Who the viewer is** (the owner, 10 Dec): "Qui êtes-vous ?" (`MePicker.tsx`, `lib/me.ts`), their team or their name, a
  tap each, kept on the device ("Personne" forgets it). A phone asks as the page opens, once, after the video's own
  choice ("Passer" skips; never when a personal link, the device or the name given on another match already says who:
  one player bearing it, never by jersey number); a computer does not ask. Its button stays in the bar at the top, the
  player's mark alone on a phone. Every section opens on them and follows a new choice, its own team and player choices
  free after that (`useFollowing`): "Mon match" is theirs, the statistics on their team with their row marked, "Sur le
  terrain" on their team and their touches ("Réinitialiser" shows everyone), "Le coin du coach" on their team with
  their own places in reception and in defence.
- **The bar at the top:** it stays on screen while the page scrolls, with what every section follows (the set filter, who
  the viewer is) and a link to each section, the one on screen marked (`Header/StickyBar.tsx`); on a phone the links
  take a row of their own, scrolling sideways, as do more sets than the first row holds.
- **Phones** (under 640 px): the sections in the same order as on a computer (the owner's, 15 Nov; "Mon match" first, 10 Dec). Something played while the replay is out of sight
  opens the video and court in a sheet from the bottom (`Watch/PlayerSheet.tsx`); "Fermer" stops it, the page where it was.
  The statistics' views are one group of columns each ("Temps" with "Touches"); the score curve
  has a row per set, on one scale; "Sur le terrain" opens on "Par zone". The score bar above the replay puts the set and "Score estimé" on
  a line above the teams, the court's text in full screen names the rally alone, the trophies stand two a
  row.
- **Touch screens** (a coarse pointer): the texts say "Appuyez" where a mouse clicks or hovers (their `touch` versions in
  `locales/`); a tap on a player of the court replay shows their name, the next tap elsewhere hides it. Small controls get a
  tap area of at least 44 px, unseen (the `tap` utility in `index.css`); the curve's rallies and timeouts stay narrow,
  a rally every few pixels.
- **Theme and language:** two menus on the club's band (beside the title without one, `Settings.tsx`): the light, dark,
  automatic (the system's, by default) or Haikyu!! theme (dark in Karasuno's black and orange, `.haikyu` in `index.css`) and French or English, remembered by the browser.
- **Loading:** the players' positions come in one file per 5 minutes (`positions/N.js`), loaded as the replay reaches them, the next one a little ahead; the balls dropped between two players read theirs from `data.js`.

## Change the page

The page is a React + shadcn/ui app in `web/`. Its build is committed in
`src/volleyball_stats/site/`, so processing a match needs no Node.

```bash
cd web
npm ci
npm run dev      # reads web/public/data.js, copied from a built match
npm test
npm run build    # updates src/volleyball_stats/site/ and matches_site/
```

The online files (the page, the list, `scene3d.js`) hold only their own code's styles and texts (`web/online.ts`):
a change of the review (`review-app.js`) or of the app's screens (`app.js`) leaves them byte for byte the same.
