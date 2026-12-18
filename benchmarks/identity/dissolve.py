"""Cards that stand for no one: of the pictures the owner marked as someone else, how many `Questions.likely` would have
given to the right player by itself, and whether a card made of other players' pictures can be told from a player's.

    uv run python benchmarks/identity/dissolve.py [MATCH ...]     # every match with marked pictures, without one

Each picture's chances are the review's until 18 Dec (the likeness to a card's mean: `SPREAD`, `PENALTY`), its piece taken out of the look of the player
it is now with (an applied answer joined it there) and the card it was marked in left out. Per chance threshold: the
pictures marked whose likeliest player is that sure, how many right, how many wrong (another player, or no player at all:
"not_player"), and on the pictures left unmarked in those cards (their own player, left out) how many such proposals
there would have been: each a picture taken from its rightful card.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from volleyball_stats import identity
from volleyball_stats.review_answers import piece_vectors
from volleyball_stats.review_questions import IDENTITY_CROPS, Questions

OUT = Path("outputs/matches")
SPREAD, PENALTY = 0.015, 2.0
THRESHOLDS = (0.5, 0.7, 0.8, 0.9, 0.95)


class Likely:
    """`Questions.likely` until 18 Dec, its piece left out of the look of the identity holding it now."""

    def __init__(self, match: Path, q: Questions):
        self.q = q
        self.vectors = piece_vectors(match / "embeddings.npz")
        self.sums: dict = {}
        for track, start, end, team, number in q.table:
            v = self.vectors.get((track, start, end))
            if number and v is not None:
                self.sums[team, number] = self.sums.get((team, number), 0.0) + (end - start + 1) * v / max(float(np.linalg.norm(v)), 1e-9)

    def __call__(self, ref: dict, owner) -> list[tuple[tuple[int, int], float]]:
        q = self.q
        piece, rows = q.segment_of(ref), q.look_rows.get(ref["track"])
        if not piece or not rows:
            return []
        frame = ref["frame"]
        look = q.looks[min(rows, key=lambda r: max(r[0] - frame, frame - r[1], 0))[2]]
        here = identity.lookup(q.table, ref["track"], frame)
        own = self.vectors.get(piece)
        sums = dict(self.sums)
        if own is not None and here in sums:
            sums[here] = sums[here] - (piece[2] - piece[1] + 1) * own / max(float(np.linalg.norm(own)), 1e-9)
        keys = [k for k in sums if k != owner and float(np.linalg.norm(sums[k])) > 1e-6]
        if not keys:
            return []
        track, start, end = piece
        busy = {(t, n) for k, a, b, t, n in q.table if n and k != track and a <= end and start <= b}
        logits = np.array([float(sums[k] @ look) / float(np.linalg.norm(sums[k])) / SPREAD - PENALTY * (k in busy) for k in keys])
        p = np.exp(logits - logits.max())
        p /= p.sum()
        return sorted(zip(keys, p.tolist()), key=lambda kv: -kv[1])


def cards(match: Path, q: Questions) -> list[dict]:
    """Each card the owner marked pictures in: its pictures, the player each is (a (team, identity), "not_player", or None
    when not said) and whether it was a card of no one (every picture marked)."""
    log = json.loads((match / "identity_answers.json").read_text(encoding="utf-8"))["log"]
    out = []
    for e in log:
        if e.get("choice") != "odd":
            continue
        rest = e.get("rest") or []
        owner = next((identity.lookup(q.table, r["track"], r["frame"]) for r in rest), None)
        pictures = []
        for o, t in zip(e["odd"], e.get("to") or [None] * len(e["odd"])):
            truth = "not_player" if t == "not_player" else identity.lookup(q.table, t["track"], t["frame"]) if isinstance(t, dict) else None
            pictures.append({"ref": o, "truth": truth, "marked": True})
        pictures += [{"ref": r, "truth": owner, "marked": False} for r in rest]
        out.append({"owner": owner, "nobody": not rest, "pictures": pictures})
    return out


def named_cards(q: Questions, marked: set) -> list[dict]:
    """The named players' cards no picture was marked in, as the review shows them: their own pictures, left out."""
    out = []
    for team, number in {(t, n) for _, _, _, t, n in q.table if n}:
        pieces = q.pieces(team, number)[:IDENTITY_CROPS]
        refs = [{"track": k, "frame": q.clear(k, a, b)} for k, a, b, _, _ in pieces]
        if len(refs) < IDENTITY_CROPS or any((r["track"], r["frame"]) in marked for r in refs):
            continue
        out.append({"owner": (team, number), "nobody": False, "pictures": [{"ref": r, "truth": (team, number), "marked": False} for r in refs]})
    return out


