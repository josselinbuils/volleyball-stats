"""The names read again: once `identity.group` has shared a team's pieces between its players, what tells these players
apart (rather than people in general, all the look's model knows) is learned from their own pieces, and the pieces that
look clearly more like another player's change hands. Two who crossed and left with each other's name swap them back whole:
a chain of swaps keeps two players seen at once apart. Nothing the owner said moves.

521 players to correct on the seven reviewed matches became 426, fewer on each (25 Dec, `docs/corrections_log.md`).
"""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np

# The directions of the look kept, the widest ones of the team's pieces, and how much of the spread within a player is taken as
# even in all of them: a player's few pieces do not tell it all.
AXES, RIDGE = 160, 0.1
# A piece is as far from a player as from this many of their pieces most like it, those starting with it left out.
NEIGHBOURS = 24
# A piece changes hands to look this much nearer, no other one losing more than LOSS by it; having no player is FAR.
MARGIN, LOSS, FAR = 0.1, 0.05, 0.65
# The times it is all done, each on the names the one before left; the passes over the pieces in each; a chain's most pieces.
ROUNDS, PASSES, CHAIN = 2, 8, 400
# The pieces compared at once by each thread (`distances`).
ROWS, THREADS = 512, 4
# A piece counts by its pictures, more the longer it is seen, up to LONG_S.
LONG_S = 3.0


