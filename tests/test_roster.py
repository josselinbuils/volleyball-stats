import json

import pytest

from volleyball_stats import app, club_settings, identity, roster


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    """Two matches of ASPOM 3, one of ASPOM 2: Ana plays in both teams, Rival against them."""
    monkeypatch.setattr(club_settings, "read", lambda: {"name": "ASPOM", "teams": ["ASPOM 3", "ASPOM 2"]})
    match(tmp_path, "2026-11-01-a", ["ASPOM 3", "Rivals"], {(1, 1): ("Ana", 7), (1, 2): ("Bob", 4), (2, 1): ("Rival", 9), (2, 2): ("Joueur 5", 5)})
    match(tmp_path, "2026-11-08-b", ["Rivals", "ASPOM 2"], {(2, 1): ("Ana", 12), (2, 2): ("Cleo", None)})
    write(tmp_path, [player("Ana", "ASPOM 3", 7, {"2026-11-01-a": [1.0]}), player("Bob", "ASPOM 3", 4, {"2026-11-01-a": [2.0]}), player("Ana", "ASPOM 2", 12, {"2026-11-08-b": [3.0]})])
    return tmp_path


def player(name, team, jersey, vectors=None):
    return {"name": name, "team": team, "jersey": jersey, "vectors": vectors or {}}


def write(outputs, players, **more):
    (outputs / roster.FILE).write_text(json.dumps({"players": players, **more}), encoding="utf-8")


def match(outputs, name, teams, named):
    folder = outputs / "matches" / name
    (folder / "review" / "players").mkdir(parents=True)
    (folder / "teams.json").write_text(json.dumps({"teams": [{"name": t} for t in teams]}), encoding="utf-8")
    (folder / "review" / "data.js").write_text("window.MATCH_DATA = " + json.dumps({"v": "1", "people": {f"{t}-{n}": {"team": t, "name": given} for (t, n), (given, _) in named.items()}}) + ";\n", encoding="utf-8")
    (folder / "review" / "index.html").write_text("data.js?v=1", encoding="utf-8")
    table, entries, shown = ["track,start_frame,end_frame,team,identity"], [], {}
    for track, ((team, number), (given, jersey)) in enumerate(sorted(named.items()), 1):
        table.append(f"{track},0,100,{team},{number}")
        entries.append({"ref": {"track": track, "frame": 10}, "name": given, "jersey": jersey})
        file = f"players/{given}.jpg"
        (folder / "review" / file).write_bytes(f"{name} {given}".encode())
        shown[file] = {"track": track, "frame": 10}
    (folder / "identities.csv").write_text("\n".join(table) + "\n", encoding="utf-8")
    (folder / identity.NAMES).write_text(json.dumps({"players": entries}), encoding="utf-8")
    (folder / roster.pictures.PHOTO_SHOWN).write_text(json.dumps(shown), encoding="utf-8")


def team(outputs, name):
    return next(t for t in roster.state(outputs)["teams"] if t["name"] == name)


def one(outputs, where, name):
    return next((p for p in team(outputs, where)["players"] if p["name"] == name), None)


def names(outputs, where):
    return [p["name"] for p in team(outputs, where)["players"]]


def given(outputs, name):
    return [n["name"] for n in identity.read_names(outputs / "matches" / name)]


def to(name, jersey=None, **more):
    return {"name": name, "jersey": jersey, **more}


def test_the_club_s_teams_first_with_their_players_those_of_a_match_not_applied_too(outputs):
    teams = roster.state(outputs)["teams"]

    assert [(t["name"], t["club"], t["matches"], [p["name"] for p in t["players"]]) for t in teams] == [("ASPOM 2", True, 1, ["Ana", "Cleo"]), ("ASPOM 3", True, 1, ["Ana", "Bob"]), ("Rivals", False, 2, ["Rival"])]
    ana = one(outputs, "ASPOM 3", "Ana")
    assert (ana["jersey"], ana["also"]) == (7, ["ASPOM 2"])
    # Her own team's picture first, the other team's to choose from.
    assert ana["picture"] == {"match": "2026-11-01-a", "file": "players/Ana.jpg"}
    assert [c["match"] for c in ana["choices"]] == ["2026-11-01-a", "2026-11-08-b"]


