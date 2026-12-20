import base64
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import PurePosixPath

import numpy as np
import pytest

from volleyball_stats import matches, poster, social


def contact(kind, person, team, result="play", rally=0, **extra):
    return {"type": kind, "person": person, "team": team, "result": result, "rally": rally, **extra}


def page(name="2026-12-03-aspom-1-vs-blanquefort-2", date="2026-12-03", teams=("ASPOM 1", "BLANQUEFORT 2"), club=("ASPOM 1", "ASPOM 2")):
    return {
        "name": name,
        "date": date,
        "title": None,
        "teams": [{"name": teams[0], "colour": "#ff0000"}, {"name": teams[1], "colour": "#00ff00"}],
        "club": {"name": "ASPOM Bègles", "teams": list(club)},
        "scores": ["25-20", "25-18", "25-10"],
        "rallies": [{"set": 1, "winner": 1}, {"set": 1, "winner": 1}, {"set": 1, "winner": 2}],
        "people": {
            "0": {"team": 1, "name": "Maeva"},
            "1": {"team": 1, "name": "Maeva"},
            "2": {"team": 1, "name": "Alexandre"},
            "3": {"team": 1, "name": "Joueur 3"},
            "4": {"team": 2, "name": "Zoé"},
        },
        "contacts": [
            contact("serve", 0, 1, "point", speed=52),
            contact("attack", 1, 1, "point", rally=1, attackSpeed=61),
            contact("attack", 1, 1, "error", rally=1, attackSpeed=70),
            contact("dig", 2, 1, "error", rally=2),
            contact("attack", 4, 2, "point", rally=2),
        ],
    }


def test_the_signature_is_nginx_secure_links():
    expires, token_id, key = 1767225600, "0123456789abcdef", "k" * 32
    digest = hashlib.md5(f"{expires} {token_id} {key}".encode()).digest()

    assert social.signature(token_id, key, expires) == base64.urlsafe_b64encode(digest).decode().rstrip("=")
    assert len(social.signature(token_id, key, expires)) == 22
    link = social.link("https://example.org/volleyball/", {"id": token_id, "key": key, "expires": expires})
    assert link == f"https://example.org/volleyball/social/{token_id}/{expires}/{social.signature(token_id, key, expires)}/feed.json"


def test_tokens_kept_on_the_server_off_comments_them_out_and_expired_ones_go():
    now = 1_000_000
    kept = {"id": "a" * 16, "key": "K" * 32, "expires": now + 10, "created": now - 5, "name": "Mon IA; # 2"}
    old = {"id": "b" * 16, "key": "L" * 32, "expires": now - 1, "created": now - 50, "name": "old"}

    on = social.lines_of({"on": True, "tokens": [kept, old]}, now)
    off = social.lines_of({"on": False, "tokens": [kept]}, now)

    assert on == ["# volleyball-stats social: on", f'"{"a" * 16}" "{"K" * 32}"; # {now + 10} {now - 5} Mon IA; # 2']
    assert off[1].startswith("#") and social.parse("\n".join(off)) == {"on": False, "tokens": [kept]}
    assert social.parse("\n".join(on)) == {"on": True, "tokens": [kept]}
    assert social.parse("") == {"on": False, "tokens": []}


def test_a_post_names_no_player():
    facts = json.dumps(social.post(page(), "https://e.org/m/", "https://e.org/social/__TOKEN__/m/"), ensure_ascii=False)

    assert not any(name in facts for name in ("Maeva", "Alexandre", "Zoé"))


def test_a_derby_gives_both_teams_numbers_and_no_result():
    data = page(teams=("ASPOM 1", "ASPOM 2"))

    facts = social.post(data, "https://e.org/m/", "https://e.org/social/__TOKEN__/m/")

    assert facts["result"] == "derby" and all(t["ours"] and len(t["facts"]) == 4 for t in facts["teams"])
    assert social.post(page(), "p", "b/")["result"] == "won"
    assert [t.get("facts") is None for t in social.post(page(), "p", "b/")["teams"]] == [False, True]


@pytest.mark.parametrize(("scores", "result"), [(["25-20", "25-18"], "won"), (["20-25", "25-18", "10-25"], "lost"), (["25-20", "18-25"], "draw"), ([], None)])
def test_the_result_is_our_team_s(scores, result):
    data = {**page(teams=("ASPOM 1", "PLG 2")), "scores": scores}
    other = {**page(teams=("PLG 2", "ASPOM 1")), "scores": ["-".join(reversed(s.split("-"))) for s in scores]}

    assert social.post(data, "p", "b/")["result"] == social.post(other, "p", "b/")["result"] == result


def test_a_run_of_points_ends_with_its_set_and_goes_on_past_a_replayed_rally():
    replayed = {"set": 1, "winner": None, "redo": True}
    rallies = [{"set": 1, "winner": 1}, {"set": 1, "winner": 1}, replayed, {"set": 1, "winner": 1}, {"set": 2, "winner": 1}, {"set": 2, "winner": 2}]

    facts = {f["key"]: f["value"] for f in poster.team_facts({"rallies": rallies, "contacts": []}, 1)}

    assert facts["run"] == 3