def widest(x: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """The AXES directions `x` (already centred) spreads the most along."""
    return np.linalg.eigh((x * weights[:, None]).T @ x)[1][:, -AXES:]


def told_apart(x: np.ndarray, weights: np.ndarray, label: np.ndarray, names: int) -> np.ndarray:
    """The pieces `x` (N x AXES) where a player's own spread is the same every way, unit length."""
    has = label >= 0
    w, own = weights[has], label[has]
    middles = np.zeros((names, x.shape[1]), x.dtype)
    np.add.at(middles, own, x[has] * w[:, None])
    middles /= np.maximum(np.bincount(own, w, names), 1e-9)[:, None].astype(x.dtype)
    off = x[has] - middles[own]
    within = (off * w[:, None]).T @ off / w.sum()
    evenly = np.trace(within) / len(within) * RIDGE
    # Nobody seen twice: nothing tells a player's own spread.
    out = x @ np.linalg.cholesky(np.linalg.inv(within + np.eye(len(within), dtype=x.dtype) * evenly)) if evenly > 1e-9 else x
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def distances(x: np.ndarray, label: np.ndarray, starts: np.ndarray, names: int) -> np.ndarray:
    """How far each piece looks from each player (N x names): 1 minus its mean likeness to its NEIGHBOURS there."""
    out = np.full((len(x), names), np.inf, np.float32)
    owned = [np.flatnonzero(label == name) for name in range(names)]
    theirs = [(name, own, x[own].T, starts[own]) for name, own in enumerate(owned) if len(own)]

    def fill(a: int) -> None:
        part, at = x[a : a + ROWS], starts[a : a + ROWS, None]
        for name, own, looks, begun in theirs:
            like = part @ looks
            like[at == begun] = -np.inf
            count = min(NEIGHBOURS, len(own))
            like.partition(len(own) - count, axis=1)
            top = like[:, len(own) - count :]
            seen = np.isfinite(top)
            # A player's only piece is theirs; one starting with all of another's pieces is not that one's.
            only = np.where(label[a : a + ROWS] == name, 0.0, np.inf)
            out[a : a + ROWS, name] = np.where(seen.any(1), 1 - np.where(seen, top, 0).sum(1) / np.maximum(seen.sum(1), 1), only)

    with ThreadPoolExecutor(THREADS) as pool:
        list(pool.map(fill, range(0, len(x), ROWS)))
    return out


def chain(k: int, to: int, label: np.ndarray, cannot: list[set[int]], fixed: set[int]) -> dict[int, int] | None:
    """The piece `k` given to the player `to`, and every piece of the two players this makes meet given to the other one of
    them; None when it reaches one that stays, or more than CHAIN."""
    of = int(label[k])
    moved, left = {k: to}, [k]
    while left:
        a = left.pop()
        now = moved[a]
        for j in cannot[a]:
            if label[j] == now and j not in moved:
                if j in fixed or len(moved) >= CHAIN:
                    return None
                moved[j] = of if now == to else to
                left.append(j)
    return moved


def alone(k: int, to: int, label: np.ndarray, far: np.ndarray, near: np.ndarray, weights: np.ndarray, cannot: list[set[int]], fixed: set[int]) -> dict[int, int] | None:
    """The piece `k` given to the player `to`, those of theirs seen at once each to the nearest player free then, else to
    nobody; None when one of them stays."""
    out = [j for j in cannot[k] if label[j] == to]
    if any(j in fixed for j in out):
        return None
    moved = {k: to}
    for j in sorted(out, key=lambda j: -weights[j]):
        busy = {moved.get(o, label[o]) for o in cannot[j]}
        moved[j] = next((int(name) for name in near[j] if name not in busy and far[j, name] < FAR), -1)
    return moved


def emptied(label: np.ndarray, moved: dict[int, int]) -> bool:
    """Whether a player would have no piece left once those of `moved` changed hands: their name would go with it."""
    left = Counter(int(label[j]) for j in moved if label[j] >= 0)
    left.subtract(name for name in moved.values() if name >= 0)
    return any(gone > 0 and gone == np.count_nonzero(label == name) for name, gone in left.items())


def exchanged(far: np.ndarray, label: np.ndarray, weights: np.ndarray, cannot: list[set[int]], fixed: set[int]) -> np.ndarray:
    """`label` once each piece that looks MARGIN nearer to another player went to them, by the cheaper of `chain` and `alone`,
    the ones gaining most first."""
    label = label.copy()
    near = np.argsort(far, axis=1, kind="stable")[:, :5]
    cost = lambda k, name: far[k, name] if name >= 0 else FAR  # noqa: E731
    for _ in range(PASSES):
        changed = False
        gain = np.where(label >= 0, far[np.arange(len(far)), np.maximum(label, 0)], FAR) - far.min(1)
        for k in np.argsort(-gain, kind="stable").tolist():
            if gain[k] < MARGIN:
                break
            if k in fixed:
                continue
            of, now = label[k], cost(k, label[k])
            for to in near[k, :3].tolist():
                if to == of or now - far[k, to] < MARGIN:
                    break
                best = None
                for moved in (chain(k, to, label, cannot, fixed) if of >= 0 else None, alone(k, to, label, far, near, weights, cannot, fixed)):
                    if moved is None or emptied(label, moved) or any(cost(j, name) - min(cost(j, label[j]), FAR) > LOSS for j, name in moved.items() if j != k):
                        continue
                    more = sum(weights[j] * (cost(j, name) - cost(j, label[j])) for j, name in moved.items())
                    if best is None or more < best[0]:
                        best = more, moved
                if best and best[0] < -MARGIN / 2 * weights[k]:
                    for j, name in best[1].items():
                        label[j] = name
                    changed = True
                    break
        if not changed:
            break
    return label


def again(x: np.ndarray, weights: np.ndarray, mass: np.ndarray, starts: np.ndarray, label: np.ndarray, cannot: list[set[int]], fixed: set[int], fps: float) -> np.ndarray:
    """A team's pieces shared again between its players: `x` their looks (`identity.embed`), `weights` their pictures, `mass`
    their frames, `label` the player each has (`identity.group`, -1 for none), `cannot` those each cannot be one player with,
    `fixed` those the owner said."""
    names = int(label.max(initial=-1)) + 1
    if names < 2:
        return label
    x, w = x.astype(np.float32), (weights * np.minimum(mass / fps, LONG_S)).astype(np.float32)
    has = label >= 0
    x = x - np.average(x[has], axis=0, weights=w[has]).astype(np.float32)
    x = x @ widest(x[has], w[has])
    for _ in range(ROUNDS):
        label = exchanged(distances(told_apart(x, w, label, names), label, starts, names), label, weights, cannot, fixed)
    return label
