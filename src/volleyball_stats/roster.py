"""The club's players, edited in the app's "Équipes": the named players across matches (outputs/roster.json, out of the
repository: it names people), one entry per team and name.

A match's apply fills an entry (`review_answers.remember`): its name, team, last jersey number and embeddings (`vectors`).
The user's edits add, each with the time of the last one (`edited`):
    jerseyHand  the day the number was typed: only a later match's replaces it
    picture     the one chosen, a file of outputs/players/; else the last match's
    removed     the player out of the team until added again, whatever a later match names (the matches naming them there then)
    apart       not the player of the same name in the club's other teams
    home        their own team among the club's they play in (`home`)
    was         the names it had, for another machine's older roster (`sync.merged`)
    social      their consent to be named in the club's posts on social networks: each change [time, on], the last
                one standing (the club must be able to show when it was given; docs/social.md)
    handles     their accounts there, {"instagram", "tiktok"} without the @
and beside the players `teams`, those an older version added by hand: {name: {"edited", "removed"}}.

Entries of one name in two teams of a club (`same_club`) are one person playing in both, unless `apart`: a name or picture
changed changes in both, the jersey number is each team's. The app lists them in their own team only (`home`).
"""

import hashlib
import json
import re
import threading
import time
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from volleyball_stats import club_settings, files, identity, likeness, pictures, web

FILE = "roster.json"
# Beside it, the pictures chosen.
PICTURES = "players"
# What the user's edits say of an entry, the newest kept between machines.
BY_HAND = ("edited", "jerseyHand", "picture", "removed", "apart", "home", "was", "social", "handles")
# The networks a handle is kept for, and what one may hold.
NETWORKS = ("instagram", "tiktok")
HANDLE = re.compile(r"[A-Za-z0-9._]{1,30}")
# The review, the app's screens and a match brought from the server change the same file.
LOCK = threading.RLock()


class Exists(Exception):
    """The team already has a player of that name."""


def read(path: Path) -> dict:
    return {"players": [], **(files.read_json(path) or {})}


@contextmanager
def changing(path: Path) -> Iterator[dict]:
    """The roster's content to change in place, then saved if it did, without the players no match nor edit holds."""
    with LOCK:
        data = read(path)
        before = json.dumps(data, ensure_ascii=False)
        yield data
        data["players"] = [p for p in data["players"] if p["vectors"] or p.get("edited")]
        text = json.dumps(data, ensure_ascii=False)
        if text != before:
            path.parent.mkdir(parents=True, exist_ok=True)
            files.write_text(path, text + "\n")


def key(team: str | None, name: str) -> tuple[str | None, str]:
    return team, name.strip().casefold()


def stem(team: str) -> str:
    """A team's name without its number: its club's."""
    return re.sub(r"\s*\d+$", "", team.strip()).casefold()


def same_club(a: str | None, b: str | None, club: list[str]) -> bool:
    return bool(a and b) and (stem(a) == stem(b) or (a in club and b in club))


def linked(player: dict, players: list[dict], club: list[str]) -> list[dict]:
    """`player` and the same person's entries in the club's other teams."""
    if player.get("apart"):
        return [player]
    return [p for p in players if p is player or p["name"].casefold() == player["name"].casefold() and not p.get("apart") and "removed" not in p and same_club(p.get("team"), player.get("team"), club)]


def home(same: list[dict], seen: dict[tuple, list[tuple[str, dict]]]) -> str | None:
    """The own team of a person, among those of their entries `same`: the one said theirs, else the one naming them in the
    most matches (`seen`, `people`'s), None when two tie."""
    teams = [p["team"] for p in same]
    if said := next((p["home"] for p in same if p.get("home") in teams), None):
        return said
    played = sorted(((len(matches_naming(p, seen)), p["team"]) for p in same), reverse=True)
    return played[0][1] if len(played) < 2 or played[0][0] > played[1][0] else None


