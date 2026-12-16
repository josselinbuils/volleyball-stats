# Blurred heads benchmark

`volleyball_stats.faces` finds the heads to blur in the clips shared on social networks
([docs/social.md](../../docs/social.md)): the pose model's people (`yolo11m-pose`, AGPL-3.0) with their head from the face
and shoulder keypoints, and the faces of a second detector none of them holds (YuNet 2023mar, MIT, from OpenCV's zoo, a
230 KB download). This benchmark scores them against heads labelled on 4K frames of the club's matches.

## Run

```bash
uv run python benchmarks/faces/frames.py      # once: the frames, cut from the matches' videos (outputs/benchmarks/faces/frames/)
uv run python benchmarks/faces/bench.py       # [--film] [--set MARGIN=0.5 ...] [--show DIR]
```

`frames.py --candidates` also writes the heads a heavier search finds and a sheet a frame, the labeller's starting point.

## Ground truth

[ground_truth/heads.csv](ground_truth/heads.csv), labelled by Claude on 21 frames (three of each of 7 matches: two in
rallies, one between): every head on the frame, its centre and size in the 4K frame's pixels. `player` is a head on a
player of the match (in a box of `players.csv`), `other` anyone else (referee, bench, public, the next match's players
warming up); `ignore` marks people too dark, too far or too hidden to tell, counted neither way. 241 player heads, 354
others, 31 ignored. A first pass, then a review of every head 40 px or wider found labels on a neck, a back or a
duplicate: fixed (and a raised hand, found by the faces on a body below).

Each frame is cut into 9 views a film makes (`film.py`'s warp, rolled up to 5°): three tall 720x1280 at the widest zoom,
two at a mid zoom and two tight on a labelled head, one wide 1920x1080 of the whole frame and one closer. A head is one
when 40% of it is in the view; it is hidden when 80% of its box is in the blurred ellipses. 1,753 heads 12 px or wider in
a view (narrower ones are no one told apart).

## Results (16 Dec, the 5080)

| Found on | Missed from 12 px | Players missed | Blur where no head is | Time a view |
|---|---|---|---|---|
| the film's frame (`--film`) | 413 of 1,753 (23.6%) | 80 of 934 | 0.24% of the picture | 71 ms |
| the 4K frame around the view, 1.5x the film's scale | 97 of 1,753 (5.5%) | 16 of 934 | 0.36% | 91 ms |
| the same, faces on a body dropped (the views drawn again, 1,761 heads) | 96 of 1,761 (5.5%) | 14 of 940 | 0.22% | 96 ms |

The film's frame loses the far heads (a head 15 px wide in the film is 10 px in the model's 1280) and the people the
view's edge cuts. `find_in_view` takes the 4K frame through the film frame's map, 10% wider on each side and 1.5x its
scale: the model sees the people the edge cuts and the far heads bigger.

Kept, each measured on the 4K way:

- `MARGIN` 0.4 of the head's width on each side, not 0.3: 120 heads missed at 0.3, 95 at 0.4, 87 at 0.5 (blur where no
  head is 0.37%, 0.44%, 0.50%).
- YuNet on the frame at half its size: 108 ms a view and 98 missed, against 219 ms and 95 at full size (it ran on the
  CPU, 135 ms of the 219). Without it, 104 missed.
- Half precision for the pose model on CUDA: 15 ms less, the same heads.
- A face YuNet finds alone is dropped on a person's body (below the top 35% of their box, 0.6 of their head's width or
  wider) or wider than 0.35 of the tallest person: the blurred samples showed red shorts and a jersey's number blurred
  as faces in a replay's zoom, and ellipses wider than the player. The same heads missed, 0.31% blur where no head is
  down to 0.22%.
- Not kept: a scale of 2 instead of 1.5 (on the first labels, before their review: 27 heads fewer missed of 191, for
  twice the time and twice the blur where no head is); a scale tied to the video's pixels (at most 1.5x them: 10 heads
  more missed for 16 ms less; at least 1.0x or 1.2x them: more missed, or more than twice the time).

What is still missed, by eye on the views: heads seen from behind or from above (spectators right under the camera,
a player sitting by the scoreboard), heads the frame's bottom edge cuts to their hair, and heads 70-80% covered (a
tilted head in a tight zoom): the misses with a face turned to the camera are of those, mostly hidden. The automatic
mode waits on the clips' own check (a face detector on the finished clip, step 3), which holds back a clip it doubts.
