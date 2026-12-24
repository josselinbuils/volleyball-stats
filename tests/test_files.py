import os
import threading
import time

import numpy as np
import pytest

from volleyball_stats import files
from volleyball_stats.files import replacing, write_changed, write_text


class TestReplacing:
    def test_keeps_the_previous_file_when_writing_stops_halfway_and_leaves_no_temporary_file(self, tmp_path):
        path = tmp_path / "answers.json"
        write_text(path, "old")

        with pytest.raises(KeyboardInterrupt):
            with replacing(path) as f:
                f.write("half")
                raise KeyboardInterrupt

        assert path.read_text(encoding="utf-8") == "old" and [p.name for p in tmp_path.iterdir()] == ["answers.json"]
        write_text(path, "new")
        assert path.read_text(encoding="utf-8") == "new" and [p.name for p in tmp_path.iterdir()] == ["answers.json"]


def test_write_changed_leaves_the_same_text_untouched(tmp_path):
    path = tmp_path / "source.json"
    write_changed(path, "a")
    os.utime(path, (1, 1))

    write_changed(path, "a")
    assert path.stat().st_mtime_ns == 1_000_000_000
    write_changed(path, "b")
    assert path.read_text(encoding="utf-8") == "b"


def test_under_names_only_files_inside_the_folder_its_links_followed(tmp_path):
    site = tmp_path / "site"
    (site / "a").mkdir(parents=True)
    (site / "a" / "b.js").write_text("b", encoding="utf-8")
    (tmp_path / "secret.js").write_text("no", encoding="utf-8")
    (tmp_path / "video.mp4").write_bytes(b"v")
    assert files.under(site, "/a/b.js") == site / "a" / "b.js"
    try:
        (site / "video.mp4").symlink_to(tmp_path / "video.mp4")
    except OSError:  # Windows without the right to make links
        pass
    else:
        assert files.under(site, "video.mp4") == site / "video.mp4"
    for rel in ("", "/", "a", "../secret.js", "a/../../secret.js", "..\\secret.js", f"{tmp_path}/secret.js", "C:/secret.js", "C:secret.js", "a/b.js:stream", "a/./b.js"):
        assert files.under(site, rel) is None, rel


class TestFetched:
    def test_kept_only_with_its_hash(self, tmp_path):
        import hashlib

        path, good = tmp_path / "models" / "w.pth", b"weights"
        with pytest.raises(OSError):
            files.fetched(path, hashlib.sha256(good).hexdigest(), lambda to: to.write_bytes(b"cut"))
        assert not path.exists() and list(path.parent.iterdir()) == []
        files.fetched(path, hashlib.sha256(good).hexdigest(), lambda to: to.write_bytes(good))
        assert path.read_bytes() == good


def test_a_lock_is_held_by_one_at_a_time(tmp_path):
    done, inside = [], threading.Event()

    def other():
        inside.wait(5)
        with files.alone(tmp_path / "locks" / "site.lock"):
            done.append("other")

    thread = threading.Thread(target=other)
    thread.start()
    with files.alone(tmp_path / "locks" / "site.lock"):
        inside.set()
        time.sleep(0.1)
        done.append("first")
    thread.join(5)
    assert done == ["first", "other"]


def test_a_cache_missing_or_cut_short_is_read_as_none(tmp_path):
    path = tmp_path / "cache.npz"
    assert files.read_npz(path) is None

    np.savez(path, a=np.arange(3))
    assert files.read_npz(path)["a"].tolist() == [0, 1, 2]

    whole = path.read_bytes()
    for left in (0, 4, len(whole) // 2, len(whole) - 5):
        path.write_bytes(whole[:left])
        assert files.read_npz(path) is None


def test_a_picture_is_written_and_read_whatever_its_path(tmp_path):
    path = tmp_path / "Hélène" / "carte.png"
    path.parent.mkdir()
    picture = np.arange(24, dtype=np.uint8).reshape(2, 4, 3)

    files.write_image(path, picture)

    assert np.array_equal(files.read_image(path), picture) and [p.name for p in path.parent.iterdir()] == ["carte.png"]
    assert files.read_image(tmp_path / "none.png") is None
    path.write_bytes(b"")
    assert files.read_image(path) is None
