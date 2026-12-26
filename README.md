<div align="center">

**English** · [Français](README.fr.md)

# volleyball-stats

**Per-player volleyball statistics from one camera on the sideline.**

Film a match, let the pipeline find every touch, name the players once:<br>
you get a match page where every number replays its moments.

[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](pyproject.toml)
[![Platform: Linux, Windows, macOS](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS-lightgrey)](docs/setup.md)

<br>

<img src="docs/images/match-page.webp" alt="A match page: the score, the match in numbers and the story of the match, set by set">

</div>

## What you get

From the video of a whole match, with no tagging by hand:

- **Every player's statistics:** serves, receptions, sets, attacks, blocks and digs, with their
  outcomes and faults, speeds, heights and jumps, team by team and set by set.
- **Every moment replayable:** click a number, a dot or a trophy to watch those touches, in the video
  or on an animated court in 2D, 3D or a TV-style broadcast with commentary.
- **The story of the match:** the score gap rally by rally, runs, comebacks and set points saved.
- **Advice for the team:** what cost the most points (naming no one for a fault), who sets whom, the
  attack jump and the placement in reception and defence, and trophies for what players did well.
- **My match:** each player picks their name and sees their own touches, best points and card.
- **A page to share:** static files that open from disk or host anywhere, in French and English, light
  or dark. With no footage by default, so no player shows on video without their consent.
- **Your club's look:** its name, logo, colours and sponsors on every page.
- **No command to learn:** an installer sets it up; importing a match, placing the court, following the analysis and
  updating all happen in the browser.

The only manual step is naming the players: the pipeline groups every touch into identities, a review
page asks about the ones it is unsure of, and you name each player once. A roster suggests the names
of players already seen in earlier matches.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/images/tv-mode.webp" alt="TV mode: a rally rebuilt in 3D in a model of the gym, filmed like a broadcast"><br><b>TV mode:</b> each rally rebuilt in 3D, filmed like a broadcast</td>
    <td width="50%"><img src="docs/images/statistics.webp" alt="The statistics table: each player's playing time, touches, points and faults, their measures and their strengths"><br><b>Statistics:</b> each player's touches and their outcomes</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/court-map.webp" alt="Every touch of the match drawn where it was played on the court"><br><b>On the court:</b> every touch where it was played</td>
    <td width="50%"><img src="docs/images/coach.webp" alt="The coach's corner: what cost the most points, and who sets whom"><br><b>The coach's corner:</b> what to work on, who sets whom</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/placement.webp" alt="Defensive positioning: a player's usual places against the system's ideal spots, for each attack"><br><b>Placement:</b> where a player usually stands, against the ideal spot</td>
    <td width="50%"><img src="docs/images/trophies.webp" alt="The trophies: the best server, attacker, defender and more"><br><b>Trophies:</b> what players did well</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/app.webp" alt="The app: the first steps, two matches to reanalyse, one match being analysed, one waiting for its court, and the buttons to import a match, test the framing, set the club and the gyms and run the diagnostics"><br><b>The app:</b> import a match, follow its analysis, keep every match up to date</td>
    <td width="50%"><img src="docs/images/app-court.webp" alt="Placing the court: a click on each point the small court shows, with a magnifier"><br><b>A new gym:</b> click the court's points once</td>
  </tr>
</table>

Screenshots of a real match, with the players' names hidden; the matches being prepared are staged and the court to place is a drawing.

## How it works

```mermaid
flowchart LR
    A[Film the match] --> I[Import it]
    I --> B[Map the court<br>once per gym]
    B --> C[Run the pipeline]
    C --> D[Review and<br>name the players]
    D --> E[Match page]
```

The pipeline reads the video once and finds the rallies, tracks the ball and its contacts, types each
touch (serve, reception, set, attack, block, dig), tracks the players, splits them into teams, follows
each one through the whole match and keeps the score. Each step is scored against hand labels in
[`benchmarks/`](benchmarks). See [the pipeline](docs/pipeline.md) for the methods and their accuracy.

## Getting started

### 1. Install

You need a computer with a graphics card: an NVIDIA one, or a Mac with an Apple chip (slower).