def test_a_team_added_filled_and_removed(outputs):
    roster.add_team(outputs, " ASPOM 1 ")
    with pytest.raises(roster.Exists):
        roster.add_team(outputs, "aspom 1")
    roster.save_player(outputs, "ASPOM 1", None, to("Dora", "3"))
    assert [(p["name"], p["jersey"]) for p in team(outputs, "ASPOM 1")["players"]] == [("Dora", 3)]

    roster.remove_team(outputs, "ASPOM 1")
    assert "ASPOM 1" not in [t["name"] for t in roster.state(outputs)["teams"]]
    with pytest.raises(ValueError, match="matches"):
        roster.remove_team(outputs, "ASPOM 2")


def test_a_player_renamed_is_in_every_match_and_team_of_the_club(outputs):
    changed = roster.save_player(outputs, "ASPOM 3", "Ana", to("Anna", 7, teams=["ASPOM 3", "ASPOM 2"]))

    assert changed == ["2026-11-01-a", "2026-11-08-b"]
    assert given(outputs, "2026-11-01-a") == ["Anna", "Bob", "Rival", "Joueur 5"] and given(outputs, "2026-11-08-b") == ["Anna", "Cleo"]
    assert names(outputs, "ASPOM 3") == ["Anna", "Bob"] and names(outputs, "ASPOM 2") == ["Anna", "Cleo"]
    page = roster.web.page_data(outputs / "matches" / "2026-11-08-b" / "review")
    assert [p["name"] for p in page["people"].values()] == ["Anna", "Cleo"]
    # Each team's number its own.
    assert (one(outputs, "ASPOM 3", "Anna")["jersey"], one(outputs, "ASPOM 2", "Anna")["jersey"]) == (7, 12)
    assert all(p["was"] == ["Ana"] for p in roster.read(outputs / roster.FILE)["players"] if p["name"] == "Anna")


def test_a_number_changes_in_its_team_only(outputs):
    roster.save_player(outputs, "ASPOM 3", "Ana", to("Ana", 8, teams=["ASPOM 3", "ASPOM 2"]))

    assert (one(outputs, "ASPOM 3", "Ana")["jersey"], one(outputs, "ASPOM 2", "Ana")["jersey"]) == (8, 12)


def test_two_players_of_one_name_apart_are_changed_alone(outputs):
    roster.save_player(outputs, "ASPOM 3", "Ana", to("Ana", 7, apart=True))
    assert (one(outputs, "ASPOM 3", "Ana")["also"], one(outputs, "ASPOM 3", "Ana")["namesakes"]) == ([], ["ASPOM 2"])
    assert len(one(outputs, "ASPOM 3", "Ana")["choices"]) == 1

    roster.save_player(outputs, "ASPOM 3", "Ana", to("Anaïs", 7, apart=True))
    assert given(outputs, "2026-11-08-b") == ["Ana", "Cleo"] and names(outputs, "ASPOM 2") == ["Ana", "Cleo"]

    roster.save_player(outputs, "ASPOM 3", "Anaïs", to("Ana", 7, apart=True))
    roster.save_player(outputs, "ASPOM 3", "Ana", to("Ana", 7))
    assert one(outputs, "ASPOM 2", "Ana")["also"] == ["ASPOM 3"]


def test_a_player_lent_to_another_team_is_offered_there_by_their_looks(outputs):
    roster.save_player(outputs, "ASPOM 3", "Bob", to("Bob", 4, teams=["ASPOM 3", "ASPOM 2"]))

    bob = one(outputs, "ASPOM 2", "Bob")
    assert bob["jersey"] is None and bob["also"] == ["ASPOM 3"]
    lent = next(p for p in roster.active(roster.read(outputs / roster.FILE)["players"], ["ASPOM 3", "ASPOM 2"]) if (p["name"], p["team"]) == ("Bob", "ASPOM 2"))
    assert lent["vectors"] == {"2026-11-01-a": [2.0]}

    roster.save_player(outputs, "ASPOM 3", "Bob", to("Bob", 4, teams=["ASPOM 3"]))
    assert one(outputs, "ASPOM 2", "Bob") is None and one(outputs, "ASPOM 3", "Bob")
    with pytest.raises(ValueError):
        roster.save_player(outputs, "ASPOM 3", "Bob", to("Bob", 4, teams=["ASPOM 3", "Rivals"]))


def test_a_name_taken_asks_before_making_two_players_one(outputs):
    with pytest.raises(roster.Exists):
        roster.save_player(outputs, "ASPOM 3", "Bob", to("Ana", 4))
    assert given(outputs, "2026-11-01-a")[:2] == ["Ana", "Bob"]

    roster.save_player(outputs, "ASPOM 2", "Cleo", to("Ana", 12), merge=True)
    assert names(outputs, "ASPOM 2") == ["Ana"] and given(outputs, "2026-11-08-b") == ["Ana", "Ana"]


