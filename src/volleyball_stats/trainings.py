"""What keeps a learned model from getting worse, shared by its trainings (the order of who touched, the play model, the
gesture model). A training is judged on a match no weights saw (`settle`): the weights it would replace and the ones
they replaced, kept aside (`keep`), are scored there with it. The ones kept come back when the ones in place clearly
lose to them, and the training replaces nothing when it clearly loses itself. Each verdict is kept for good (`FILE`):
the Progrès tab reads them.
"""

import hashlib
import json
import os
import shutil
import time
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

import numpy as np

from volleyball_stats import decode, files, ranker

# Beside the weights, which the backup shares. Between two machines the newest file wins, so a training made
# on each since their last sync loses one's verdicts; a line a verdict, joined as the viewers' reports are, if it happens.
ROOT = Path(__file__).resolve().parents[2]
FILE = Path("learned") / "trainings.json"
# The weights a training replaced, a folder a model. Outside the shared folder: each machine keeps the ones it replaced.
PREVIOUS = Path("learned_previous")
# Beside a model's weights: what they were trained on, and the matches whose training was refused (not tried again as
# they are).
TRAINED, REFUSED = "trained.json", "refused.json"
# What `settle` calls the weights a training is told from: the ones in place, the ones kept aside.
KNOWN = ("current", "previous")
# How many standard deviations of chance a loss must pass to be clear (one case in forty for two models alike).
Z = 2.0


# A match folder and its video.
Found = Sequence[tuple[Path, Path]]


def sources(match: Path, learns: Callable[[Path], bool]) -> Found:
    """The matches beside `match` (it too) a model `learns` from on this machine, each with its video, which is here and not
    too small for the models to ever run on (`ranker.MIN_HEIGHT`)."""
    found = []
    for source in sorted(match.parent.glob(f"*/{files.SOURCE}")):
        video = ROOT / json.loads(source.read_text(encoding="utf-8"))["video"]
        if video.exists() and learns(source.parent) and not 0 < decode.size(video)[1] < ranker.MIN_HEIGHT:
            found.append((source.parent, video))
    return found


def signature(found: Found, teaches: Callable[[Path], object]) -> dict[str, str]:
    """What each match teaches (`teaches`), by name: any change to it moves it."""
    return {m.name: hashlib.sha256(json.dumps(teaches(m)).encode()).hexdigest()[:16] for m, _ in found}


def trained(folder: Path, made: object) -> dict:
    """What the weights of `folder` were trained on, empty without weights (`made` None)."""
    return {} if made is None else files.read_json(folder / TRAINED, {})


def due(now: dict[str, str], before: dict[str, str], folder: Path, model: str | None = None) -> bool:
    """Whether the matches of `now` (`signature`) are worth a training of the weights of `folder`, which know `before`:
    not when they know them as they are, when one they know is missing here (its video or its review: fewer matches would
    not replace them), nor when the last training on them was refused: of this `model` when given, another one's (its weights
    of before) tells nothing of it."""
    refused = files.read_json(folder / REFUSED, {})
    told = refused.get("matches") if model is None or refused.get("model") == model else None
    return bool(now) and now != before and set(before) <= set(now) and now != told


def rename(outputs: Path, old: str, new: str) -> None:
    """The match `old` known as `new` by the weights in place, by those kept aside and by the trainings refused: a
    match missing under its name stops every training (`due`)."""
    for path in (p for root in ("learned", PREVIOUS) for name in (TRAINED, REFUSED) for p in (outputs / root).glob(f"*/{name}")):
        about = files.read_json(path, {})
        if old in about.get("matches", {}):
            about["matches"][new] = about["matches"].pop(old)
            files.write_text(path, json.dumps(about, indent=1) + "\n")


