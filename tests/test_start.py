import builtins
import sys

import pytest

from volleyball_stats import git_check, start, updates


@pytest.fixture
def broken(tmp_path, monkeypatch):
    """An install without git whose code does not start, and what was done of it."""
    done = []
    real = builtins.__import__

    def load(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "volleyball_stats" and "app" in (fromlist or ()):
            raise ImportError("broken")
        return real(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", load)
    monkeypatch.setattr(git_check, "ROOT", tmp_path)
    monkeypatch.setattr(updates, "behind", lambda root: {"behind": 1})
    monkeypatch.setattr(updates, "install", lambda root: done.append("install"))
    monkeypatch.setattr(updates, "uv", lambda: "uv")
    monkeypatch.setattr(sys, "argv", ["stats", "server"])

    class Done:
        returncode = 0

    monkeypatch.setattr(start.subprocess, "run", lambda command, **more: done.append((command[1:3], (more.get("env") or {}).get(start.HEALED))) or Done())
    monkeypatch.delenv(start.HEALED, raising=False)
    return done


def test_a_version_that_does_not_start_brings_the_newer_one_and_starts_it(broken, tmp_path):
    with pytest.raises(SystemExit) as left:
        start.main()
    assert left.value.code == 0
    assert broken == ["install", (["sync", "--inexact"], None), (["-m", "volleyball_stats.start"], "1")]
    assert not (tmp_path / updates.UNSYNCED).exists()


def test_the_failure_is_told_where_no_newer_one_would_help(broken, tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "behind", lambda root: None)
    with pytest.raises(ImportError, match="broken"):
        start.main()
    monkeypatch.setattr(updates, "behind", lambda root: {"behind": 1})
    # Brought already, it does not start either.
    monkeypatch.setenv(start.HEALED, "1")
    with pytest.raises(ImportError, match="broken"):
        start.main()
    monkeypatch.delenv(start.HEALED)
    # A git checkout is its owner's to pull.
    (tmp_path / ".git").mkdir()
    with pytest.raises(ImportError, match="broken"):
        start.main()
    assert broken == []
