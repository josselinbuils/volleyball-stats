import json
import os
from pathlib import Path

import pytest

from volleyball_stats import relocate

NAME = "2026-12-10-a-vs-b"


def make(app: Path, folder: Path | None = None, name: str = NAME) -> Path:
    """An app with a match, kept in `folder` (linked) or in the app itself."""
    home = folder or app
    (home / "outputs/matches" / name).mkdir(parents=True)
    (home / "data/matches" / name / "copies").mkdir(parents=True)
    (home / "data/matches" / name / "copies/light.mp4").write_bytes(b"light")
    (home / "data/matches" / name / "video.mp4").write_bytes(b"v" * 3000)
    (home / "outputs/matches" / name / "source.json").write_text("{}", encoding="utf-8")
    light = home / "data/matches" / name / "copies/light.mp4"
    publish = home / "outputs/matches" / name / "publish.json"
    publish.write_text(json.dumps({"light": str(light), "url": "https://x/"}), encoding="utf-8")
    os.utime(publish, (1_700_000_000, 1_700_000_000))
    if folder:
        app.mkdir(parents=True, exist_ok=True)
        for part in relocate.PARTS:
            relocate.link(app / part, folder / part)
    return app


def whole(app: Path, folder: Path) -> None:
    """`app` reaches its match, which is in `folder`, and nothing is left on the way."""
    for part in relocate.PARTS:
        assert relocate.same(app / part, folder / part)
        assert not (folder / part / relocate.MOVED).exists() and not relocate.partial(folder / part).exists()
        assert not (app / f"{part}.moved").exists()
    assert (app / "data/matches" / NAME / "video.mp4").read_bytes() == b"v" * 3000
    publish = app / "outputs/matches" / NAME / "publish.json"
    light = json.loads(publish.read_text(encoding="utf-8"))["light"]
    assert (app / light).read_bytes() == b"light"
    assert publish.stat().st_mtime == pytest.approx(1_700_000_000, abs=2)


@pytest.fixture(params=["same disk", "another disk"])
def disk(request, monkeypatch):
    if request.param == "another disk":
        monkeypatch.setattr(relocate, "same_disk", lambda source, target: False)
    return request.param


@pytest.mark.parametrize("linked", [True, False])
def test_moves_the_matches(tmp_path, disk, linked):
    app = make(tmp_path / "app", tmp_path / "old" if linked else None)
    relocate.move(app, tmp_path / "new place/é")
    whole(app, tmp_path / "new place/é")
    assert relocate.is_link(app / "outputs") and not (tmp_path / "old").exists()
    # Again: nothing to do.
    relocate.move(app, tmp_path / "new place/é")
    whole(app, tmp_path / "new place/é")


@pytest.mark.skipif(os.name == "nt", reason="a file's link asks Windows for admin rights")
def test_moves_the_links_among_the_matches(tmp_path, disk):
    app = make(tmp_path / "app")
    card = tmp_path / "card"
    card.mkdir()
    (card / "video.mp4").write_bytes(b"video")
    folder = app / "data/matches" / NAME
    (folder / "linked.mp4").symlink_to(card / "video.mp4")
    (folder / "card").symlink_to(card, target_is_directory=True)
    (folder / "gone.mp4").symlink_to(card / "gone.mp4")

    relocate.move(app, tmp_path / "new")

    whole(app, tmp_path / "new")
    moved = tmp_path / "new/data/matches" / NAME
    assert (moved / "linked.mp4").is_symlink() and (moved / "linked.mp4").read_bytes() == b"video"
    assert os.readlink(moved / "card") == str(card) and os.readlink(moved / "gone.mp4") == str(card / "gone.mp4")


def test_moves_a_folder_linked_among_the_matches(tmp_path, disk):
    """A junction on Windows: it leads to the same place, and what it leads to is neither copied nor removed; one whose folder
    is gone goes along."""
    app = make(tmp_path / "app")
    card, gone = tmp_path / "card", tmp_path / "gone & away"
    for folder in (card, gone):
        folder.mkdir()
        (folder / "video.mp4").write_bytes(b"video")
        relocate.link(app / "data/matches" / NAME / folder.name, folder)
    (gone / "video.mp4").unlink()
    gone.rmdir()

    relocate.move(app, tmp_path / "new")

    whole(app, tmp_path / "new")
    moved = tmp_path / "new/data/matches" / NAME
    assert relocate.is_link(moved / "card") and relocate.leads(moved / "card") == str(card)
    assert relocate.is_link(moved / gone.name) and relocate.leads(moved / gone.name) == str(gone)
    # Its copy is held: nothing is copied again.
    relocate.copy(tmp_path / "new/data", tmp_path / "again")
    assert not list(relocate.to_copy(tmp_path / "new/data", tmp_path / "again"))
    assert (card / "video.mp4").read_bytes() == b"video"


