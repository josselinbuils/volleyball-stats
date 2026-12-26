"""The `stats` command: the app, or, when this version's code does not start, the newer one that does.

An install without git brings itself up to date from the app once it runs (`app.auto_update`): a version that cannot start
would stay for good, its repair on the branch never fetched.
"""

import os
import subprocess
import sys

from volleyball_stats import git_check, updates

# Set for the start that follows: a newer version that does not start either is told, not fetched again.
HEALED = "VOLLEYBALL_STATS_HEALED"


def heal() -> bool:
    """The branch's code brought, its libraries too, where it is newer than this one; False when nothing was."""
    root = git_check.ROOT
    if os.environ.get(HEALED) or updates.git(root) or not updates.behind(root):
        return False
    print("This version does not start: bringing the newer one", file=sys.stderr, flush=True)
    updates.install(root)
    if uv := updates.uv():
        unsynced = root / updates.UNSYNCED
        unsynced.touch()
        # The libraries only: Windows refuses to replace the `stats.exe` running (`app.update`).
        if not subprocess.run([uv, "sync", "--inexact", "--no-install-project", "--project", str(root)], timeout=1800).returncode:
            unsynced.unlink()
    return True


def main() -> None:
    try:
        from volleyball_stats import app, review_server  # noqa: F401
    except Exception:
        if not heal():
            raise
        sys.exit(subprocess.run([sys.executable, "-m", "volleyball_stats.start", *sys.argv[1:]], env={**os.environ, HEALED: "1"}).returncode)
    app.main()


if __name__ == "__main__":
    main()
