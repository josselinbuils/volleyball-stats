# Corrections benchmark

Counts the corrections the owner makes in the review (touches to add or remove, types, players, winners) for the current code,
on the reviewed matches. The real folders in `outputs/matches/` are only read; everything is written to
`outputs/benchmarks/corrections/MATCH/` (gitignored, it holds names).

    uv run python benchmarks/corrections/bench.py freeze            # once: truth.json from review/data.js (checked rallies)
    uv run python benchmarks/corrections/bench.py run NAME --order DIR --gesture DIR --unseen DIR  # copy + learn.rerun on the copy, no training (3 min per match)
    uv run python benchmarks/corrections/bench.py run NAME MATCH --ball PATH  # same, with the ball track PATH (a ball.csv) in the copy
    uv run python benchmarks/corrections/bench.py run NAME MATCH --play PATH  # same, with the play model's P(play) (a play.npz) in the copy
    uv run python benchmarks/corrections/bench.py run NAME --no-unseen  # without the touches the ball's track misses or tells twice (`unseen.py`)
    uv run python benchmarks/corrections/bench.py run NAME --caches RUN  # starts from the ball widths and poses RUN read: 466 -> 150 s on the first match, the same output; not after a change to how they are read
    uv run python benchmarks/corrections/bench.py score NAME [--compare OTHER]
    uv run python benchmarks/corrections/bench.py score real        # the real folder, read-only
    uv run python benchmarks/corrections/breakdown.py NAME          # outputs/benchmarks/corrections/breakdown.md
    uv run python benchmarks/corrections/doubts.py MATCH NAME       # the review's doubts on a scored run: their share on a correction

The models a run reads must not have seen its match. Given nothing, it types by the rules (the copy finds no gesture weights), and its
order of who touched the ball and its unseen touches are the code's, fit on every reviewed match: right to compare two runs of the
rules only. Held out, each a folder of weights by match:

    uv run --group bench python benchmarks/attribution/ranker.py MATCH_DIR:VIDEO:COURT_JSON ... --held DIR   # --order DIR
    uv run python -m volleyball_stats.gesture_training outputs/matches/MATCH --force --held DIR              # --gesture DIR (4 min on the 5080 for seven matches already watched, 4 min more each else; may replace the app's weights, as "Apprendre" does)
    uv run python benchmarks/actions/unseen.py RUN --held DIR                                                # --unseen DIR (5 min; RUN made with --no-unseen)

A player renamed in the review after the freeze: `"renames": {"old": "new"}` in `truth.json` (`score` warns of a truth
name no player of the run bears; a run still knowing the old name keeps it).

`score` prints the five "checked" metrics of `learn.from_checked`, then the counts (add, remove, type, player, winner, total, per
rally, rallies at zero) and writes `corrections.json` and `summary.json` beside the run.

Differences from `learn.from_checked`: the truth is the frozen file, and a rally's pipeline winner comes from the window of
`rallies.csv` overlapping the truth rally the most (not the window with the exact same start): reviewed rallies the review split,
merged or moved still find their window. A rally with no window, or no winner on the page and not a redo, counts as a winner to fix.
Touches match within `SAME_S`, in the rally's span with `LEAD_S` before it, as in `from_checked`, but one to one, the nearest
pairs first (`pair`, since 29 Nov): a pipeline touch standing for two truth touches leaves one to add, as the owner would.
Runs scored before that counted it found twice: score both sides of a `--compare` again. Both sides stop at the truth rally's end (`in_rally`): since 18 Nov a checked rally ends with its last action
(`web.closed`), the review's bounces after it kept in the truth (106 on the fourth match) while the pipeline's leave.

A run copies the match folder without what a rerun does not read (films, voice, backups, photos, site, crops, review but data.js)
and runs `learn.rerun` on it with the scratch parent as `--out`. The pipeline writes only inside that folder
(plus ffprobe's frame-times cache in the system temp folder). The copy sees no play model's weights (`playing.weights`): it keeps the
match folder's `play.npz` when it has one, and `benchmarks/rallies/play_run.py` puts a held-out one in. The reviewed matches'
folders hold none (made at their next rerun in the app), so a run of today's code takes `--play PATH`, e.g. the held-out
`runs/play-main/MATCH/play.npz`: without it the play model is off (the run `ctl`, with it: 281 and 351, as `play-main`).
