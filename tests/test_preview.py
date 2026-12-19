import os

import pytest

from volleyball_stats import matches, preview, review_server, web

CODE = "window.CODE = 'old';"
DATA = {"format": web.FORMAT, "name": "one", "date": None, "title": "One", "teams": None, "rallies": [{"set": 1}]}


def put(folder, data):
    """The page online of `data` in `folder`, with its old code."""
    web.write_data(folder, dict(data))
    (folder / "index.html").write_text(f"<script>{CODE}</script>", encoding="utf-8")


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    """The outputs folder of an app with one match online, whose page has an old code and its video."""
    site, match = tmp_path / "hosted", tmp_path / "matches" / "one"
    page = site / "one"
    (page / "video").mkdir(parents=True)
    match.mkdir(parents=True)
    for folder in (page, page / "video"):
        put(folder, DATA)
    (page / "video" / "match.mp4").write_bytes(b"0123456789")
    (page / "players").mkdir()
    (page / "players" / "1.webp").write_bytes(b"picture")
    (site / "index.html").write_text("old list", encoding="utf-8")
    monkeypatch.setattr(matches, "online", lambda folder: [(match, tmp_path / "v.mp4", tmp_path / "c.json", {"site": str(site)})])
    return tmp_path


def seen(folder):
    return {p.relative_to(folder): (p.read_bytes(), p.stat().st_mtime_ns) for p in folder.rglob("*") if p.is_file()}


def test_the_pages_online_take_the_code_here_and_the_site_stays_as_it_is(outputs):
    before = seen(outputs / "hosted")

    folder = preview.ready(outputs, "none")

    assert CODE not in (folder / "one" / "index.html").read_text(encoding="utf-8")
    assert web.page_data(folder / "one" / "video")["title"] == "One"
    assert (folder / "index.html").read_text(encoding="utf-8") != "old list"
    assert seen(outputs / "hosted") == before
    # The videos are the site's own, not copied.
    assert not (folder / "one" / "video" / "match.mp4").exists()
    assert preview.file(outputs, "one/video/match.mp4") == outputs / "hosted" / "one" / "video" / "match.mp4"
    assert preview.file(outputs, "one/players/1.webp").read_bytes() == b"picture"
    assert preview.file(outputs, "../matches/one") is None


def test_made_again_only_when_something_changed(outputs):
    folder = preview.ready(outputs, "none")
    first = (folder / "index.html").stat().st_mtime_ns

    assert (preview.ready(outputs, "none") / "index.html").stat().st_mtime_ns == first

    data = outputs / "hosted" / "one" / "data.js"
    os.utime(data, ns=(1, 1))
    assert (preview.ready(outputs, "none") / "index.html").stat().st_mtime_ns != first


def test_a_page_of_another_data_format_keeps_its_code(outputs):
    put(outputs / "hosted" / "one", {**DATA, "format": web.FORMAT - 1})

    assert CODE in (preview.ready(outputs, "none") / "one" / "index.html").read_text(encoding="utf-8")


def test_the_server_answers_its_pages_files_and_nothing_without_a_site(outputs, monkeypatch):
    page = review_server.preview_page("/preview/one/video/", outputs, "none")
    assert (page.status, page.kind) == (200, "text/html; charset=utf-8") and page.cookie.startswith("video_key=")
    assert review_server.preview_page("/preview/one/video/match.mp4", outputs, "none").body.name == "match.mp4"
    assert review_server.preview_page("/preview/one", outputs, "none").location == "/preview/one/"
    assert review_server.preview_page("/preview/nothing.js", outputs, "none").status == 404

    monkeypatch.setattr(matches, "online", lambda folder: [])
    assert review_server.preview_page("/preview/", outputs, "none").status == 404


def test_a_preview_that_cannot_be_made_says_so(outputs, capsys):
    (outputs / "hosted" / "one" / "data.js").write_text("broken", encoding="utf-8")

    page = review_server.preview_page("/preview/", outputs, "none")

    assert page.status == 500 and "preview:" in capsys.readouterr().err
    assert not (outputs / "preview").exists() and not (outputs / "preview.new").exists()