def active(players: list[dict], club: list[str]) -> list[dict]:
    """The players the review offers: not those removed, one without any match lent their embeddings in the club's other teams."""
    out = [p for p in players if "removed" not in p]
    return [p if p["vectors"] else {**p, "vectors": next((o["vectors"] for o in linked(p, out, club) if o["vectors"]), {})} for p in out]


def club_teams(data: dict) -> list[str]:
    """The club's teams: those picked in the app's "Club" and those an older version added by hand."""
    return list(dict.fromkeys([*((club_settings.read() or {}).get("teams") or []), *(t for t, v in data.get("teams", {}).items() if not v.get("removed"))]))


# What each match says of its players.


@lru_cache(maxsize=512)
def _named_in(match: Path, stamps: tuple) -> list[dict]:
    teams = [t.get("name") for t in json.loads((match / "teams.json").read_text(encoding="utf-8"))["teams"]]
    table = identity.read_identities(match / "identities.csv")
    shown = {}
    for file, at in files.read_json(match / pictures.PHOTO_SHOWN, {}).items():
        if (found := identity.lookup(table, at["track"], at["frame"])) and (match / "review" / file).is_file():
            shown[found] = file
    given = identity.named(table, identity.read_names(match))
    return [
        {"team": teams[team - 1], "side": team, "name": v["name"].strip(), "jersey": v["jersey"], "picture": shown.get((team, number))}
        for (team, number), v in sorted(given.items())
        if v["name"] and teams[team - 1]
    ]


def named_in(match: Path) -> list[dict]:
    """The players named in `match`, by card: their team, name, jersey number and picture (a file of its review's page)."""
    stamps = []
    for file in ("teams.json", "identities.csv", identity.NAMES, pictures.PHOTO_SHOWN):
        path = match / file
        stamps.append(path.stat().st_mtime_ns if path.exists() else None)
    return _named_in(match, tuple(stamps)) if None not in stamps[:3] else []


def matches_of(outputs: Path) -> list[Path]:
    """The matches here, oldest first: their names start with their date."""
    return sorted(p.parent for p in (outputs / "matches").glob("*/teams.json"))


def teams_in(outputs: Path) -> dict[str, int]:
    """How many matches here each team plays."""
    out: dict[str, int] = defaultdict(int)
    for match in matches_of(outputs):
        for name in {t.get("name") for t in json.loads((match / "teams.json").read_text(encoding="utf-8")).get("teams") or []} - {None, ""}:
            out[name] += 1
    return dict(out)


# The screen.


def people(outputs: Path, data: dict) -> tuple[list[dict], dict[tuple, list[tuple[str, dict]]]]:
    """The players of every team, those only named in a match not applied yet too, and the (match, card) naming each, the
    last match first. A "Joueur N" is another player in each match: none."""
    seen: dict[tuple, list[tuple[str, dict]]] = defaultdict(list)
    for match in reversed(matches_of(outputs)):
        for card in named_in(match):
            if not likeness.NUMBERED.fullmatch(card["name"]):
                seen[key(card["team"], card["name"])].append((match.name, card))
    known = {}
    for p in data["players"]:
        k = key(p.get("team"), p["name"])
        known[k] = dict(p) if p.get("team") and not likeness.NUMBERED.fullmatch(p["name"]) and "removed" not in p else None
    for k, cards in seen.items():
        if k not in known:
            known[k] = {"name": cards[0][1]["name"], "team": cards[0][1]["team"], "jersey": next((c["jersey"] for _, c in cards if c["jersey"] is not None), None), "vectors": {}}
    return [p for p in known.values() if p], seen


