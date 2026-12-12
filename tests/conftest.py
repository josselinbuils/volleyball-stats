import os
import tempfile
import threading

import pytest

from volleyball_stats import decode, git_check, jobs

# The commands the tests start (`python -m volleyball_stats.X`) fetch no git remote.
os.environ[git_check.CHECKED_ENV] = "1"


@pytest.fixture(autouse=True)
def stages_end():
    """A test leaves no stages telling their share (`jobs.Stages`): their thread would print into a later test's output."""
    yield
    telling = [t._args for t in threading.enumerate() if getattr(t, "_target", None) is jobs.tell_every]
    left = [stages for ref, stopped in telling if (stages := ref()) is not None and not stopped.is_set()]
    for stages in left:
        stages.stopped.set()
    assert not left, f"stages left telling: {[s.plan for s in left]}"


@pytest.fixture(autouse=True)
def own_temp(tmp_path_factory, monkeypatch):
    """What a test puts in the system's temporary folder (the commands it starts) and `decode.timestamps`' cache go in a
    folder of their own, removed with the test's when it passes: the suite leaves nothing in /tmp or %TEMP%."""
    folder = str(tmp_path_factory.mktemp("temp"))
    monkeypatch.setattr(tempfile, "tempdir", folder)
    monkeypatch.setenv(decode.TIMES_ENV, folder)
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, folder)
