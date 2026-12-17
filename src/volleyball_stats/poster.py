"""A match's picture for the social networks (1080x1350, Instagram's and Facebook's feed): the teams' colours and names,
the sets won and their points, the date, four numbers of our team, in the films' look. Drawn, never footage nor a
player's picture: it needs no one's consent (docs/social.md).

ponytail: one design (the films' "broadcast") until the owner picks among the samples (16 Dec); swap `draw` then.
"""

from pathlib import Path

import cv2
import numpy as np

from volleyball_stats import film, fonts, matches

W, H = 1080, 1350
ITALIC, DIN, COND = (fonts.face(f) for f in ("Arial Bold Italic.ttf", "DIN Alternate Bold.ttf", "DIN Condensed Bold.ttf"))


def ours(data: dict) -> set[int]:
    """Our teams in the page `data` (1, 2): those of the club's teams."""
    club = {name.casefold() for name in (data.get("club") or {}).get("teams") or []}
    return {k + 1 for k, team in enumerate(data.get("teams") or []) if (team.get("name") or "").casefold() in club}


def won_sets(data: dict) -> tuple[int, int]:
    scores = matches.set_scores(data)
    return sum(a > b for a, b in scores), sum(b > a for a, b in scores)


def team_facts(data: dict, team: int) -> list[dict]:
    """Four numbers of `team` (1, 2): attacks or blocks won, the fastest serve or the aces, its longest run of points,
    the match's longest rally."""
    rallies, contacts = data["rallies"], data["contacts"]
    mine = [c for c in contacts if c.get("team") == team]
    won = lambda kind: sum(c["type"] == kind and c.get("result") == "point" for c in mine)  # noqa: E731
    best = run = 0
    for k, rally in enumerate(rallies):
        run = run + 1 if k and rally["winner"] == rallies[k - 1]["winner"] else 1
        if rally["winner"] == team:
            best = max(best, run)
    touches: dict[int, int] = {}
    for c in contacts:
        if film.is_touch(c):
            touches[c["rally"]] = touches.get(c["rally"], 0) + 1
    serve = max((c["speed"] for c in mine if c["type"] == "serve" and c.get("speed")), default=0)
    first = {"key": "blocks", "label": "Contres gagnants", "value": won("block")} if won("block") >= 3 else {"key": "attacks", "label": "Attaques gagnantes", "value": won("attack")}
    second = {"key": "serve", "label": "Service le plus rapide", "value": serve, "unit": "km/h"} if serve else {"key": "aces", "label": "Aces", "value": won("serve")}
    return [
        first,
        second,
        {"key": "run", "label": "Plus longue série", "value": best, "unit": "points"},
        {"key": "rally", "label": "Plus long échange", "value": max(touches.values(), default=0), "unit": "touches"},
    ]


def featured(data: dict) -> int:
    """The team whose numbers the picture shows: ours, the winner's in a derby or a match of none of ours."""
    mine, won = ours(data), won_sets(data)
    return next(iter(mine)) if len(mine) == 1 else 1 if won[0] >= won[1] else 2


def _write(g: np.ndarray, text: str, x: float, y: int, size: int, face, colour=film.WHITE, widest: int | None = None, center: bool = False) -> None:
    while widest and film.text_width(text, face, size) > widest and size > 14:
        size -= 2
    if center:
        x -= film.text_width(text, face, size) / 2
    cv2.putText(g, text, (int(x), y), colour, face, size, fonts.BOLD)


def _slant(g: np.ndarray, middle: float, top: int, wide: int, tall: int, colour, alpha: float = 1.0, lean: int = 16) -> None:
    """A slanted panel centred on `middle`."""
    x = middle - wide / 2
    mask = np.zeros(g.shape[:2], np.uint8)
    points = [[x + lean / 2, top], [x + wide + lean / 2, top], [x + wide - lean / 2, top + tall], [x - lean / 2, top + tall]]
    cv2.fillPoly(mask, [np.int32(points)], 255, cv2.LINE_AA)
    a = mask[..., None].astype(np.float32) / 255 * alpha
    g[:] = (g * (1 - a) + np.array(colour, np.float32) * a).astype(np.uint8)


def _background(colours: list) -> np.ndarray:
    """The teams' colours split on a diagonal, dimmed, lit from the top."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    side = np.clip(((xx - W / 2) * 0.9 + (yy - H / 2) * 0.35) / 80 + 0.5, 0, 1)[..., None]
    a, b = (np.array(c, np.float32) for c in colours)
    glow = np.exp(-(((xx - W / 2) / 700) ** 2 + ((yy - 120) / 650) ** 2))
    return np.clip((a * (1 - side) + b * side) * 0.3 * (0.55 + 0.9 * glow)[..., None], 0, 255).astype(np.uint8)


def draw(data: dict, logo: Path | None) -> np.ndarray:
    """The picture of the page `data`: dark, the teams' colours split on a diagonal, slanted panels, red and gold."""
    teams = (data.get("teams") or [{}, {}])[:2]
    names = [(t.get("name") or f"Équipe {k + 1}").upper() for k, t in enumerate(teams)]
    colours = [matches._bgr(t.get("colour"), (70, 70, 70)) for t in teams]
    won = won_sets(data)
    winner = 1 if won[0] > won[1] else 2 if won[1] > won[0] else 0
    g = _background(colours)
    if logo and logo.exists():
        cv2.circle(g, (W // 2, 140), 101, (18, 18, 18), -1, cv2.LINE_AA)
        matches._logo(g, logo, W // 2, 70, 140)
    if data.get("date"):
        _write(g, matches.french_date(data["date"]).upper(), W / 2, 310, 34, COND, film.GREY, center=True)
    _slant(g, W / 2, 340, 420, 100, film.RED, lean=28)
    _write(g, "MATCH", W / 2, 418, 80, ITALIC, center=True)
    for k in range(2):
        x = W / 4 + k * W / 2
        _write(g, names[k], x, 525, 50, ITALIC, widest=440, center=True)
        cv2.rectangle(g, (int(x) - 60, 542), (int(x) + 60, 549), colours[k], -1)
        _write(g, str(won[k]), x, 785, 220, DIN, film.GOLD if k + 1 == winner else film.WHITE, center=True)
    _write(g, "-", W / 2, 735, 110, DIN, film.GREY, center=True)
    _slant(g, W / 2, 822, 760, 78, film.INK, 0.92, 20)
    _write(g, "    ".join(f"{a}-{b}" for a, b in matches.set_scores(data)), W / 2, 878, 46, DIN, widest=680, center=True)
    for k, fact in enumerate(team_facts(data, featured(data))):
        middle, top = W / 2 + (k % 2 * 2 - 1) * 235, 950 + (k // 2) * 170
        _slant(g, middle, top, 430, 146, film.INK, 0.92)
        _slant(g, middle - 205, top, 8, 146, film.GOLD)
        _write(g, fact["label"].upper(), middle - 180, top + 46, 26, COND, film.GREY, widest=380)
        _write(g, f"{fact['value']} {fact.get('unit', '').upper()}".strip(), middle - 182, top + 116, 60, DIN, widest=380)
    # A fine grain, the same each time: an unchanged match draws the same bytes.
    return np.clip(g + np.random.default_rng(1).normal(0, 3.0, g.shape), 0, 255).astype(np.uint8)


def jpeg(data: dict, logo: Path | None) -> bytes:
    return cv2.imencode(".jpg", draw(data, logo), [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