def write_page(site, folder, data):
    (site / folder).mkdir(parents=True)
    (site / folder / "data.js").write_text(f"window.DATA = {json.dumps(data)};", encoding="utf-8")


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    out = tmp_path / "outputs"
    site = out / "hosted"
    write_page(site, "2026-12-03-aspom-1-vs-blanquefort-2", page())
    write_page(site, "2026-12-07-gradignan-2-vs-aspom-1", page("2026-12-07-gradignan-2-vs-aspom-1", "2026-12-07", ("GRADIGNAN 2", "ASPOM 1")))
    write_page(site, "2026-12-10-aspom-2-vs-plg-2", page("2026-12-10-aspom-2-vs-plg-2", "2026-12-10", ("ASPOM 2", "PLG 2")))
    for name in ("2026-12-03-aspom-1-vs-blanquefort-2", "2026-12-07-gradignan-2-vs-aspom-1"):
        (out / "matches" / name).mkdir(parents=True)
        (out / "matches" / name / social.APPLIED).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(poster, "jpeg", lambda data, logo: data["name"].encode())
    return out


CONFIG = {"url": "https://example.org/volleyball/", "upload": "root@example.org:/srv/vbs/site/", "key": "k"}


def test_builds_a_post_per_applied_match_and_their_feed_newest_first(outputs):
    config = {**CONFIG, "site": str(outputs / "hosted")}
    (outputs / "social" / "2026-11-01-gone").mkdir(parents=True)
    (outputs / "social" / "2026-11-01-gone" / "post.json").write_text("{}", encoding="utf-8")

    out = social.build(outputs, config)

    feed = json.loads((out / "feed.json").read_text(encoding="utf-8"))
    assert [m["match"] for m in feed["matches"]] == ["2026-12-07-gradignan-2-vs-aspom-1", "2026-12-03-aspom-1-vs-blanquefort-2"]
    assert feed["club"] == "ASPOM Bègles" and feed["rules"] == social.RULES
    assert feed["matches"][0]["post"] == "https://example.org/volleyball/social/__TOKEN__/2026-12-07-gradignan-2-vs-aspom-1/post.json"
    post = json.loads((out / "2026-12-03-aspom-1-vs-blanquefort-2" / "post.json").read_text(encoding="utf-8"))
    assert post["page"] == "https://example.org/volleyball/2026-12-03-aspom-1-vs-blanquefort-2/"
    assert post["picture"].endswith("/social/__TOKEN__/2026-12-03-aspom-1-vs-blanquefort-2/post.jpg")
    assert "players" not in post and post["sets"] == ["25-20", "25-18", "25-10"]
    assert (out / "2026-12-03-aspom-1-vs-blanquefort-2" / "post.jpg").read_bytes() == b"2026-12-03-aspom-1-vs-blanquefort-2"
    assert sorted(p.name for p in out.iterdir()) == ["2026-12-03-aspom-1-vs-blanquefort-2", "2026-12-07-gradignan-2-vs-aspom-1", "feed.json"]
    # Unchanged, its files keep their time: the push skips them.
    stamp = (out / "feed.json").stat().st_mtime_ns
    social.build(outputs, config)
    assert (out / "feed.json").stat().st_mtime_ns == stamp


def test_a_match_of_the_other_machine_keeps_its_post(outputs):
    config = {**CONFIG, "site": str(outputs / "hosted")}
    elsewhere = "2026-12-10-aspom-2-vs-plg-2"

    assert (social.build(outputs, config, [elsewhere, "feed.json"]) / elsewhere / "post.json").exists()

    # Here too, its review not applied: no post, whatever is online.
    (outputs / "matches" / elsewhere).mkdir()
    assert not (social.build(outputs, config, [elsewhere]) / elsewhere).exists()


def test_the_picture_is_drawn_for_the_feed():
    picture = poster.draw(page(), None)

    assert picture.shape == (poster.H, poster.W, 3)
    assert poster.featured(page()) == 1 and poster.featured(page(teams=("GRADIGNAN 2", "ASPOM 1"))) == 2


def test_the_teams_colours_meet_without_a_dark_band():
    green, red = (0, 168, 20), (0, 0, 255)
    colours = poster.ramp(green, red)

    assert np.abs(colours[0] - green).max() < 1.5 and np.abs(colours[-1] - red).max() < 1.5
    # A plain mix is a dark brown halfway (0, 84, 137); this one keeps the ends' lightness, through orange.
    middle = colours[128]
    assert middle.sum() > 1.3 * (84 + 137) and middle[2] > middle[1] > middle[0]


