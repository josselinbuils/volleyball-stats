import os
import threading

import pytest

from volleyball_stats import git_check, jobs

# The commands the tests start (`python -m volleyball_stats.X`) fetch no git remote.
os.environ[git_check.CHECKED_ENV] = "1"


@pytest.fixture(autouse=True)
def stages_end():
    """A test leaves no stages telling their share (`jobs.Stages`): their thread would print into a later test's output."""
    yield
    left = [t._target.__self__ for t in threading.enumerate() if getattr(getattr(t, "_target", None), "__func__", None) is jobs.Stages.tell and not t._target.__self__.stopped.is_set()]
    for stages in left:
        stages.stopped.set()
    assert not left, f"stages left telling: {[s.plan for s in left]}"