def state(outputs: Path) -> dict:
    """The teams and their players, for the app: the club's first (`club`: those of its dialog, the only ones the app's
    "Équipes" lists), then the others with a player named. One playing in several teams is in their own only (`home`,
    one of the club's when they play in one), in each while it is not known."""
    data = read(outputs / FILE)
    club, played = club_teams(data), teams_in(outputs)
    ours = (club_settings.read() or {}).get("teams") or []
    found, seen = people(outputs, data)
    by_team: dict[str, list[dict]] = defaultdict(list)
    for p in found:
        same = linked(p, found, club)
        # Among the teams listed, for one playing in a team that is not.
        theirs = home([o for o in same if o["team"] in ours] or same, seen)
        if theirs not in (None, p["team"]):
            continue
        mine = [(m, c) for o in [p, *(o for o in same if o is not p)] for m, c in seen.get(key(o["team"], o["name"]), []) if c["picture"]]
        chosen = p.get("picture") if p.get("picture") and (outputs / PICTURES / p["picture"]).is_file() else None
        choices = [{"match": m, "file": c["picture"]} for m, c in mine]
        by_team[p["team"]].append({
            "name": p["name"],
            "jersey": p.get("jersey"),
            "picture": {"file": chosen} if chosen else choices[0] if choices else None,
            "chosen": bool(chosen),
            "choices": choices,
            "also": sorted(o["team"] for o in same if o is not p),
            "home": theirs,
            "namesakes": sorted(o["team"] for o in found if not any(o is q for q in same) and o["name"].casefold() == p["name"].casefold() and same_club(o["team"], p["team"], club)),
            "social": agreed(p),
            "since": p["social"][-1][0] if agreed(p) else None,
            "handles": p.get("handles", {}),
        })
    others = [t for t in by_team if t not in ours]
    return {
        "teams": [
            {"name": t, "club": t in ours, "matches": played.get(t, 0), "players": sorted(by_team.get(t, []), key=lambda p: p["name"].casefold())}
            for t in [*sorted(ours, key=str.casefold), *sorted(others, key=str.casefold)]
        ]
    }


def picture(outputs: Path, file: str, match: str | None = None) -> Path | None:
    """The file of a player's picture: the one chosen, or `match`'s."""
    if not match:
        return files.under(outputs / PICTURES, file)
    folder = files.under(outputs / "matches", f"{match}/review/data.js")
    return files.under(folder.parent, file) if folder and file.startswith("players/") else None


# The edits.


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def team_renamed(path: Path, outputs: Path, old: str | None, new: str | None) -> None:
    """A match's team renamed: the players no match names yet follow, once no other match has the team."""
    if not old or not new or old == new or teams_in(outputs).get(old):
        return
    with changing(path) as data:
        held = {key(p.get("team"), p["name"]) for p in data["players"]}
        for p in data["players"]:
            if p.get("team") == old and not p["vectors"] and key(new, p["name"]) not in held:
                p["team"] = new
            if p.get("home") == old:
                p["home"] = new
        if old in data.get("teams", {}):
            data["teams"][old] = {"edited": now(), "removed": True}


def stored(outputs: Path, value) -> str | None:
    """The file of outputs/players/ for a picture the app sent: None, a data: URL, {"match", "file"}, or a file there."""
    folder = outputs / PICTURES
    if not value:
        return None
    if isinstance(value, dict):
        source = picture(outputs, str(value["file"]), str(value["match"]))
        if not source:
            raise LookupError("picture")
        data = source.read_bytes()
        name = f"player-{hashlib.sha256(data).hexdigest()[:8]}{source.suffix}"
        folder.mkdir(parents=True, exist_ok=True)
        files.write_bytes(folder / name, data)
        return name
    folder.mkdir(parents=True, exist_ok=True)
    return club_settings.picture(value, folder, "player", {p.name for p in folder.iterdir()})


def agreed(player: dict) -> bool:
    """Whether the player's consent to be named on social networks stands."""
    return bool(player.get("social")) and bool(player["social"][-1][1])


def consented(outputs: Path) -> list:
    """Who may be named on social networks, with their handles: what the endpoint's posts give of the players."""
    return sorted((p.get("team") or "", p["name"], sorted((p.get("handles") or {}).items())) for p in read(outputs / "roster.json")["players"] if agreed(p))


def handles_of(value: dict) -> dict[str, str]:
    """The handles the app sent, without their @ nor spaces, the empty ones left out; ValueError for one no network takes."""
    out = {}
    for network in NETWORKS:
        handle = str(value.get(network) or "").strip().lstrip("@").strip()
        if handle and not HANDLE.fullmatch(handle):
            raise ValueError("handle")
        if handle:
            out[network] = handle
    return out


