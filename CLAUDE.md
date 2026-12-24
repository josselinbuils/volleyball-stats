# CLAUDE.md

Automatic per-player volleyball stats from one fixed sideline camera (see README.md): Python
pipeline in `src/volleyball_stats/`, match page in `web/` (React + shadcn/ui), one benchmark per
step in `benchmarks/`. The owner plays at ASPOM Bègles (adult leisure). Their camera: DJI Osmo
Action 3, 4K 50 fps; their processing PC: RTX 5080 under WSL2.

## Rules

- At a session's start, `git fetch`, then warn the owner if the branch is behind its remote. A skill pinned in
  `skills-lock.json` and absent from `.claude/skills/` (its files are ignored, and nothing shows a missing skill):
  restore it with `npx skills install` (Node 22) and tell the owner.
- `README.md` and `README.fr.md`, and the French and English sections of `packaging/release/release.md`, say the same:
  change one, change the other in the same commit (`tests/test_readme.py` compares their sections, pictures, links and
  commands, not their words).
- Explaining a fix or a finding to the owner: short, split as **Problem** / **Fix** / **Result** (a line or two each).
- Speak English with the owner; the page and the review page open in French (fr first, then en, in
  `web/src/locales/`). UX first: understandable by anyone, never traded for performance.
- Interface text stays light (the owner's rule): the fewest words a viewer needs, judged on all they see together, without
  caveats about estimates or remarks on what the interface already shows. Write and shorten so by default, without asking.
- A change done, check that the names around it still fit what they name (titles, buttons, labels, docs, code), and
  propose a new name where one no longer does, e.g. a dialog grown past its title.
- The hosted page has no password: it never carries real footage or player pictures (nor anything cut from them) without every
  player's consent; the names given in the review stay on it (the owner's choice). Footage may go
  online without that consent only behind a password, unreachable by direct link without it. Never
  republish the YouTube clips in `data/benchmarks/`.
