# Easier for anyone

The plan to make the app usable by people with no computing knowledge, on their own machine: no cloud GPU (too
expensive, the owner's call, 25 Nov). Agreed with the owner on 25 Nov: every item below gets done, in the order chosen
here. **To resume in a new session:** read this file, pick the first step not ticked, read its "Touches", go. Tick a
step only once its "Done when" holds, and add a line to the [log](#log).

Not this plan (dropped 22 Nov, still dropped): a club sending its video for the owner to process, a job queue across
machines, logins and the review on the VPS. Here everyone runs the app on their own computer.

The project's rules apply to every step (CLAUDE.md): UX first, light interface text, fr first then en, every action in
the app, Windows and macOS alike, benchmarks before and after a pipeline change, `benchmarks/online.py` before/after any
Python or page change, commit + push + restart the review once a step is done.

## Where a newcomer stopped (25 Nov), before this plan

| Stage | On 25 Nov | Blocker for a non-tech person | Since |
|---|---|---|---|
| Install | `curl … \| sh` in a terminal; Windows needs WSL2 first (`wsl --install`, reboot, Ubuntu) | terminal, WSL, Homebrew's password prompt | steps 7-8: native Windows, `setup.exe` and the `.dmg` |
| Processing | ~2.5 s of GPU work per second of video on an RTX 5080 (a match ≈ 3.6 h), about twice that on an M4 Pro | nothing keeps the machine awake; a sleep, restart or update loses everything (tracking writes nothing until it ends); no time shown before starting | steps 1-3: kept awake, the time told, a stopped analysis resumed |
| Recording | `recording.md`: placement, settings, fan; lens calibration is a command (`lens calibrate`) | know-how in a doc, a command outside the app | steps 4 and 6: "Calibrer la caméra", "Filmer un match" |
| Framing | discovered at import, after the match | a bad framing costs a whole match | step 5: "Tester le cadrage" |
| Sharing | your own Linux server (root SSH, nginx), or the zip export | a server, or a host to find for the zip | step 9: Netlify, waiting on its client id |
| First run | the list, empty | nothing says what to do first | step 10: "Premiers pas" (built, checked in step 11) |

## Order

1. [Keep the computer awake during a job](#1-keep-the-computer-awake)
2. [Say the time it will take before starting](#2-say-the-time-before-starting)
3. [Resume a stopped analysis](#3-resume-a-stopped-analysis)
4. [Lens calibration in the app, profiles picked by camera](#4-the-lens-without-a-command)
5. [A framing check](#5-a-framing-check)
6. [The recording guide in the app](#6-the-recording-guide-in-the-app)
7. [Native Windows (no WSL)](#7-native-windows)
8. [Installers: Windows and macOS](#8-installers)
9. [Share a match without a server](#9-share-without-a-server)
10. [A guided first run](#10-a-guided-first-run)
11. [A newcomer's test, then the fixes it shows](#11-a-newcomers-test)

Why this order: 1-3 are cheap and protect the hours a slow machine spends (a laptop runs a match overnight); 4-6 stop
a bad recording before it happens; 7-8 are the biggest change (most people are on Windows) and need 1-3 working on
native Windows too; 9 needs nothing before it; 10 comes last because it walks through every screen the steps before
change. Step 0 can happen any time and helps every step: **the owner watches one non-tech friend install and process a
short clip, without helping, and notes where they stop** (waits on the owner; its notes go in the log).

## 1. Keep the computer awake

- [x] Done (26 Nov, `awake.py`), but its sleep test: the owner's PC already holds itself awake
  (`CallNtPowerInformation` shows a request with no job, `powercfg /requests` needs admin), the Mac not tried.

To check: a job runs past the system's sleep delay set to 1 min, the machine awake; ended, the machine sleeps again
(`pmset -g assertions`, `powercfg /requests`).

## 2. Say the time before starting

- [x] Done (26 Nov) on the PC, the Mac's check waiting (`estimate.py`; the measure is the tracking pass alone,
  every stage scaled as it: a Mac's CPU-bound stages may differ, until its first run keeps its own).

To check on the Mac: a first import with `outputs/pipeline_timings.json` removed (kept aside) announces a time within
20% of the real run's.

## 3. Resume a stopped analysis

- [x] Done (26 Nov): `resume.py`, a part every 9600 frames (3 min 12 s at 50 fps) with BoT-SORT's state; checked on a
  100 s cut of the Eysines match (parts of 1600 frames), killed twice then resumed: `ball.csv` and `players.csv` byte
  for byte; again through the app (stopped, killed, "Reprendre"). A whole match's run killed at random, not done
  (4 h a run): the later stages read only these tracks.

## 4. The lens without a command

- [x] Done on the PC (26 Nov): `lens.py`, "Calibrer la caméra" (`CalibrateDialog`), the profile picked by the camera's own
  tags. Waits: the Mac's calibration from the app; whether the Osmo's Wide mode differs in its tags.

## 5. A framing check

- [x] Done (26 Nov): `placement.py`, "Tester le cadrage" on the list (`FramingDialog`), the card's line at import; a
  video only (a photo's 4:3 frame is not the video's); the check at the gym still open:
- At the gym (open, the owner's call): the computer only sees the camera's picture once the card is imported, usually
  after the match. A check there could be (a) the recording guide (step 6) readable on a phone with "what the
  camera's screen must show", judged by eye: hours on top of step 6, but a page online (ask the owner); (b) the
  automatic check in the phone's browser on a screenshot of the camera's live view (DJI Mimo or the like): court.py's
  line snapping ported to JS (opencv.js, ~10 MB), the picture never leaving the phone: several days; (c) the app on a
  laptop at the gym through "Réseau local" (`network.py`): nothing to build, a laptop and one network needed. Sending
  the picture to a server is out (footage of people). Decide after step 11 shows whether framing goes wrong.

## 6. The recording guide in the app

- [x] Done (26 Nov, made generic 27 Nov): "Filmer un match" (`GuideDialog`), on the list and in the framing check

No distance nor gear of the owner's there: those stay in `recording.md`, the long version.

## 7. Native Windows

- [x] Done (26 Nov), but a real upload and backup from Windows itself: checked up to the server, read-only; one
  waits for the owner's go-ahead

Windows itself and WSL2 both stay (the owner's PC runs both), the same speed (525 s against 517 on a 3-minute clip).
What POSIX has and Windows lacks: [setup.md](setup.md#install). Of the audit's points (25 Nov), the one still felt:

13. **ffmpeg's version changes the pixels**: Windows' (winget, 9.1) and WSL2's (Ubuntu, 6.1) gave the same frame with
    12% of its pixels off by up to 9 levels (their scaler changed), CPU and GPU decoding identical on each. The boxes
    moved by about 0.2 px, enough to split one rally in two. So the app brings one version everywhere (step 8), and
    Diagnostics warns of a different one, its download replacing it.

## 8. Installers

- [x] Done (28 Nov; its fresh-account tests dropped by the owner, 6 Dec)

A file to download and double-click, nothing typed.

- Windows: a `setup.exe` (Inno Setup, free) that installs uv, ffmpeg and git where missing (`winget` on Windows 10/11
  when present, else their own installers; no admin rights if possible), the code, the shortcut, then opens the app.
  An `install.ps1` first (the same steps, testable alone), the `.exe` wrapping it.
- macOS: a `.dmg` with `Volleyball Stats.app` that installs on first open without Homebrew if possible (uv's own
  installer, a static ffmpeg build: check its licence; git through the system or none: see below), so no password.
- Git: the app updates with `git pull`. Without git on the machine, update from GitHub's release archive instead;
  decide when there (the sync's `code.json` names a commit: keep that working).
- No code signing (the owner's call, 25 Nov: no Apple Developer Program, no Windows certificate). So the warning
  comes once, at the first install only, and is made easy to pass:
  - The installers stay small and rarely change: they fetch the code, and the app updates itself (`git pull`, or the
    archive) without any warning. On Windows, SmartScreen's reputation is per file: an unchanged `setup.exe` builds it.
  - Windows: SmartScreen's "Windows a protégé votre ordinateur": "Informations complémentaires" then "Exécuter quand
    même". macOS (Sequoia and later, right-click > Open no longer works): open it once, then Réglages Système >
    Confidentialité et sécurité > "Ouvrir quand même". The download page shows each, in screenshots of the real
    dialogs, fr then en.
  - Also on the page, for those at ease with it: one line to paste (`irm … | iex` in PowerShell, `curl … | sh` in
    Terminal): files fetched so carry no "downloaded from the internet" mark, so no warning at all.
  - The `.app` is ad-hoc signed (`codesign -s -`, free: Apple Silicon refuses to run unsigned code at all).
- Where to download: a page with the two buttons (the hosted list's site or GitHub's releases). **Ask the owner before
  putting anything online.**
- Touches: `install.sh`, new `install.ps1`, `packaging/` (Inno Setup script, the `.app`'s bundle), GitHub releases.
- Done when: on a fresh Windows 11 account and a fresh macOS user (no tools installed), the download, the
  double-click and nothing else end on the app's list with Diagnostics all green.

Built (26 Nov), everything but what waits on the owner:
- No git: `updates.py` (the standard library only, run alone before the code is there) puts GitHub's archive of `main`
  in the folder, its commit read from the zip's comment and kept with its files in `.install.json`; the update writes the
  new files and removes those gone upstream. The commits behind come from the branch's Atom feed (GitHub's API limits
  each address: a club's network shares one). The sync's `code.json` and Diagnostics' "code" read that commit
  (`updates.commit`), "Mettre à jour" runs the archive's update.
- ffmpeg 9.1 everywhere the app installs it (`tools.py`, point 13): Gyan's full build on Windows (its `.7z` through
  Windows' `tar`, its `.zip` where that cannot), Martin Riedl's on a Mac (Apple chip and Intel), each file checked by its
  sha256, in `~/.local/share/volleyball-stats/ffmpeg` and first on the PATH at the package's import; Diagnostics offers
  it with the models. Both GPL (x264). Linux (x86-64) and WSL2 get BtbN's 9.1 since 5 Dec, NVENC
  included; Linux on ARM keeps apt's.
- `install.ps1`: uv (its own installer), the code (`updates.py`), `uv sync`, ffmpeg and the models, the launcher
  `~\.local\bin\volleyball-stats.cmd`, then the app (which makes its shortcuts). No admin rights, no git, Windows
  PowerShell 5.1. A 32-bit PowerShell is refused (uv would take a 32-bit Python: no torch). Run again, it brings the code
  up to date, then opens the app; `VOLLEYBALL_STATS_UNINSTALL` removes it (the matches kept unless asked).
- `packaging/windows/setup.iss` (Inno Setup 7): `volleyball-stats-setup.exe`, 2.2 MB, French or English by Windows'
  language, two pages (the app's folder, the matches'; run again they hold the install's own, moved when changed, with a
  button to uninstall): it runs `install.ps1` in a window showing its steps and uv's bars, then the app opens. Its
  uninstaller (Paramètres > Applications) asks whether the matches go too. Two traps met: Setup is 32-bit (its
  PowerShell is taken from `{sysnative}`), and Inno 7's RedirectionGuard, inherited by a setup that is not elevated,
  made uv's links to its Python fail (`RedirectionGuard=no`).
- `install.sh` on a Mac: no Homebrew any more (uv's installer, the archive, ffmpeg from `tools.py`); a git checkout
  keeps the old way. `packaging/macos/build.sh` makes `volleyball-stats.dmg`: an ad-hoc signed `.app` whose first open
  runs `install.sh` in Terminal, its next opens the app. Built on a Mac only.
- `.github/workflows/installers.yml` builds both (by hand only, `workflow_dispatch`, ~1 min), and given a release's tag
  puts them on that GitHub release with its text.
- The download page is that release (`releases/latest`, made 26 Nov as `v1.0`; `v1.4` on 12 Dec, the older ones deleted with the history's rewrite, `v1.5` on 13 Dec, `v1.6` since 24 Dec): its text in
  `packaging/release/release.md` (French then English: the two files, the way past the warning, the one-liners) with
  the real dialogs' screenshots beside it: SmartScreen on the PC (a copy of `setup.exe` marked as downloaded, run with
  `/?` through Explorer, closed on "Ne pas exécuter"), Gatekeeper on macOS 26 on a GitHub runner (the `.dmg` marked as
  downloaded, opened, then Privacy & Security), both in French. The links stay
  `releases/latest/download/volleyball-stats-setup.exe` and `…/volleyball-stats.dmg`; the README points to the page.

Checked on the PC, natively, in a sandboxed profile (`USERPROFILE`, `APPDATA`, `LOCALAPPDATA` elsewhere, the owner's
uv, ffmpeg and git off the PATH), the code from a local archive:
- `setup.exe` silent, to its end: 35 s with uv's cache warm (uv, the archive, the libraries, ffmpeg 9.1, the 7
  models, the launcher); Diagnostics then all green (ffmpeg 9.1, the RTX 5080, the memory, the disk, the models, the
  code, the load).
- The update from GitHub's real archive: the files not on `main` removed with their empty folders.
- The uninstaller: nothing left (the folder, the launcher, ffmpeg, the entry in the installed apps).
- `install.ps1` in a 32-bit PowerShell: refused, nothing installed.

On macOS 26, the runner's Gatekeeper refuses the ad-hoc signed app ("rejected") and shows the dialog: the `.dmg` is
built right, its open past the warning not yet seen.

The fresh Windows 11 account and Mac tests (the download and the double-click to Diagnostics all green) were dropped
(the owner, 6 Dec).

Checked on the PC natively on 28 Nov, in a sandboxed profile, with `setup.exe` v1.2 and then `main`:
- The fresh install, to its end in 50 s with uv's cache warm. The app was running with Diagnostics all green; it had
  `uv-installed`, `.install.json` and the uninstall key.
- `uv run pytest -q` natively: 1198 passed, 53 skipped.
- The update with a library changing: numpy swapped under the running server went through. But every update failed
  with os error 32, the code rewritten: `uv sync` installed the project again, and Windows refuses to replace the
  `stats.exe` the server runs from. Fixed (`0aff367`): the update syncs the libraries only (`--no-install-project`), the
  restart runs `--no-sync` on Windows, and the next start's `uv run` installs the project. Tried: "Mettre à jour" with
  numpy changing gave 200, and the server came back in 1 s.
- `start.ps1`, switched on (`0aff367`): the shortcut (`VERSION` 7) and `install.ps1` open the app through it. A normal
  start, quitting and the update's restart show no message. A broken start (a syntax error in `app.py`) shows the log's
  last lines, and "Recommencer" starts it once fixed. A start while the app runs said it had stopped on an error (the
  running launcher holds `start.log`). Fixed: that start writes its own log. Not tried: an analysis outliving the
  app's quit (no match in the sandbox).
- `install.ps1` run again with the app open: it stopped the app, wrote the new code, synced, and opened the app again.
- The uninstaller, with the app open: it stopped the app. It removed the launcher, uv, uvx, its Pythons, both
  shortcuts and the uninstall key, and emptied uv's cache. It kept `outputs/` (the matches, unless asked).
- A friend's fresh PC failed at the download (GitHub's certificate, fixed by `updates.tls()`); running their `setup.exe`
  again was dropped with the fresh-account tests (the owner, 6 Dec).

On a Mac, later: the app's menu "Désinstaller Volleyball Stats…" (built, not clicked: running it here would have
started a server), with and without the matches' box.

Left from the 28 Nov review, the owner's calls:
- Installs follow every push to `main` within the hour: kept so while the app is in beta (the owner's call, 28 Nov), not
  a `stable` branch nor the releases. So code for a system it has not run on stays switched off until tried there
  (`start.ps1`, written on the Mac, was switched on once tried on the PC). Later, a `stable` branch would be one
  constant (`updates.BRANCH`).
- The Mac's ffmpeg comes from Martin Riedl's site at fixed build ids: checked by sha256, but gone if removed there.
- Installs made before 28 Nov have no `uv-installed`: their uninstall empties uv's cache but keeps uv and its Pythons
  (small; whether the installers brought them cannot be told, and other projects' environments may use them).
- A Mac cannot run the installer again (the `.dmg`'s app opens the app once installed): its repair is the menu's
  uninstall then the `.dmg`, or `install.sh`'s line in Terminal, which repairs the install its launcher names and stops
  while an analysis or an import runs. The code's folder gone, the app offers to reinstall.
- The WSL2 shortcut fails without a word (`start.ps1` is for native Windows).
- The import's compression (`decode.compact`, 4 Dec) runs on NVIDIA's encoder only: a Mac copies the camera's video as
  it is. To try `hevc_videotoolbox` there: import one reviewed match with its flags in `COMPACT` (`-c:v hevc_videotoolbox
  -q:v 50 -tag:v hvc1`, tuned to about 13 Mb/s at 4K), run it, compare its touches with the review's
  (`benchmarks/corrections`) and its speed with the match's length; as good, switch it on in `compact` for VideoToolbox.

To do on Windows, to write and try there: uninstalling while a match is analysed. `install.ps1`'s uninstall stops the app but
not its jobs (`WaitForJobs $dir` right after `StopApp $dir`), and `setup.iss`'s `CurUninstallStepChanged` goes on when its
script failed (it should `Abort`, with a way out when the script keeps failing): both together.

## 9. Share without a server

- [ ] Done: built and checked against a fake Netlify (26 Nov); waits on the owner's Netlify application (its client id
  in `netlify.py`), then the real test below. How it works: [hosting.md](hosting.md#without-a-server-netlify).

The Site tab offers a server-less way: "Publier" puts the matches' pages on a free static host, no server to set up.

- A match's page without the video is small (~14 MB, ~650 files: `outputs/hosted/MATCH/` without `video/`), within
  every free host's limits. The video stays off (a free host has no password: CLAUDE.md's rule on footage), pictures
  only with the players' consent (the same rule as the owner's site).
- The host: Netlify (an OAuth "Se connecter à Netlify" button, the app deploying through its API: no token to paste)
  before Cloudflare Pages (API tokens only). Check its free plan's terms and limits for this use when starting.
  The owner's own server stays as it is, for those who have one.
- Then: the page's link to copy, and a QR code to show at the club.
- Touches: `server.py`, `matches.py` (build into a folder, as the export does), the Site tab (`SiteTab.tsx`), a
  `netlify.py`; the export's code reused.
- Done when: from a new Netlify account, two matches go online from the app alone, update when a match changes
  ("En retard" then "À jour" as with the server), and open on a phone.

## 10. A guided first run

- [ ] Done: built (26 Nov), its "Done when" checked in step 11. "Premiers pas" on the list (`FirstSteps.tsx`,
  `first_steps.py`): the seven steps, each ticked from the files (a club with its teams, the guide opened, a framing
  tested, a match imported, analysed, reviewed, online or exported) and kept in `outputs/first_steps.json` once done;
  only the next one with its line and its button; a cross hides it, a "Premiers pas" button brings it back; gone once
  all are done. The review's first open: "La relecture", its three tabs in a line each and a question as an example
  (`ReviewIntro.tsx`), once.

The first opening walks through it: the club and its teams, the recording guide (step 6), the framing check (step 5),
the import, the analysis (its time, step 2), the review, sharing (step 9). Each screen says only what is next; a
step done is ticked; it stays reachable from the list's menu until every step is done once, then goes.

- The review's first open explains its questions once, in a few words, with one example.
- Touches: the list (`appPanel.tsx` and its screens), the review's first open, locales.
- Done when: a person who has never seen the app goes from the first opening to a shared match without asking
  anything (checked in step 11).

## 11. A newcomer's test

- [ ] Done

The owner gives the download link to one or two non-tech people (a teammate, a parent), watches without helping, notes
where they stop. Each stop becomes a step here, before the order's end.

Their own gym is the other risk: everything is tuned on ASPOM's gym and camera, and the play model is already worse on
the one other match ([state.md](state.md), open item 4). Run their first match's numbers (corrections asked, rallies
found) against ours and say what differs.

## Log

One line per session: date, what was done, what is next.

- 25 Nov: plan written with the owner (costs of a cloud GPU rejected: ~€8 a match). No code signing (owner). Next: step 1.
- 25 Nov: step 7's audit on the owner's PC natively (its findings fixed, but point 13 under step 7): Python pinned to 3.12 and CUDA torch
  on Windows committed; the pipeline runs natively but 67% slower (the pipe, the OCR on the CPU), its outputs differ
  by ffmpeg's version. Next: step 1, step 7's fixes when it comes.
- 26 Nov: step 1 done (`awake.py`): jobs and the review's apply hold the machine awake, the job's screen says when
  it runs on battery. Checked under WSL2 (the holder gone on a normal end, a kill, a lost process) and natively on
  Windows (the thread's state set and released); a real sleep test waits for the Mac and a PC not held awake by
  something else. Next: step 2.
- 26 Nov: step 2 done on the PC (`estimate.py`): a first import times this machine's tracking (~20 s, its own bar,
  `outputs/speed.json`), the card then says the time and the end, "branché et ouvert" on a laptop, too slow past
  24 s a second; Diagnostics gives an hour of match. Checked with no `pipeline_timings.json` on a 2-min clip: 287 s
  announced, 285 s run; the Eysines match 4.28 h announced, 4.21 h run. Waits on the Mac's import. Next: step 3.
- 26 Nov: step 3 done (`resume.py`): the tracking pass keeps a part every 9600 frames (ball positions, player rows,
  BoT-SORT's state and next id), a run started again carries on after the last one, the ball's 16 frames before it read
  again: tracks byte for byte those of a run never stopped (a clip killed twice, then through the app). The card says
  "Arrêté", the time for the rest, "Reprendre"; a user's stop is no failure in the tasks' pill. Found on the way:
  a video cut without re-encoding (frames before its start) had every frame read by index come that many frames early
  (`decode.timestamps`, fixed; the owner's matches have none, the `side_setend` clip 111: its teams benchmark back to the
  README's, side map 3/8 → 8/8, change of ends 0 → 1 found of 1, colour vs side 0.634 → 0.882). Next: step 4.
- 26 Nov: step 4 done on the PC (`lens.py`, `CalibrateDialog`): the import keeps the camera its card's first file
  names (`camera.json`: DJI's, Apple's, Android's, GoPro's tags; model, frame size and rate), the court is fitted with
  that camera's lens: one calibrated here (`outputs/lenses/`) before the shipped profiles (`src/volleyball_stats/lenses/`,
  the Osmo Action 3's in Standard 4K 50), `outputs/lens.json` for matches imported before. "Calibrer la caméra"
  (Diagnostic, and an unknown camera's card) shows the board, picks the video like an import, runs as a job with its
  counted bar, kept at 60% of the frame and 1 px, else what to film again. Court benchmark identical (manual, refine,
  auto); the profile is `outputs/lens.json`'s K and D exactly, the three courts' lens too. A faster board search (on a
  half or quarter frame then refined) was 4-8x faster but moved the lens 10-19 px from the profile (4 px for the same
  search run again): kept the exact one, ~5 min a minute of 4K. Waits: the Mac's calibration from the app; whether the
  Osmo's Wide mode differs in its tags (film a few seconds in Wide). Next: step 5.
- 26 Nov: step 5 done (`placement.py`, `FramingDialog`): "Tester le cadrage" on the list takes a few seconds filmed
  from the planned spot as a job (the picture without the players, its counted bar), finds a stored court
  (`court.find`) or asks the clicks of a new gym (the court dialog's body, `CourtPlacer`) and stores it; the answer is
  the court drawn (a line out of the picture goes on in red on a grey border), what is out (end lines, sidelines, the
  far players' heads at 2.4 m) and what to do (back, turn, tilt, face the net, higher); an import's card says it
  before the analysis when its court could be framed better. The four matches' first 10 s: found alone and OK
  (camera 7.3 m back, 3.9-4.0 m high, on the net's line); side_club (near corners cut): back; shifted Eysines frames:
  left/right end line out → turn left/right, near sideline → tilt down, heads → tilt up, zoomed 1.25 → back; a clip
  shifted 400 px through the app: not found, clicked, left end line out → turn left. The camera's place and the heads
  only with the lens known (a guessed camera said "heads out" on a good picture). Court benchmark identical (manual,
  refine, auto), online state unchanged. Waits: the gym's own check (photo, phone, laptop), after step 11. Next: step 6.
- 26 Nov: step 6 done (`GuideDialog`): "Filmer un match" on the list, and from "Tester le cadrage" (and back): the
  court from above with the camera on the net's line and what it sees, from an end line the stand at 3.6 m strapped to
  a goal post, 6 m back, the fan 80 cm below; five lines; the settings by camera (the Osmo Action 3's grouped by its
  menus, another camera's in general with "Calibrer la caméra"); what to bring as boxes to tick (not kept); once before
  the first match (the card, 2 h at home). Read at 390 px without horizontal scroll, light and dark, and at 1280 px.
  Next: step 7.
- 26 Nov: step 7 done but a real upload and backup from Windows (read-only up to the server): the app and the pipeline
  on Windows itself (`procs.py`, `transfer.py`, `decode.popen`, onnxruntime on the GPU, the encodings, the paths),
  native tests 1,157 pass and 52 skipped, the 3-minute clip in 525 s against WSL2's 517 s, its outputs a rally apart by
  ffmpeg's version; import, stop, run, review, apply and export through the app natively. Next: step 8.
- 26 Nov: step 8 built and checked natively in a sandboxed profile, but the release, the download page and the fresh
  accounts (the owner's): `updates.py` (no git: GitHub's archive and feed), ffmpeg 9.1 brought by the app on Windows and
  macOS (`tools.py`), `install.ps1` and `setup.exe` (Inno Setup), `install.sh` without Homebrew and the `.dmg`'s build
  (not run: a Mac), the workflow building both (not run). `setup.exe` to Diagnostics all green in 35 s, its uninstaller
  leaving nothing.
- 26 Nov: the release `v1.0` with both files is the download page (`packaging/release/`: its text and the real
  SmartScreen and Gatekeeper screenshots); the workflow publishes to a release given its tag; the `.dmg` renamed
  `volleyball-stats.dmg`. Next: the fresh accounts (the owner's).
- 26 Nov: step 9 built (`netlify.py`, `NetlifyCard.tsx`): Netlify's ticket sign-in, the site named after the club, the
  public pages without video built in `outputs/netlify/`, a deploy sending only what Netlify lacks, each match "Pas en
  ligne", "En retard" or "À jour", the link and its QR code, a warning near the free plan's ~20 deploys a month. Two
  real matches published end to end against a fake Netlify (1293 files, both then "À jour"). Next: the owner registers
  the OAuth application, then two matches from a new account and a phone; meanwhile step 10.
- 26 Nov: step 10 built: "Premiers pas" on the list, the review's intro. Checked in a fresh install at phone width,
  light and dark: each step ticks, the next one's button opens its screen (the club, the guide, the framing, the match,
  the Site tab), hide and back. The owner's install has steps 2-7 done, the club's teams not picked yet. Next: step 11 (the owner's).
- 27 Nov, the owner's first test on a fresh Mac (8 GB): the guide made generic (three numbered steps, the settings any
  camera needs); the list's warnings named ("Mémoire", "Espace disque"), memory in GiB (8 GB showed 9); the Mac app
  native (`packaging/macos/app.swift`: its window, its Dock icon, the server living as long as it, `--with-app`),
  dragged from the `.dmg` to Applications and made the shortcut there, none on the desktop; an install without git
  updates itself when idle (`app.auto_update`); the download page and the README in French and English. The new `.dmg`
  waits for a release (the Installers workflow, the owner's).
- 28 Nov, a friend's fresh PC: the download failed on GitHub's certificate (Windows had not its root): `updates.tls()`
  adds certifi's roots to the system's, and `updates.py` run without certifi runs again under uv with it (the released
  `setup.exe` unchanged). The installers' review: run again, they bring the code up to date (a broken install
  repaired); the automatic update asks whether the app is idle right before starting, after the feed's request;
  `start.ps1` written for Windows' shortcut (a failure said), switched on once tried on the PC; the uninstall empties
  uv's cache (most of the room) and removes uv and its Pythons when the installers brought it, and on a Mac the app's
  menu "Désinstaller Volleyball Stats…" runs `stats uninstall` (Linux: `volleyball-stats uninstall`). Next: the PC's
  checks above.
- 28 Nov: the release `v1.2` (`51eb705`): its `setup.exe` repairs when run again (v1.0 and v1.1 skipped the download
  where `.install.json` was); Windows on ARM refused before anything installs (`x64os`); "Linux (Ubuntu, Debian)" on the
  page; the workflow checks `install.ps1` and `start.ps1` parse in Windows PowerShell 5.1 before building, and takes the
  tag through `env:`; `install.ps1` pasted leaves the PowerShell where it was and no temporary folder.
- 28 Nov, step 8's checks on the PC (above). Every Windows update failed on the running `stats.exe`: the update now
  syncs the libraries only. A second start showed an error: it now writes its own log. `start.ps1` is switched on for
  the shortcut and `install.ps1`.
- 28 Nov, the folders (the owner's ask): `setup.exe` installs in `%LOCALAPPDATA%\Programs\Volleyball Stats` and the
  matches in `Documents\Volleyball Stats` (the user's folder when OneDrive keeps Documents), both chosen on two pages of
  a first install; `outputs` and `data` are junctions to the matches' folder (no admin rights, nothing in the Python
  changed). Tried on the PC from the workflow's build in a sandboxed profile, silent (`/DIR=` and `/MATCHES=` with
  spaces): the install, Diagnostics all green, the app's update, `setup.exe` again (the links kept), the uninstaller
  keeping the matches (the code gone, the matches whole) then deleting them (their folder gone). Not seen: the two pages
  themselves (silent runs) and a v1.2 install updated by the new `setup.exe` (its folder kept as Inno keeps it: not run,
  the test would reach the owner's own install, both sharing the AppId). Released as `v1.3` (`9c33332`); the two pages to
  look at on the owner's move of their own install.
- 6 Dec: the fresh-account tests of step 8 (a fresh Windows 11 account, a fresh Mac user, the friend's `setup.exe` run
  again) dropped by the owner.
- 13 Dec, the folders again (the owner's ask: run on an older install, `setup.exe` showed no page): both pages always
  show, a folder changed moves what it holds (`relocate.py`), "Désinstaller…" on the first page when an install is
  there, the last page's button says "Installer". Tried on the PC with a build under another AppId (`/DId=`, so beside
  the owner's own install) in a sandboxed profile, the pages seen and clicked: a first install; run again unchanged; the
  matches moved on D:, to C: and back, into the app's folder and out; the app moved, with its matches or not; a move cut
  off then run again; refused on a folder with other matches or files, and while a job runs; uninstalled from the button
  with and without the matches; installed again over kept ones. The libraries and models were stood in for (those steps
  did not change). `tests/test_relocate.py` cuts the move at each of its steps, here and on Windows' Python. Released as `v1.5`.
- 24 Dec, tried on the PC in sandboxed profiles (real installs, the app's opening stood in for): `install.ps1` run again
  repairs the install its launcher names (it made a second, empty app beside one in another folder), stops while an
  analysis or an import runs, and its launcher reads its folder in UTF-8 (`chcp 65001`: `D:\Été\…` was not found, from
  the shortcut nor typed). `setup.exe` over an install made by `install.ps1` alone opens on its folder, without
  "Désinstaller…" (Windows does not know that one): built and tried, released as `v1.6`. Moving the matches to another
  disk went through a junction found among them and emptied the files it leads to: never through one now
  (`relocate.walk`). `tests/test_install.py` runs `install.ps1` on Windows.