def test_a_player_removed_is_back_once_another_match_names_them(outputs):
    roster.remove_player(outputs, "ASPOM 3", "Bob")
    roster.remove_player(outputs, "ASPOM 2", "Cleo")
    assert names(outputs, "ASPOM 3") == ["Ana"] and names(outputs, "ASPOM 2") == ["Ana"]
    assert "Bob" in given(outputs, "2026-11-01-a")
    assert "Bob" not in [p["name"] for p in roster.active(roster.read(outputs / roster.FILE)["players"], [])]

    match(outputs, "2026-11-15-c", ["ASPOM 3", "Others"], {(1, 1): ("Bob", 5)})
    assert names(outputs, "ASPOM 3") == ["Ana", "Bob"]


def test_a_picture_chosen_from_a_match_or_sent(outputs):
    roster.save_player(outputs, "ASPOM 3", "Ana", to("Ana", 7, teams=["ASPOM 3", "ASPOM 2"], picture={"match": "2026-11-08-b", "file": "players/Ana.jpg"}))
    for where in ("ASPOM 3", "ASPOM 2"):
        ana = one(outputs, where, "Ana")
        assert ana["chosen"] and roster.picture(outputs, ana["picture"]["file"]).read_bytes() == b"2026-11-08-b Ana"

    roster.save_player(outputs, "ASPOM 3", "Ana", to("Ana", 7, teams=["ASPOM 3", "ASPOM 2"], picture=None))
    assert not one(outputs, "ASPOM 3", "Ana")["chosen"]
    assert roster.picture(outputs, "../roster.json") is None and roster.picture(outputs, "data.js", "2026-11-01-a") is None and roster.picture(outputs, "players/Ana.jpg", "..") is None


@pytest.mark.parametrize("wrong", [to(""), to("Joueur 4"), to("Eve", 100), to("Eve", "x")])
def test_refuses_a_player_without_a_name_or_with_a_wrong_number(outputs, wrong):
    with pytest.raises(ValueError):
        roster.save_player(outputs, "ASPOM 3", None, wrong)


def test_the_players_of_no_match_follow_their_team_s_new_name(outputs):
    roster.add_team(outputs, "ASPOM 4")
    roster.save_player(outputs, "ASPOM 4", None, to("Dora", 3))
    roster.team_renamed(outputs / roster.FILE, outputs, "ASPOM 4", "ASPOM 5")

    assert names(outputs, "ASPOM 5") == ["Dora"] and "ASPOM 4" not in [t["name"] for t in roster.state(outputs)["teams"]]


def test_the_app_s_screen_reads_and_edits_them(outputs, monkeypatch):
    monkeypatch.setattr(app, "OUTPUTS", outputs)
    ask = lambda method, route, query="", body=None: app.handle(method, f"/app/{route}", query, body, list, offered=lambda: [["Ana"], []])  # noqa: E731

    assert [t["name"] for t in json.loads(ask("GET", "teams")[0])["teams"]] == ["ASPOM 2", "ASPOM 3", "Rivals"]
    assert ask("GET", "teams/picture", "file=players/Ana.jpg&match=2026-11-01-a")[:2] == (b"2026-11-01-a Ana", "image/jpeg")
    assert ask("GET", "teams/picture", "file=../roster.json")[2] == 404
    answer = ask("POST", "teams/add", body={"team": "ASPOM 1"})
    assert answer[2] == 200 and json.loads(answer[0])["roster"] == [["Ana"], []]
    taken = ask("POST", "teams/player", body={"team": "ASPOM 3", "name": "Bob", "to": to("Ana")})
    assert taken[2] == 409 and json.loads(taken[0]) == {"error": "exists", "name": "Ana"}
    assert ask("POST", "teams/player", body={"team": "ASPOM 1", "name": None, "to": to("Dora", 3)})[2] == 200
    assert ask("POST", "teams/player/remove", body={"team": "ASPOM 1", "name": "Dora"})[2] == 200
    assert ask("POST", "teams/player/remove", body={"team": "ASPOM 1", "name": "Dora"})[2] == 400
    assert ask("POST", "teams/remove", body={"team": "ASPOM 1"})[2] == 200