def save_player(outputs: Path, team: str, name: str | None, to: dict, merge: bool = False) -> list[str]:
    """The player `name` of `team` (None: a new one) as `to` says: name, jersey (worn in `team`), teams (those of the club
    they play in), home (their own among these; left out, unchanged), picture (`stored`; left out, unchanged), apart, social
    (their consent, a change of it dated; left out, unchanged) and handles (left out, unchanged).
    Out of a team whose matches name them, the one named there is someone else, who stays; so is a new player's namesake
    in a team not given. Exists for a name one of their teams has, unless `merge`: the two are then one. Returns the
    matches whose names changed."""
    new, teams, apart = str(to["name"]).strip(), list(dict.fromkeys(to.get("teams") or [team])), bool(to.get("apart"))
    jersey = None if to.get("jersey") in (None, "") else int(to["jersey"])
    if not new or likeness.NUMBERED.fullmatch(new) or (jersey is not None and not 0 <= jersey <= 99):
        raise ValueError("player")
    handles = handles_of(to["handles"]) if isinstance(to.get("handles"), dict) else None
    with changing(outputs / FILE) as data:
        club = club_teams(data)
        if any(t != team and not same_club(t, team, club) for t in teams):
            raise ValueError("teams")
        found, seen = people(outputs, data)
        at = {key(p["team"], p["name"]): p for p in found}
        mine = at[key(team, name)] if name is not None else None
        if mine is None and len(teams) == 1 and any(key(None, p["name"]) == key(None, new) and p["team"] != team and same_club(p["team"], team, club) for p in found):
            # Added without their namesake's team: someone else.
            apart = True
        # The entries of this person, by team.
        group = {p["team"]: p for p in (linked(mine, found, club) if mine and not apart else [mine] if mine else [])}
        if apart:
            teams = [team]
        for t in teams:
            there = at.get(key(t, new))
            if there and there is not group.get(t) and not merge and (t == team or t in group or there.get("apart")):
                raise Exists(new)
        file = stored(outputs, to["picture"]) if "picture" in to else (mine or {}).get("picture")
        theirs = to["home"] if "home" in to else next((p["home"] for p in group.values() if p.get("home")), None)
        theirs = theirs if theirs in teams and len(teams) > 1 else None
        when, entries = now(), {key(p.get("team"), p["name"]): p for p in data["players"]}
        # One person's consent and accounts, whichever of their teams they were set in.
        social = max((p.get("social") or [] for p in group.values()), key=len, default=[])
        if "social" in to and bool(to["social"]) != (bool(social) and bool(social[-1][1])):
            social = [*social, [when, bool(to["social"])]]
        if handles is None:
            handles = next((p["handles"] for p in group.values() if p.get("handles")), {})
        strangers = [t for t in group if t not in teams and matches_naming(group[t], seen)]
        for t in strangers:
            entry_of(data, group.pop(t)).update(apart=True, edited=when)
        changed = rename_in(outputs, list(group), mine["name"], new) if mine and mine["name"] != new else []
        for t in dict.fromkeys([*group, *teams]):
            old, entry = entries.get(key(t, mine["name"])) if t in group else None, entries.get(key(t, new))
            if entry is None:
                # Without any: new in the team, or known only from a match not applied yet.
                entry = old or {"name": new, "team": t, "jersey": group[t]["jersey"] if t in group else None if team in teams else jersey, "vectors": {}}
                if old is None:
                    data["players"].append(entry)
            elif old is not None and old is not entry:
                # Two players one person.
                entry["vectors"] = {**old["vectors"], **entry["vectors"]}
                data["players"] = [p for p in data["players"] if p is not old]
            if mine and key(None, mine["name"]) != key(None, new):
                entry["was"] = sorted({*entry.get("was", []), *(old or {}).get("was", []), mine["name"]} - {new})
            entry.update(name=new, edited=when)
            if t == team and jersey != entry["jersey"]:
                entry.update(jersey=jersey, jerseyHand=when[:10])
            for field, value in (("picture", file), ("apart", apart), ("home", theirs), ("social", social), ("handles", handles)):
                entry.pop(field, None)
                if value:
                    entry[field] = value
            entry.pop("removed", None)
            if t not in teams:
                entry["removed"] = matches_naming(entry, seen)
        if not apart and len(teams) == 1:
            # Said the same person, no team picked: so are the namesakes set apart before.
            for p in data["players"]:
                if p.get("apart") and p["team"] not in strangers and key(None, p["name"]) == key(None, new) and same_club(p.get("team"), team, club):
                    del p["apart"]
                    p["edited"] = when
        return changed


