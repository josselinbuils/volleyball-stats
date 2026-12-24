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
WINDOWS_INSTALLER = INSTALLER.with_name("install.ps1")
# install.ps1 run as `irm … | iex` does, its downloads and the app's opening replaced.
IEX = "function Invoke-WebRequest {}; function Start-Process {}; iex (Get-Content -Raw -Encoding UTF8 -LiteralPath $env:INSTALLER); if ($VolleyballStatsFailed) { exit 1 }"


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


@pytest.mark.skipif(os.name != "nt", reason="install.sh's")
class TestInstallOnWindows:
    """install.ps1 in a profile of its own, what it downloads and runs replaced by programs that only note it."""

    @pytest.fixture
    def home(self, tmp_path):
        home = tmp_path / "home"
        (home / "bin").mkdir(parents=True)
        (home / "bin/uv.cmd").write_text(f'@"{sys.executable}" "%~dp0uv.py" %*\n', encoding="utf-8")
        note = "import os, sys, pathlib\nwith open(pathlib.Path(__file__).parents[1] / 'ran', 'a', encoding='utf-8') as f:\n    print(os.getcwd(), *sys.argv[1:], sep='|', file=f)\n"
        (home / "bin/uv.py").write_text(note, encoding="utf-8")
        return home

    @staticmethod
    def launcher(home):
        return home / ".local/bin/volleyball-stats.cmd"

    def installed(self, home, folder, named=None):
        """An install in `folder` its launcher names, its Python this one."""
        self.launcher(home).parent.mkdir(parents=True, exist_ok=True)
        self.launcher(home).write_text(f'@echo off\ncd /d "{named or folder}"\n"uv.exe" run stats %*\n', encoding="utf-8")
        (folder / ".venv/Scripts").mkdir(parents=True)
        shutil.copy2(sys.executable, folder / ".venv/Scripts/python.exe")
        shutil.copy2(Path(sys.prefix) / "pyvenv.cfg", folder / ".venv")

    @staticmethod
    def install(home, **env):
        system = Path(os.environ["SYSTEMROOT"]) / "System32"
        own = {
            "USERPROFILE": str(home), "HOMEDRIVE": home.drive, "HOMEPATH": str(home)[len(home.drive):], "TEMP": str(home), "TMP": str(home),
            "PATH": os.pathsep.join(map(str, (home / "bin", system, system / "WindowsPowerShell/v1.0"))), "PYTHONPATH": os.pathsep.join(sys.path), "INSTALLER": str(WINDOWS_INSTALLER),
        }
        kept = {k: v for k, v in os.environ.items() if not k.startswith(("VOLLEYBALL_STATS_", "PSMODULEPATH"))}
        run = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", IEX], cwd=home, capture_output=True, env={**kept, **own, **env}, text=True, encoding="utf-8", errors="replace")
        ran = home / "ran"
        lines = [line.split("|") for line in ran.read_text(encoding="utf-8").splitlines()] if ran.exists() else []
        ran.unlink(missing_ok=True)
        return run, lines

    def test_run_again_repairs_the_install_its_launcher_names(self, home):
        # In the profile, written so in the launcher; elsewhere, an accent and a space in it.
        for folder, named in ((home / "Apps/stats", "%USERPROFILE%\\Apps\\stats"), (home.parent / "Été 1/stats", None)):
            self.installed(home, folder, named)

            run, ran = self.install(home)

            assert run.returncode == 0, run.stdout + run.stderr
            assert ran[0][-2:] == ["install", str(folder)]
            assert [str(folder), "sync"] in ran
            assert f'cd /d "{named or folder}"' in self.launcher(home).read_text(encoding="utf-8")
            assert not (home / "volleyball-stats").exists()

    def test_the_folder_asked_for_comes_first_and_the_usual_one_once_its_disk_is_gone(self, home):
        (home / "asked").mkdir()
        (home / "volleyball-stats").mkdir()
        gone = next(f"{letter}:" for letter in "QRSTUVWXYZ" if not Path(f"{letter}:/").exists())
        for named in (f"{gone}\\stats", str(home / "unplugged/stats")):
            self.installed(home, home / "asked" / named[0], named)

            assert [str(home / "volleyball-stats"), "sync"] in self.install(home)[1]

        self.installed(home, home / "other")
        assert [str(home / "asked"), "sync"] in self.install(home, VOLLEYBALL_STATS_DIR=str(home / "asked"))[1]

    def test_nothing_is_replaced_under_a_running_analysis(self, home):
        folder = home / "volleyball-stats"
        self.installed(home, folder)
        record = jobs.folder(folder / "outputs") / "m.json"
        record.parent.mkdir(parents=True)
        job = {"id": "m", "kind": "run", "steps": [{"name": "run", "args": []}], "started": 0.0, "pid": os.getpid()}
        record.write_text(json.dumps(job), encoding="utf-8")

        run, ran = self.install(home)

        assert run.returncode == 1 and "Volleyball Stats" in run.stdout and not ran

        # Ended, it installs; so does an install too broken to tell (its libraries gone).
        record.write_text(json.dumps({**job, "ended": 1.0}), encoding="utf-8")
        assert self.install(home)[0].returncode == 0
        record.write_text(json.dumps(job), encoding="utf-8")
        assert self.install(home, PYTHONPATH="")[0].returncode == 0

    def test_the_launcher_finds_a_folder_with_an_accent(self, home):
        folder = home.parent / "Été/stats"
        folder.mkdir(parents=True)
        self.install(home, VOLLEYBALL_STATS_DIR=str(folder))

        # The console's own code page, as a terminal opens.
        subprocess.run(f'cmd.exe /d /c "chcp 850 >nul & "{self.launcher(home)}" --help"', check=True, capture_output=True, env={**os.environ, "USERPROFILE": str(home)})

        assert (home / "ran").read_text(encoding="utf-8").splitlines() == [f"{folder}|run|stats|--help"]