def score(match: Path) -> dict:
    q = Questions(match, 50.0)
    likely = Likely(match, q)
    found = cards(match, q)
    marked = {(p["ref"]["track"], p["ref"]["frame"]) for c in found for p in c["pictures"]}
    rows = []
    for kind, group in (("marked", found), ("player", named_cards(q, marked))):
        for c in group:
            for p in c["pictures"]:
                ranked = likely(p["ref"], c["owner"])
                if ranked:
                    rows.append({"kind": kind, "nobody": c["nobody"], "card": id(c), "marked": p["marked"], "truth": p["truth"], "top": ranked[0][0], "chance": ranked[0][1]})
    return {"match": match.name, "rows": rows, "cards": len(found), "nobody": sum(c["nobody"] for c in found)}


def report(rows: list[dict]) -> list[str]:
    out = []
    marked = [r for r in rows if r["kind"] == "marked" and r["marked"] and r["truth"] is not None]
    left = [r for r in rows if not r["marked"]]
    said = Counter("not_player" if r["truth"] == "not_player" else "player" for r in marked)
    out.append(f"{len(marked)} marked pictures whose person was said ({said['player']} a player, {said['not_player']} no player); "
               f"{len(left)} pictures of their own player ({sum(r['kind'] == 'player' for r in left)} on named cards never marked)")
    out += ["", "| sure from | marked given | right | wrong player | no player | own pictures taken |", "|---|---|---|---|---|---|"]
    for t in THRESHOLDS:
        given = [r for r in marked if r["chance"] >= t]
        right = sum(r["top"] == r["truth"] for r in given)
        wrong = sum(r["truth"] != "not_player" and r["top"] != r["truth"] for r in given)
        nobody = sum(r["truth"] == "not_player" for r in given)
        taken = sum(r["chance"] >= t for r in left)
        out.append(f"| {t:.0%} | {len(given)}/{len(marked)} | {right} | {wrong} | {nobody} | {taken}/{len(left)} |")
    return out


def cards_report(rows: list[dict]) -> list[str]:
    """A card told as no one's when at least `k` of its pictures go to someone else at `t`: cards of no one found, players' taken."""
    by: dict = {}
    for r in rows:
        by.setdefault(r["card"], []).append(r)
    out = ["", "| sure from | pictures sure | no one's cards found | players' cards taken |", "|---|---|---|---|"]
    nobody = [c for c in by.values() if c[0]["nobody"]]
    players = [c for c in by.values() if c[0]["kind"] == "player"]
    for t in THRESHOLDS:
        for k in (4, 5, 6):
            hit = sum(sum(r["chance"] >= t for r in c) >= k for c in nobody)
            false = sum(sum(r["chance"] >= t for r in c) >= k for c in players)
            out.append(f"| {t:.0%} | {k} of {IDENTITY_CROPS} | {hit}/{len(nobody)} | {false}/{len(players)} |")
    return out


def main() -> None:
    names = sys.argv[1:] or sorted(m.name for m in OUT.iterdir() if (m / "identity_answers.json").exists() and (m / "embeddings.npz").exists())
    rows = []
    for name in names:
        found = score(OUT / name)
        print(f"## {name}: {found['cards']} cards marked, {found['nobody']} of no one", flush=True)
        print("\n".join(report(found["rows"]) + cards_report(found["rows"])) + "\n", flush=True)
        rows += found["rows"]
    if len(names) > 1:
        print("## All\n" + "\n".join(report(rows) + cards_report(rows)))


if __name__ == "__main__":
    main()