- Commit with the personal identity (`Josselin BUILS <josselin.buils@gmail.com>`), never a work email.
- No attribution to Claude in commits, pull requests or releases (the owner's rule, 12 Dec), whatever the tool's defaults say:
  no `Co-Authored-By`, no `Claude-Session`, no "Generated with" line.
- A release (the Installers workflow's) waits for the owner: ask first.
- A fix or feature done: commit it, push it to `main` and restart the review without asking: `uv run stats stop` (it refuses while an apply runs: wait and retry), then start it again on what was open (`curl -s 127.0.0.1:8765/current` names the match, null for the list). A restart is `uv run stats server [NAME]` (the name `/current` gives), with `--with-window` when the running one has it (`ps -o args= -p "$(lsof -ti tcp:8765 -sTCP:LISTEN)"`: started by `stats`, it stops once its window closes): the page is already open. One with `--with-app` (the Mac app's): stop it only, the app starts it again. Only a first start opens it. Start it with the Bash tool's `run_in_background`, in any shell: `[ -n "$ZSH_VERSION" ] && setopt no_bg_nice; uv run stats server` (zsh lowers background jobs' priority, which the jobs it starts would inherit; it refuses to start so). Then check it runs at nice 0: `ps -o ni= -p "$(lsof -ti tcp:8765 -sTCP:LISTEN)"`.
- The owner may be using the app on 8765 while you work: it keeps the pages and the code of its start (`web.built`, 12 Dec: a
  build reached it before its server's code, "Chargement impossible"), but the jobs it starts run what is on disk. Code a job
  would run is left working at each step, or edited in a git worktree (ask first); after a restart, load the list and the review once.
- A test or check done, clean what it made (the owner's rule, 4 Dec: 34 GB of test folders were left on D:): its files
  and folders anywhere (scratchpad, `/tmp`, Windows' `%TEMP%`, D:, test copies of the code or of matches), its test
  servers, background shells and browser tabs; only the review server on 8765 stays. Keep only what the owner asked for.
- No new Python dependency without asking (no scipy: numpy and what is installed).
- The review server binds 127.0.0.1 unless the app's "Réseau local" (off by default, `network.py`) opens it to the
  local network, no code, until it closes or, when asked, at every start (the owner's calls, 16 Nov). `outputs/` (gitignored) holds names of real people
  (`player_names.json`, `roster.json`): never commit it.
- "Le coin du coach" advises the team: it never names a player for a fault or a weak number (the owner's rule), but in
  "Placement en défense", "Placement en réception" and "Le saut d'attaque" (the owner's call, for now). Its text only:
  the clips it plays name their players, as every playlist does (the video shows them anyway; the owner, 28 Nov).
- Benchmark-driven: change a step, run its benchmark, report the numbers before and after.
- The natural action gives the right result (the owner's rule, 5 Dec, after it happened more than once): when the
  obvious action (naming a player by their name, the right answer) gives a wrong result, that is a bug to fix now, never
  a workaround to hand the owner ("empty the name instead"). A fix whose own measures show it worsens something (a card
  pushed out, touches lost) is not done: fix that too or drop it, never accept it in its notes.
- A generic project (the owner's rule): it runs on as many operating systems as it can, at least Windows and macOS as today.
  Nothing relies on one of them: no feature, model or step for a single system or machine. A more optimised pipeline on
  some of them is fine.
- Installs follow `main` within the hour (the owner's call while in beta): code for a system it has not run on (Windows
  written on the Mac, a Mac app built but not opened) ships switched off until tried there, how to try it and switch it
  on in `docs/easier.md`.
- Every action is done in the app (the owner's rule): `uv run stats` (or `install.sh`, or its shortcut) is the
  only command a user types. A new step or command gets its place in the app, for anyone to use without computing knowledge.
- A review question about who touched the ball always offers every player of both teams: the
  touch's team is often wrong. The answer takes the picked player's team.

## Conventions

- Web commands need Node 22 (`web/.nvmrc`): `nvm use` first.
- The shadcn skill's commands run from `web/` (`components.json` is there).
- Format web files with `npx prettier --single-quote --print-width 200` (no config file: the
  defaults restyle everything). Some files already differ; only format the ones you touch.
- Spacing in `web/`: the design system's values only, and coherent: mirror what the neighbouring elements use.
- Anything loaded after the page shows (a fetch, a server's answer, a lazy part) has a placeholder or a loader
  while it comes: never an empty space that fills in later.
- A progress bar moves only with counted work (the owner's rule): a new long step or stage tells its share (frames, rows,
  items, bytes, ffmpeg's time: `jobs.parts`, `every`, `follow`, `ffmpeg`, the review's `shared`), else its bar holds;
  never its time over its last duration. `benchmarks/progress.py` reads a job's log for the stages that held.
- A button starting an async action is disabled with a loader inside while it runs (`Button`'s `busy`, `useRunning`),
  the buttons beside it that would start another disabled too.
- Tooltips in `web/`: `Tip` only, never a `title` (one look everywhere, full screen included; `Tip.test.ts` checks).
  An explanation goes behind `Hint` (an info icon a tap opens too), never on plain text nor around other tips: a touch
  screen has no hover. `Tip tap` for a chip whose click does nothing else.
- Failures in `web/`: `ErrorNote` only (red under what failed, a server's raw words small below it, "Voir le détail" to
  the app's log), its text from `explain` (`lib/errors.ts`), never a raw error code; an action never fails silently
  and nothing waits for good. Confirmations: `ask` (`components/ask.tsx`), never `window.confirm`.
- The page's build is committed in `src/volleyball_stats/site/`: after any `web/` change run
  `npm run build` in `web/` and commit the build with it. It makes the page, `scene3d.js` (three.js)
  that the page loads only when the 3D view is shown, `review-app.js` (the review's screens) that it loads
  only in the review, and in `matches_site/` the list of the hosted matches (`matches.html`, `src/matches.tsx`) with
  `app.js`, the app's screens the review server's list loads (`src/appPanel.tsx`, never hosted).
  The online files are built from their own code only (`web/online.ts`): Tailwind's classes and the locales' texts
  of their import graph, a build reaching an app module (its `LOCAL`) fails; so a review or app change never shows
  the hosted pages late. A new module of the review or the app goes in `LOCAL`; their scripts carry their own sheet.
- Python style: short docstrings, comments only where needed: a deliberate limit is told in one, with its upgrade path,
  no marker before it. Tests in `tests/`, web tests beside their helpers.

## Check a change

```bash
uv run pytest -q
uvx ruff@0.17.8 check --select E9,F63,F7,F82 src tests benchmarks
cd web && npx tsc --noEmit -p . && npm test && npm run build
```

In browser checks mute the videos and check a phone width (no horizontal page scroll).

A change to the Python, the page's data or code: `uv run python benchmarks/online.py before` first, `uv run python
benchmarks/online.py` once done: the matches online must not turn late or changed by themselves (an often-made fault).

## Read when needed

These are not loaded at the start of a session: read the one a task touches.

| For | Read |
|---|---|
| What is next, the weak spots, the owner's plans: start here when asked what to do | [docs/state.md](docs/state.md) |
| Making the app usable by non-tech people (installers, native Windows, resume, sharing): the plan and its log | [docs/easier.md](docs/easier.md) |
| The review: running it, its questions, Match tab, stats rule, the match list, renames | [docs/review.md](docs/review.md) |
| The app (one command, everything else in the browser), importing and running a match, a busy machine, checking the page on the short clips | [docs/running.md](docs/running.md) |
| The server, your own server (nginx), the export, uploads, password, viewers' reports, crawlers, backups, two machines (sync), films, voice | [docs/hosting.md](docs/hosting.md) |
| Sharing on social networks: a picture per match, the endpoint for an AI; what was decided and dropped | [docs/social.md](docs/social.md) |
| Fewer corrections in the review: the harness, what was kept and dropped, the hand-over and what waits on the owner | [docs/corrections_log.md](docs/corrections_log.md) |
| Pipeline changes and their numbers, 1-11 Nov; the page's measures; what was done until 22 Nov (state.md's old numbered items) | [docs/history.md](docs/history.md) |
| Setup, recording, every command and option, the page's sections and stats, each pipeline step | [docs/setup.md](docs/setup.md), [docs/recording.md](docs/recording.md), [docs/processing.md](docs/processing.md), [docs/match-page.md](docs/match-page.md), [docs/pipeline.md](docs/pipeline.md) |