# The server: the app's commands run by a shell here, nginx a fake.
@pytest.fixture
def server(tmp_path, monkeypatch):
    if not shutil.which("sh"):
        pytest.skip("no sh")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    nginx = bin_ / "nginx"
    nginx.write_text(f'#!/bin/sh\necho "$@" >> {tmp_path}/nginx.log\n', encoding="utf-8")
    nginx.chmod(0o755)
    folder = tmp_path / "srv" / "vbs"
    (folder / "site").mkdir(parents=True)
    (folder / "feedback").mkdir()
    config = {**CONFIG, "upload": f"root@example.org:{folder}/site/", "site": str(tmp_path / "outputs" / "hosted")}
    monkeypatch.setattr(social, "config_of", lambda outputs: config)

    def ssh(found, command, timeout=30):
        run = subprocess.run(["sh", "-c", command], capture_output=True, text=True, env={**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"})
        if run.returncode:
            raise RuntimeError("refused")
        return run.stdout

    monkeypatch.setattr(social, "ssh", ssh)
    return folder


def test_a_token_made_used_and_revoked_on_the_server(tmp_path, server, monkeypatch):
    (tmp_path / "outputs").mkdir()
    monkeypatch.setattr(social, "upload", lambda outputs, config: None)
    social.switch(tmp_path / "outputs", True)

    link = social.create(tmp_path / "outputs", "  Mon   IA ", 30)

    state = social.parse((server / social.TOKENS).read_text(encoding="utf-8"))
    token = state["tokens"][0]
    assert state["on"] and token["name"] == "Mon IA" and token["expires"] - token["created"] == 30 * 86400
    assert link == social.link(CONFIG["url"], token)
    assert (tmp_path / "nginx.log").read_text(encoding="utf-8").count("-s reload") == 2
    (server / social.USES).write_text(f"2026-12-17T09:00:00+00:00 {token['id']}\n2026-12-17T10:00:00+00:00 {token['id']}\n", encoding="utf-8")
    shown = social.view(tmp_path / "outputs")
    assert shown["on"] and "agreed" not in shown and shown["error"] is None
    assert [(t["name"], t["used"], t["expired"]) for t in shown["tokens"]] == [("Mon IA", "2026-12-17T10:00:00+00:00", False)]
    assert "key" not in shown["tokens"][0] and token["key"] not in json.dumps(shown)

    social.switch(tmp_path / "outputs", False)
    assert social.parse((server / social.TOKENS).read_text(encoding="utf-8")) == {"on": False, "tokens": [token]}
    assert all(line.startswith("#") for line in (server / social.TOKENS).read_text(encoding="utf-8").splitlines())

    social.revoke(tmp_path / "outputs", token["id"])
    assert social.parse((server / social.TOKENS).read_text(encoding="utf-8"))["tokens"] == []
    with pytest.raises(LookupError):
        social.revoke(tmp_path / "outputs", token["id"])


def test_a_token_needs_a_name_and_a_known_length(tmp_path, server):
    with pytest.raises(ValueError, match="days"):
        social.create(tmp_path, "IA", 366)
    with pytest.raises(ValueError, match="name"):
        social.create(tmp_path, "   ", 7)
    assert not (server / social.TOKENS).exists()


def test_the_posts_follow_only_when_on_and_a_failure_is_told_not_raised(tmp_path, server, monkeypatch):
    outputs = tmp_path / "outputs"
    outputs.mkdir()
    pushed = []
    monkeypatch.setattr(social, "upload", lambda outputs, config: pushed.append(1))

    assert social.refresh(outputs) is None and pushed == []

    social.write(social.config_of(outputs), {"on": True, "tokens": []})

    def broken(outputs, config):
        raise RuntimeError("rsync: connection closed")

    assert social.refresh(outputs) is None and pushed == [1]
    monkeypatch.setattr(social, "upload", broken)
    assert social.refresh(outputs) == "rsync: connection closed"
    assert social.view(outputs)["error"] == "rsync: connection closed"


def test_nginx_refusing_the_tokens_keeps_the_former_ones(tmp_path, server):
    (server / social.TOKENS).write_text("# volleyball-stats social: on\n", encoding="utf-8")
    (tmp_path / "bin" / "nginx").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")

    with pytest.raises(RuntimeError):
        social.create(tmp_path, "IA", 7)

    assert (server / social.TOKENS).read_text(encoding="utf-8") == "# volleyball-stats social: on\n"


def test_writes_several_lines_or_none():
    assert "printf '%s\\n' a 'b c' >" in matches.conf_command(PurePosixPath("/srv/vbs"), "x.conf", ["a", "b c"])
    assert "printf '' >" in matches.conf_command(PurePosixPath("/srv/vbs"), "x.conf", [])


def test_a_page_s_picture_is_drawn_with_its_club_s_logo(tmp_path, monkeypatch):
    drawn = []
    monkeypatch.setattr(poster, "jpeg", lambda data, logo: drawn.append((data["name"], logo)) or b"jpg")
    write_page(tmp_path, "m", {**page(), "club": {"name": "ASPOM Bègles", "logo": "club/logo.png"}})
    write_page(tmp_path, "n", page("n"))

    assert poster.of(tmp_path / "m") == b"jpg" and poster.of(tmp_path / "n") == b"jpg"
    assert drawn == [("2026-12-03-aspom-1-vs-blanquefort-2", tmp_path / "m" / "club/logo.png"), ("n", None)]