def entry_of(data: dict, player: dict) -> dict:
    """The roster's entry of a player `people` gave, added for one only a match not applied names."""
    found = next((p for p in data["players"] if key(p.get("team"), p["name"]) == key(player["team"], player["name"])), None)
    if found is None:
        data["players"].append(player)
    return found or player


def matches_naming(entry: dict, seen: dict[tuple, list[tuple[str, dict]]]) -> list[str]:
    """The matches naming a player in their team: what `removed` keeps of one who leaves it."""
    return sorted({m for m, _ in seen.get(key(entry["team"], entry["name"]), [])} | set(entry["vectors"]))


def remove_player(outputs: Path, team: str, name: str) -> None:
    """The player out of the team, until added again: the matches naming them keep their name, the review no longer offers it."""
    with changing(outputs / FILE) as data:
        found, seen = people(outputs, data)
        mine = next((p for p in found if key(p["team"], p["name"]) == key(team, name)), None)
        if mine is None:
            raise LookupError("player")
        entry = entry_of(data, mine)
        entry.update(edited=now(), removed=matches_naming(entry, seen))


def rename_in(outputs: Path, teams: list[str], old: str, new: str) -> list[str]:
    """The player `old` of `teams` named `new` in every match here, their review's page showing it at once, and nothing
    left to apply for it; returns these matches."""
    from volleyball_stats import review, review_answers

    same = lambda name: (name or "").strip().casefold() == old.strip().casefold()  # noqa: E731
    out = []
    for match in matches_of(outputs):
        cards = [c for c in named_in(match) if same(c["name"])]
        sides = {c["side"] for c in cards if c["team"] in teams}
        if not sides:
            continue
        table = identity.read_identities(match / "identities.csv")

        def renamed(entries: list[dict]) -> list[dict]:
            return [{**e, "name": new} if same(e.get("name")) and (identity.lookup(table, e["ref"]["track"], e["ref"]["frame"]) or (0,))[0] in sides else e for e in entries]

        review_answers.write_names(match, renamed(identity.read_names(match)))
        applied = files.read_json(match / review.APPLIED)
        if applied and applied.get("names"):
            files.write_text(match / review.APPLIED, json.dumps({**applied, "names": renamed(applied["names"])}))
        for file, field in ((review_answers.ABSENT, "absent"), (review_answers.PRESENT, "present")):
            if listed := files.read_json(match / file):
                listed[field] = [[t, new if int(t) in sides and same(n) else n] for t, n in listed[field]]
                files.write_changed(match / file, json.dumps(listed, ensure_ascii=False) + "\n")
        # By name alone: the other team's namesake keeps theirs.
        both = any(c["side"] not in sides for c in cards)
        for file in (pictures.PHOTO_PICKED, likeness.CHOICES):
            choices = files.read_json(match / file, {})
            if held := next((k for k in choices if same(k)), None):
                choices[new] = choices[held] if both else choices.pop(held)
                files.write_text(match / file, json.dumps(choices, indent=1, ensure_ascii=False) + "\n")
        page = (web.page_data(match / "review") or {}).get("people")
        shown = [p for p in (page or {}).values() if p.get("team") in sides and same(p.get("name"))]
        if shown:
            for p in shown:
                p["name"] = new
            web.patch_people(match / "review", page)
        out.append(match.name)
    return out
