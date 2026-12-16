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


def test_the_club_s_teams_are_those_of_its_dialog_one_without_a_match_filled_too(outputs, monkeypatch):
    monkeypatch.setattr(club_settings, "read", lambda: {"name": "ASPOM", "teams": ["ASPOM 2", "ASPOM 1"]})
    roster.save_player(outputs, "ASPOM 1", None, to("Dora", "3"))

    assert [(t["name"], t["club"], t["matches"]) for t in roster.state(outputs)["teams"]] == [("ASPOM 1", True, 0), ("ASPOM 2", True, 1), ("ASPOM 3", False, 1), ("Rivals", False, 2)]
    assert [(p["name"], p["jersey"]) for p in team(outputs, "ASPOM 1")["players"]] == [("Dora", 3)]
    # Without a club, none is its own.
    monkeypatch.setattr(club_settings, "read", lambda: None)
    assert not any(t["club"] for t in roster.state(outputs)["teams"])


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

    # Listed in his own team, the one of his match.
    assert one(outputs, "ASPOM 2", "Bob") is None and one(outputs, "ASPOM 3", "Bob")["also"] == ["ASPOM 2"]
    lent = next(p for p in roster.active(roster.read(outputs / roster.FILE)["players"], ["ASPOM 3", "ASPOM 2"]) if (p["name"], p["team"]) == ("Bob", "ASPOM 2"))
    assert (lent["jersey"], lent["vectors"]) == (None, {"2026-11-01-a": [2.0]})

    roster.save_player(outputs, "ASPOM 3", "Bob", to("Bob", 4, teams=["ASPOM 3"]))
    assert one(outputs, "ASPOM 2", "Bob") is None and one(outputs, "ASPOM 3", "Bob")
    with pytest.raises(ValueError):
        roster.save_player(outputs, "ASPOM 3", "Bob", to("Bob", 4, teams=["ASPOM 3", "Rivals"]))


def test_a_player_added_is_their_namesake_of_another_team_only_when_said(outputs):
    roster.save_player(outputs, "ASPOM 3", None, to("Cleo", 9))
    assert (one(outputs, "ASPOM 3", "Cleo")["also"], one(outputs, "ASPOM 2", "Cleo")["also"]) == ([], [])

    roster.remove_player(outputs, "ASPOM 3", "Cleo")
    roster.save_player(outputs, "ASPOM 3", None, to("Cleo", 9, teams=["ASPOM 3", "ASPOM 2"]))
    assert (names(outputs, "ASPOM 3"), one(outputs, "ASPOM 2", "Cleo")["also"]) == (["Ana", "Bob"], ["ASPOM 3"])


def test_a_name_taken_asks_before_making_two_players_one(outputs):
    with pytest.raises(roster.Exists):
        roster.save_player(outputs, "ASPOM 3", "Bob", to("Ana", 4))
    assert given(outputs, "2026-11-01-a")[:2] == ["Ana", "Bob"]

    roster.save_player(outputs, "ASPOM 2", "Cleo", to("Ana", 12), merge=True)
    assert names(outputs, "ASPOM 2") == ["Ana"] and given(outputs, "2026-11-08-b") == ["Ana", "Ana"]


def test_a_player_removed_stays_out_until_added_again(outputs):
    roster.remove_player(outputs, "ASPOM 3", "Bob")
    roster.remove_player(outputs, "ASPOM 2", "Cleo")
    assert names(outputs, "ASPOM 3") == ["Ana"] and names(outputs, "ASPOM 2") == ["Ana"]
    assert "Bob" in given(outputs, "2026-11-01-a")
    assert "Bob" not in [p["name"] for p in roster.active(roster.read(outputs / roster.FILE)["players"], [])]

    match(outputs, "2026-11-15-c", ["ASPOM 3", "Others"], {(1, 1): ("Bob", 5)})
    assert names(outputs, "ASPOM 3") == ["Ana"]
    roster.save_player(outputs, "ASPOM 3", None, to("Bob", 5))
    assert names(outputs, "ASPOM 3") == ["Ana", "Bob"]


def test_out_of_a_team_whose_matches_name_them_the_one_there_is_someone_else(outputs):
    roster.save_player(outputs, "ASPOM 3", "Ana", to("Anna", 7, teams=["ASPOM 3"]))

    assert names(outputs, "ASPOM 2") == ["Ana", "Cleo"] and given(outputs, "2026-11-08-b") == ["Ana", "Cleo"]
    assert (one(outputs, "ASPOM 2", "Ana")["also"], one(outputs, "ASPOM 3", "Anna")["also"]) == ([], [])
    # Named alike again, they stay two until said one.
    roster.save_player(outputs, "ASPOM 3", "Anna", to("Ana", 7, teams=["ASPOM 3"], apart=True))
    assert (one(outputs, "ASPOM 3", "Ana")["also"], one(outputs, "ASPOM 3", "Ana")["namesakes"]) == ([], ["ASPOM 2"])
    roster.save_player(outputs, "ASPOM 3", "Ana", to("Ana", 7, teams=["ASPOM 3"]))
    assert one(outputs, "ASPOM 3", "Ana")["also"] == ["ASPOM 2"]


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
    roster.save_player(outputs, "ASPOM 4", None, to("Dora", 3))
    roster.team_renamed(outputs / roster.FILE, outputs, "ASPOM 4", "ASPOM 5")

    assert names(outputs, "ASPOM 5") == ["Dora"] and "ASPOM 4" not in [t["name"] for t in roster.state(outputs)["teams"]]


