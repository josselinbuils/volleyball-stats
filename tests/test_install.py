import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from volleyball_stats import jobs

INSTALLER = Path(__file__).parents[1] / "install.sh"
RUN = '#!/bin/sh\necho "$(pwd -P)|$*" >>"$HOME/ran"\n'


@pytest.mark.skipif(os.name == "nt" or not shutil.which("sh"), reason="install.ps1's")
class TestInstall:
    """install.sh in a home of its own, what it downloads and runs replaced by programs that only note it."""

    @pytest.fixture
    def home(self, tmp_path):
        self.program(tmp_path / "bin/uv", RUN)
        for name in ("curl", "ffmpeg", "defaults"):
            self.program(tmp_path / "bin" / name, "#!/bin/sh\n")
        return tmp_path.resolve()

    @staticmethod
    def program(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def installed(self, home, folder):
        """An install in `folder` its launcher names, its Python this one."""
        self.program(home / ".local/bin/volleyball-stats", f'#!/bin/sh\nexport PATH="/usr/bin:$PATH"\ncd "{folder}" && exec "/uv" run stats "$@"\n')
        self.program(folder / ".venv/bin/python", f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')

    @staticmethod
    def install(home, **env):
        # Read from stdin, as `curl … | sh`, from a folder that is no copy of the code.
        run = subprocess.run(
            ["sh"], input=INSTALLER.read_text(encoding="utf-8"), cwd=home, capture_output=True, text=True, encoding="utf-8",
            env={"HOME": str(home), "PATH": f"{home / 'bin'}:/usr/bin:/bin", "LC_ALL": "C", "TMPDIR": str(home), **env},
        )
        ran = home / "ran"
        return run, ran.read_text(encoding="utf-8").splitlines() if ran.exists() else []

    def test_run_again_repairs_the_install_its_launcher_names(self, home):
        folder = home / "else where" / "stats"
        self.installed(home, folder)

        run, ran = self.install(home)

        assert run.returncode == 0, run.stderr
        assert ran[0].endswith(f"install {folder}") and ran[1] == f"{folder}|sync" and ran[-1] == f"{folder}|run stats"
        assert f'cd "{folder}" && exec "{home / "bin/uv"}" run stats' in (home / ".local/bin/volleyball-stats").read_text(encoding="utf-8")
        assert not (home / "volleyball-stats").exists()

    def test_the_folder_asked_for_comes_first_and_the_usual_one_once_its_disk_is_gone(self, home):
        self.program(home / ".local/bin/volleyball-stats", f'#!/bin/sh\ncd "{home}/unplugged/stats" && exec "/uv" run stats "$@"\n')
        (home / "volleyball-stats").mkdir()
        (home / "asked").mkdir()

        assert self.install(home)[1][1] == f"{home / 'volleyball-stats'}|sync"
        assert self.install(home, VOLLEYBALL_STATS_DIR=str(home / "asked"))[1][-3] == f"{home / 'asked'}|sync"

    def test_nothing_is_replaced_under_a_running_analysis(self, home):
        folder = home / "volleyball-stats"
        self.installed(home, folder)
        record = jobs.folder(folder / "outputs") / "m.json"
        record.parent.mkdir(parents=True)
        job = {"id": "m", "kind": "run", "steps": [{"name": "run", "args": []}], "started": 0.0, "pid": os.getpid()}
        record.write_text(json.dumps(job), encoding="utf-8")

        run, ran = self.install(home)

        assert run.returncode == 1 and "Volleyball Stats is still working" in run.stdout and not ran

        # Ended, it installs.
        record.write_text(json.dumps({**job, "ended": 1.0}), encoding="utf-8")
        assert self.install(home)[0].returncode == 0
