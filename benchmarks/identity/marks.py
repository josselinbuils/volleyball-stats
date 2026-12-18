"""The pictures marked as someone else on the Names cards, scored on the cards as they stood when they were marked: the final
ones are clean, the review made them so.

    uv run python benchmarks/identity/marks.py [MATCH ...]      # every reviewed match, without one (about 6 min)

Each match's review is replayed: its identities computed again from its answers up to every EVERYth card marked (the names
given spread evenly over them, when each came is not kept), in a temporary folder. On each mark whose player was said, from the state before it:

- `likely`: how often the list has the right player first, and in its first three, by the likeness to the card's mean (as
  until 18 Dec) and to its nearest pieces (`review_questions.likeness`), the spread and the penalty fitted again without the
  match; then the chance said against how often it was right. A player is right by the card picked, its namesakes, or
  who the card ends up being. Marks whose player had no card yet are counted apart.
- `order`: on the cards with both marked and unmarked pictures, where the marked ones stand, the longest first (as until
  18 Dec) and the least like the others first (`odd_first`).
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from volleyball_stats import files, identity, review_answers
from volleyball_stats.review_questions import ALIKE, BUSY_PENALTY, LIKENESS_SPREAD, likeness, odd_first

OUT = Path("outputs/matches")
EVERY = 5
SPREADS = (0.015, 0.02, 0.025, 0.03, 0.035, 0.04, 0.05)
PENALTIES = (0.0, 1.0, 2.0, 3.0)
# Never in the copy: what publishes or syncs a match, and what the replay writes itself.
LEFT_OUT = {"publish.json", ".sync.json", "identities.csv", "identity_candidates.json", files.ANSWERS, identity.NAMES, "embeddings.npz", "actions.csv"}


def unit(v: np.ndarray) -> np.ndarray:
    return v / max(float(np.linalg.norm(v)), 1e-9)


def states(match: Path, folder: Path, log: list[dict]) -> list[dict]:
    """The identities and names from the answers before every EVERYth card marked: where each stands in `log`."""
    for f in match.iterdir():
        if f.is_file() and f.name not in LEFT_OUT:
            (folder / f.name).symlink_to(f.resolve())
    for name in ("embeddings.npz", "actions.csv"):
        shutil.copy2(match / name, folder / name)
    given = json.loads((match / files.SOURCE).read_text(encoding="utf-8"))
    squad = identity.parse_squad(given["squad"]) if given.get("squad") else None
    entries = identity.read_names(match)
    cards = [i for i, e in enumerate(log) if e.get("choice") == "odd"]
    starts = [0, *cards[EVERY::EVERY]]
    out = []
    for s, start in enumerate(starts):
        review_answers.save(folder / files.ANSWERS, log[:start])
        (folder / identity.NAMES).write_text(json.dumps({"players": entries[: round(len(entries) * s / len(starts))]}), encoding="utf-8")
        table = identity.rerun(folder, Path(given["video"]), squad)
        out.append({"start": start, "table": table, "names": identity.named(table, identity.read_names(folder))})
    return out


class State:
    """The cards of a state, their pieces' looks, and who each ends up being."""

    def __init__(self, state: dict, looks: dict, final: dict[int, list]):
        self.by_track, self.cards = defaultdict(list), defaultdict(list)
        for r in state["table"]:
            self.by_track[r[0]].append(r)
            if r[4] and r[:3] in looks:
                self.cards[r[3], r[4]].append(r)
        self.looks = {k: np.array([looks[r[:3]] for r in rows]) for k, rows in self.cards.items()}
        self.name = {k: (given["name"] or "").casefold() for k, given in state["names"].items()}
        self.means, self.ends = {}, {}
        for k, rows in self.cards.items():
            lengths = np.array([r[2] - r[1] + 1 for r in rows], float)
            self.means[k] = unit(lengths @ self.looks[k])
            who = Counter()
            for (track, a, b, _, _), length in zip(rows, lengths):
                found = identity.lookup(final.get(track, []), track, (a + b) // 2)
                if found and found[1]:
                    who[found] += length
            self.ends[k] = who.most_common(1)[0][0] if who else None

    def at(self, ref: dict) -> tuple[int, int] | None:
        return identity.lookup(self.by_track.get(ref["track"], []), ref["track"], ref["frame"])

    def piece(self, ref: dict, looks: dict) -> tuple[int, int, int] | None:
        """The embedded piece holding a ref's frame, else the nearest of its track."""
        rows = [r[:3] for r in self.by_track.get(ref["track"], []) if r[:3] in looks]
        return min(rows, key=lambda r: max(r[1] - ref["frame"], ref["frame"] - r[2], 0)) if rows else None


def scored(match: Path) -> tuple[list[dict], list[dict]]:
    """The marks whose player was said (each card's likeness, both ways, and which are right) and the cards partly marked
    (which pictures, in both orders)."""
    log = json.loads((match / files.ANSWERS).read_text(encoding="utf-8"))["log"]
    final = defaultdict(list)
    for r in identity.read_identities(match / "identities.csv"):
        final[r[0]].append(r)
    with tempfile.TemporaryDirectory() as folder:
        replayed = states(match, Path(folder), log)
        looks = {k: unit(v).astype(np.float32) for k, v in review_answers.piece_vectors(Path(folder) / "embeddings.npz").items()}
    marks, cards = [], []
    for state, end in zip(replayed, [*(s["start"] for s in replayed[1:]), len(log)]):
        now = State(state, looks, final)
        for e in log[state["start"] : end]:
            if e.get("choice") != "odd":
                continue
            shown = [(now.piece(r, looks), k < len(e["odd"])) for k, r in enumerate([*e["odd"], *(e.get("rest") or [])])]
            if e.get("rest") and len(shown) > 2 and all(p for p, _ in shown):
                # Shown the longest first.
                shown.sort(key=lambda x: x[0][1] - x[0][2])
                odd = np.array([o for _, o in shown])
                cards.append({"match": match.name, "longest": odd, "odd first": odd[odd_first(np.array([looks[p] for p, _ in shown]))]})
            for ref, to in zip(e["odd"], e.get("to") or []):
                piece, person = now.piece(ref, looks), identity.lookup(final.get(to["track"], []), to["track"], to["frame"]) if isinstance(to, dict) else None
                if not piece or not person or not person[1]:
                    continue
                owner, picked = now.at(ref), now.at(to)
                track, a, b = piece
                keys = [k for k in now.cards if k != owner]
                names = [(k[0], now.name.get(k) or k[1]) for k in keys]
                same = (picked[0], now.name.get(picked) or picked[1]) if picked else None
                marks.append({
                    "match": match.name, "names": names,
                    "right": np.array([k == picked or n == same or now.ends[k] == person for k, n in zip(keys, names)]),
                    "busy": np.array([any(t != track and c <= b and a <= d for t, c, d, _, _ in now.cards[k]) for k in keys], float),
                    "mean": np.array([now.means[k] @ looks[piece] for k in keys]),
                    "nearest": np.array([likeness(now.looks[k] @ looks[piece]) for k in keys]),
                })
    return marks, cards


def chances(m: dict, way: str, spread: float, penalty: float) -> np.ndarray:
    logits = m[way] / spread - penalty * m["busy"]
    p = np.exp(logits - logits.max())
    return p / p.sum()


def rank(m: dict, p: np.ndarray) -> int:
    """Where the list has the right player, one entry per name."""
    before = set()
    for i in np.argsort(-p):
        if m["right"][i]:
            return len(before)
        before.add(m["names"][i])
    raise ValueError("no right player")


def fit(marks: list[dict], way: str) -> tuple[float, float]:
    loss = lambda sp: np.mean([-np.log(max(chances(m, way, *sp)[m["right"]].sum(), 1e-9)) for m in marks])  # noqa: E731
    return min(((s, p) for s in SPREADS for p in PENALTIES), key=loss)


def report(marks: list[dict], cards: list[dict]) -> list[str]:
    known = [m for m in marks if m["right"].any()]
    names = sorted({m["match"] for m in marks})
    out = [f"{len(marks)} marks whose player was said, {len(marks) - len(known)} with no card of that player yet", "", "| | first | in three | " + " | ".join(n[:10] for n in names) + " |", "|---" * (3 + len(names)) + "|"]
    shipped = []
    for way in ("mean", "nearest"):
        apart = {n: fit([m for m in known if m["match"] != n] or known, way) for n in names}
        ranks = np.array([rank(m, chances(m, way, *apart[m["match"]])) for m in known])
        each = [np.mean([r == 0 for r, m in zip(ranks, known) if m["match"] == n]) for n in names]
        out.append(f"| {way} | {np.mean(ranks == 0):.0%} | {np.mean(ranks < 3):.0%} | " + " | ".join(f"{e:.0%}" for e in each) + " |")
        shipped.append(f"{way}: spread and penalty fitted on all {fit(known, way)}")
    out += ["", *shipped, f"shipped: {ALIKE} nearest, {(LIKENESS_SPREAD, BUSY_PENALTY)}"]
    p = [chances(m, "nearest", LIKENESS_SPREAD, BUSY_PENALTY) for m in known]
    top, hit = np.array([x.max() for x in p]), np.array([rank(m, x) == 0 for m, x in zip(known, p)])
    bins = [(top >= a) & (top < b) for a, b in ((0, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01))]
    out.append("chance said -> right: " + ", ".join(f"{top[b].mean():.0%} -> {hit[b].mean():.0%} ({b.sum()})" for b in bins if b.any()))
    out += ["", f"{len(cards)} cards partly marked, {sum(c['longest'].sum() for c in cards)} marked pictures of {sum(len(c['longest']) for c in cards)}", "", "| order | first is a marked one | first marked at | last marked at |", "|---|---|---|---|"]
    for way in ("longest", "odd first"):
        first = np.array([np.argmax(c[way]) for c in cards]) + 1
        last = np.array([len(c[way]) - np.argmax(c[way][::-1]) for c in cards])
        out.append(f"| {way} | {np.mean(first == 1):.0%} | {first.mean():.2f} | {last.mean():.2f} |")
    return out


def main() -> None:
    names = sys.argv[1:] or sorted(m.name for m in OUT.iterdir() if (m / files.ANSWERS).exists() and (m / "embeddings.npz").exists())
    marks, cards = [], []
    for name in names:
        found = scored(OUT / name)
        print(f"{name}: {len(found[0])} marks, {len(found[1])} cards partly marked", flush=True)
        marks += found[0]
        cards += found[1]
    print("\n".join(report(marks, cards)))


if __name__ == "__main__":
    main()