- **Windows:** download [`volleyball-stats-setup.exe`](https://github.com/josselinbuils/volleyball-stats/releases/latest/download/volleyball-stats-setup.exe) and double-click it. Windows warns once about an
  unsigned file: **More info**, then **Run anyway**.
- **Mac:** download [`volleyball-stats.dmg`](https://github.com/josselinbuils/volleyball-stats/releases/latest/download/volleyball-stats.dmg), drag Volleyball Stats to Applications and open it. macOS blocks
  it once: **Done**, then **System Settings › Privacy & Security**, at the bottom, **Open Anyway**.
- **Linux (Ubuntu, Debian):** in a terminal, paste this line and press Enter:

  ```bash
  curl -LsSf https://raw.githubusercontent.com/josselinbuils/volleyball-stats/main/install.sh | sh
  ```

The first time takes many minutes, then the app opens; it then updates itself. Next time, open "Volleyball Stats": in
Applications on a Mac (closing its window hides it, Quit closes it), on the desktop or in the Start menu on Windows
(closing its window closes it), in the applications menu on Linux. [The download page](https://github.com/josselinbuils/volleyball-stats/releases/latest) shows the warnings in
pictures; installing from a terminal or in WSL2: [Setup](docs/setup.md#install).

To uninstall: **Settings › Apps** or the installer run again on Windows, the **Volleyball Stats** menu › **Uninstall Volleyball Stats…** on a Mac,
`volleyball-stats uninstall` on Linux. Your matches stay unless you ask.

The app's "Diagnostics" button checks the graphics card, the memory, the disk space and the tools, and says what to
fix; it also shows the app's log.

### 2. Film a match

One fixed camera on a sideline, in line with the net, as high as possible (3 m or more) and far enough back to frame
both end lines. Film in 4K (2.7K minimum) at 50 fps with the exposure locked. The app's "Filming a match" shows the
placement and the settings, "Test the framing" checks it. See [Recording](docs/recording.md) for a full setup and the
lens calibration.

### 3. Everything else, in the app

1. **Import a match:** pick the camera's card, name the team on the left at the first rally and the other one.
2. **Check:** the app finds the court in a gym it knows, even with the camera elsewhere; else name its gym, or the
   first time there, click its corners and lines once.
   Check the sides and the court's lines on two pictures, then start the analysis: hours for a 2-hour match.
3. **Review:** once analysed, the match opens in the review. Name each player from their pictures, answer the
   questions about the players it is unsure of, then apply: the match page is rebuilt in seconds.
4. **Reanalyse:** your answers teach the analysis. When matches wait for it (new answers, or a new version of the code),
   "Reanalyse" on the list runs them again, all at once; its "Progress" tab shows what the answers taught.

The list's "Teams" tab keeps each team's players, with their picture and number: add, change or remove them there.

"Club" sets your club's name, logo, colours, teams and sponsors, the same on every page. The match page is in
`outputs/matches/MATCH/site/index.html`. The app's Site tab zips the pages for any host ("Export the site"), or uploads
them to your own server ([setting one up](docs/hosting.md#your-own-server)), the review's "Put online" then. When a new version is out,
the app updates itself while idle.

Developers start it with `uv run stats` (`uv run stats --help` for the others). Each step also has its command, with every option:
[Processing a match](docs/processing.md).

## Documentation

| Guide | What it covers |
| --- | --- |
| [Setup](docs/setup.md) | Requirements, install on Windows, macOS or Linux, processing time and memory |
| [Recording](docs/recording.md) | Camera placement, hardware, settings, lens calibration |
| [Processing a match](docs/processing.md) | Import, court, pipeline, review, page build and hosting, with every option |
| [The match page](docs/match-page.md) | Each section of the page, how each statistic is counted, changing the page |
| [Pipeline](docs/pipeline.md) | Each step's method and benchmark, accuracy, prior art |
| [Literature](docs/literature.md) | Scientific work per pipeline step, with recommendations |

## Development

Clone the repository and run `./install.sh` in it: it keeps your checkout (the app's "Update" then pulls it) and
installs the rest.

```bash
git clone https://github.com/josselinbuils/volleyball-stats && cd volleyball-stats && ./install.sh
uv run pytest -q                                  # Python tests
cd web && npm ci && npm test && npm run build   # the page (Node 22), its build committed
```

Each pipeline step has a benchmark in [`benchmarks/`](benchmarks): change a step, run its benchmark,
compare the numbers before and after.

## Privacy

Published footage, player pictures or datasets require the consent of every filmed player (parents for
minors), opponents included. The page shows no video and no player picture unless asked to.

## License

[AGPL-3.0](LICENSE), so AGPL dependencies such as Ultralytics YOLO and VolleyVision can be reused.
GPL-2.0-only code, such as volleyball_analytics, is incompatible: reference only.