def test_the_app_s_screen_reads_and_edits_them(outputs, monkeypatch):
    monkeypatch.setattr(app, "OUTPUTS", outputs)
    ask = lambda method, route, query="", body=None: app.handle(method, f"/app/{route}", query, body, list, offered=lambda: [["Ana"], []])  # noqa: E731

    assert [t["name"] for t in json.loads(ask("GET", "teams")[0])["teams"]] == ["ASPOM 2", "ASPOM 3", "Rivals"]
    assert ask("GET", "teams/picture", "file=players/Ana.jpg&match=2026-11-01-a")[:2] == (b"2026-11-01-a Ana", "image/jpeg")
    assert ask("GET", "teams/picture", "file=../roster.json")[2] == 404
    taken = ask("POST", "teams/player", body={"team": "ASPOM 3", "name": "Bob", "to": to("Ana")})
    assert taken[2] == 409 and json.loads(taken[0]) == {"error": "exists", "name": "Ana"}
    added = ask("POST", "teams/player", body={"team": "ASPOM 1", "name": None, "to": to("Dora", 3)})
    assert added[2] == 200 and json.loads(added[0])["roster"] == [["Ana"], []]
    assert ask("POST", "teams/player/remove", body={"team": "ASPOM 1", "name": "Dora"})[2] == 200
    assert ask("POST", "teams/player/remove", body={"team": "ASPOM 1", "name": "Dora"})[2] == 400


def test_a_player_of_two_teams_is_listed_in_their_own_only(outputs):
    # A match in each: not known, each lists her.
    assert (one(outputs, "ASPOM 3", "Ana")["home"], one(outputs, "ASPOM 2", "Ana")["home"]) == (None, None)

    roster.save_player(outputs, "ASPOM 3", "Ana", to("Ana", 7, teams=["ASPOM 3", "ASPOM 2"], home="ASPOM 2"))

    assert names(outputs, "ASPOM 3") == ["Bob"]
    ana = one(outputs, "ASPOM 2", "Ana")
    assert (ana["home"], ana["also"], ana["jersey"]) == ("ASPOM 2", ["ASPOM 3"], 12)
    # An edit that says nothing of it keeps it; out of her own team, she is the other's.
    roster.save_player(outputs, "ASPOM 2", "Ana", to("Ana", 12, teams=["ASPOM 2", "ASPOM 3"]))
    assert names(outputs, "ASPOM 3") == ["Bob"]
    roster.remove_player(outputs, "ASPOM 2", "Ana")
    assert (names(outputs, "ASPOM 2"), one(outputs, "ASPOM 3", "Ana")["home"]) == (["Cleo"], "ASPOM 3")


def test_a_player_s_own_team_is_the_one_of_most_matches_until_said(outputs, monkeypatch):
    match(outputs, "2026-11-15-c", ["ASPOM 3", "Rivals"], {(1, 1): ("Ana", 7)})

    assert names(outputs, "ASPOM 2") == ["Cleo"]
    assert (one(outputs, "ASPOM 3", "Ana")["home"], one(outputs, "ASPOM 3", "Ana")["also"]) == ("ASPOM 3", ["ASPOM 2"])
    # One of the club's, when her other team is not.
    monkeypatch.setattr(club_settings, "read", lambda: {"name": "ASPOM", "teams": ["ASPOM 2"]})
    assert (one(outputs, "ASPOM 2", "Ana")["home"], one(outputs, "ASPOM 2", "Ana")["also"]) == ("ASPOM 2", ["ASPOM 3"])



def test_a_player_s_consent_is_dated_and_shared_by_their_teams(outputs, monkeypatch):
    times = iter(["2026-12-16T10:00:00", "2026-12-17T10:00:00", "2026-12-18T10:00:00", "2026-12-19T10:00:00"])
    monkeypatch.setattr(roster, "now", lambda: next(times))
    both = ["ASPOM 3", "ASPOM 2"]
    assert not one(outputs, "ASPOM 3", "Ana")["social"] and one(outputs, "ASPOM 3", "Ana")["since"] is None

    roster.save_player(outputs, "ASPOM 3", "Ana", to("Ana", 7, teams=both, social=True, handles={"instagram": " @ana.v ", "tiktok": ""}))
    for where in both:
        ana = one(outputs, where, "Ana")
        assert ana["social"] and ana["since"] == "2026-12-16T10:00:00" and ana["handles"] == {"instagram": "ana.v"}

    # Saved again unchanged, or without saying: the date and the handles stay.
    roster.save_player(outputs, "ASPOM 2", "Ana", to("Ana", 12, teams=both, social=True))
    roster.save_player(outputs, "ASPOM 3", "Ana", to("Ana", 7, teams=both))
    assert one(outputs, "ASPOM 2", "Ana")["since"] == "2026-12-16T10:00:00" and one(outputs, "ASPOM 2", "Ana")["handles"] == {"instagram": "ana.v"}

    roster.save_player(outputs, "ASPOM 2", "Ana", to("Ana", 12, teams=both, social=False))
    assert not one(outputs, "ASPOM 3", "Ana")["social"]
    kept = {p["team"]: p["social"] for p in roster.read(outputs / roster.FILE)["players"] if p["name"] == "Ana"}
    assert kept == {t: [["2026-12-16T10:00:00", True], ["2026-12-19T10:00:00", False]] for t in both}


@pytest.mark.parametrize("handle", ["ana v", "ana@v", "a" * 31])
def test_refuses_a_handle_no_network_takes(outputs, handle):
    with pytest.raises(ValueError, match="handle"):
        roster.save_player(outputs, "ASPOM 3", "Bob", to("Bob", 4, handles={"tiktok": handle}))