def refuse(folder: Path, now: dict[str, str], about: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    files.write_text(folder / REFUSED, json.dumps({"matches": now, **about}, indent=1) + "\n")


def held_out(now: dict[str, str], before: dict[str, str]) -> str:
    """The match of `now` to tell a training on, the newest: of those the weights, which know `before`, never saw (only
    there are they told from it), else of those changed since, else of all."""
    return ([m for m in now if m not in before] or [m for m in now if before[m] != now[m]] or list(now))[-1]


def worse(new: Sequence[bool], old: Sequence[bool], block: int = 1) -> bool:
    """Whether `new` clearly loses to `old`, each saying answer by answer, in time order, whether it is right: it has
    fewer right, and by more than chance gives two models alike. The answers go by `block` (a mistake may spoil several
    in a row: a rally's end misplaced is many clips); of the blocks where one does better, `old` wins Z standard
    deviations of as many coin tosses more: never on a handful of answers."""
    if not len(old):
        return False
    gap = np.add.reduceat(np.asarray(old, int) - np.asarray(new, int), np.arange(0, len(old), block))
    lost, won = int((gap > 0).sum()), int((gap < 0).sum())
    return gap.sum() > 0 and lost - won > Z * (lost + won) ** 0.5


def history(outputs: Path) -> list[dict]:
    return files.read_json(outputs / FILE, [])


def previous(outputs: Path, model: str) -> Path:
    """Where the weights a training of `model` replaced are kept."""
    return outputs / PREVIOUS / model


def known(outputs: Path, model: str, folder: Path, about: Callable[[Path], dict], name: str) -> dict[str, Path]:
    """The weights to tell a training from on the match `name`, by their KNOWN name: the ones in place in `folder` when
    they never saw it (`about` gives what a folder's weights were trained on, its `matches`; nothing without weights),
    and then the ones kept aside when they did not either: alone, these would have nothing to come back over."""
    unseen = lambda path: name not in about(path).get("matches", [name])  # noqa: E731
    return {which: path for which, path in zip(KNOWN, (folder, previous(outputs, model))) if unseen(folder) and unseen(path)}


def keep(paths: Iterable[Path], aside: Path) -> None:
    """The weights' files copied to `aside`, in place of the ones kept there."""
    shutil.rmtree(aside, ignore_errors=True)
    aside.mkdir(parents=True)
    for path in paths:
        shutil.copy2(path, aside / path.name)


def restore(aside: Path, folder: Path) -> None:
    """The files kept in `aside` put back in `folder`, as new ones: between two machines the newest weights win."""
    for path in sorted(aside.iterdir()):
        os.utime(path)
        files.replace(path, folder / path.name)
    aside.rmdir()


def settle(
    outputs: Path, model: str, folder: Path, held: str, none: int, right: dict[str, Sequence[bool]], passed: bool, block: int = 1, told: Callable[[str], None] = print
) -> bool:
    """A training's verdict on the match `held`, which no weights saw. `right` says whether each of its answers is
    right, in time order (`worse`), with today's training without that match (`new`), with the weights in place in
    `folder` (`current`) and with the ones kept aside (`previous`), the last two only where they are and never saw it;
    `none` counts those right with no model. The ones kept come back when those in place clearly lose to them. Whether
    the training may replace the weights: it `passed` its own check and does not clearly lose to them. Added to the
    history, each a count."""
    entry = {"time": time.strftime("%Y-%m-%d %H:%M"), "model": model, "held": held, "of": len(right["new"]), "none": none, **{name: int(np.sum(hits)) for name, hits in right.items()}}
    current = right.get("current")
    if current is not None and "previous" in right and worse(current, right["previous"], block):
        restore(previous(outputs, model), folder)
        entry["restored"], current = True, right["previous"]
        told(f"The {model} weights of before are back: {entry['previous']} right of {entry['of']} on {held}, which neither saw, against {entry['current']}.")
    entry["kept"] = bool(passed) and not (current is not None and worse(right["new"], current, block))
    (outputs / FILE).parent.mkdir(parents=True, exist_ok=True)
    files.write_text(outputs / FILE, json.dumps([*history(outputs), entry], indent=1) + "\n")
    return entry["kept"]