def test_moves_them_back_into_the_app(tmp_path, disk):
    app = make(tmp_path / "app", tmp_path / "old")
    relocate.move(app, app)
    whole(app, app)
    assert not relocate.is_link(app / "outputs")


@pytest.mark.parametrize("folder", ["new", "old", "next", "app"])
def test_links_the_folder_the_app_moves_to(tmp_path, disk, folder):
    app = make(tmp_path / "app", None if folder == "app" else tmp_path / "old")
    relocate.move(app, tmp_path / folder, tmp_path / "next")
    whole(tmp_path / "next", tmp_path / folder)
    # The video's copies found from the app's folder, the one left still leading to them.
    publish = tmp_path / "next/outputs/matches" / NAME / "publish.json"
    assert json.loads(publish.read_text(encoding="utf-8"))["light"] == f"data/matches/{NAME}/copies/light.mp4"
    # The app left still works, should what follows fail; then it goes on.
    whole(app, tmp_path / folder)
    relocate.move(app, tmp_path / folder, tmp_path / "next")
    whole(tmp_path / "next", tmp_path / folder)


def test_a_first_install_links_its_folder(tmp_path):
    relocate.move(tmp_path / "app", tmp_path / "matches", tmp_path / "app")
    assert relocate.same(tmp_path / "app/outputs", tmp_path / "matches/outputs") and (tmp_path / "matches/data").is_dir()


def test_a_first_install_takes_the_matches_kept_there(tmp_path):
    make(tmp_path / "gone", tmp_path / "matches")
    relocate.move(tmp_path / "app", tmp_path / "matches")
    whole(tmp_path / "app", tmp_path / "matches")


def test_an_install_without_a_match_takes_those_of_the_folder(tmp_path, disk):
    make(tmp_path / "gone", tmp_path / "matches")
    app = tmp_path / "app"
    (app / "outputs/matches").mkdir(parents=True)
    (app / "data").mkdir()
    (app / "outputs/app.log").write_text("mine", encoding="utf-8")
    relocate.move(app, tmp_path / "matches")
    whole(app, tmp_path / "matches")
    assert (app / "outputs-1/app.log").read_text(encoding="utf-8") == "mine"


def test_refuses_before_anything_moves(tmp_path, disk, monkeypatch):
    app = make(tmp_path / "app", tmp_path / "old")
    make(tmp_path / "other", tmp_path / "taken", "2026-01-01-c-vs-d")
    (tmp_path / "mine/data").mkdir(parents=True)
    (tmp_path / "mine/data/photo.jpg").write_text("x", encoding="utf-8")
    for folder, following in [("taken", None), ("mine", None), ("old/outputs/in", None), ("new", "other")]:
        with pytest.raises(relocate.Refused):
            relocate.move(app, tmp_path / folder, tmp_path / following if following else None)
        whole(app, tmp_path / "old") if folder == "new" else None
        assert relocate.same(app / "outputs", tmp_path / "old/outputs")
    assert (tmp_path / "mine/data/photo.jpg").exists()


def test_refuses_without_the_room(tmp_path, monkeypatch):
    app = make(tmp_path / "app", tmp_path / "old")
    monkeypatch.setattr(relocate, "same_disk", lambda source, target: False)
    monkeypatch.setattr(relocate.shutil, "disk_usage", lambda path: relocate.shutil._ntuple_diskusage(1, 1, 1))
    with pytest.raises(relocate.Refused, match="room"):
        relocate.move(app, tmp_path / "new")
    assert not (tmp_path / "new").exists()


@pytest.mark.parametrize("linked", [True, False])
@pytest.mark.parametrize("into", ["new", "app", "next"])
def test_cut_off_anywhere_it_goes_on(tmp_path, disk, linked, into, monkeypatch):
    """Every step that changes the disk fails in turn: run again, the matches are all there."""
    if into == "app" and not linked:
        pytest.skip("already there")
    steps = [(relocate.os, "rename"), (relocate.os, "replace"), (relocate, "link"), (relocate.shutil, "copystat"), (relocate.shutil, "rmtree"), (Path, "unlink"), (Path, "write_text")]
    cut = 0
    while True:
        base = tmp_path / str(cut)
        app = make(base / "app", base / "old" if linked else None)
        left = [cut]
        with monkeypatch.context() as patch:
            for owner, name in steps:

                def step(*args, _do=getattr(owner, name), **kwargs):
                    left[0] -= 1
                    if left[0] < 0:
                        raise KeyboardInterrupt
                    return _do(*args, **kwargs)

                patch.setattr(owner, name, step)
            try:
                relocate.move(app, base / into, base / "next")
                done = True
            except KeyboardInterrupt:
                done = False
        relocate.move(app, base / into, base / "next")
        whole(base / "next", base / into)
        # At most the empty folder stays.
        assert not any((base / "old").rglob("*"))
        if done:
            assert cut > 3
            return
        cut += 1
