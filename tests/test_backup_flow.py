import json
import os
import shutil
import stat
import threading
import time

import pytest

from volleyball_stats import backup, feedback, files, matches, rename, roster, server, sync, sync_remote, transfer


# The server's commands are a shell's.
@pytest.mark.skipif(not shutil.which("sh"), reason="no sh")
class TestBackupFlow:
    """Two machines and the server as folders here, ssh run locally: rsync (or its stand-in), snapshot and claims."""

    @pytest.fixture(params=["rsync", "stand-in"])
    def place(self, request, tmp_path, monkeypatch):
        if request.param == "rsync" and not shutil.which("rsync"):
            pytest.skip("no rsync")
        if request.param == "stand-in":
            monkeypatch.setattr(transfer, "command", lambda: [transfer.sys.executable, transfer.__file__])
        root = tmp_path / "server"
        fake = tmp_path / "ssh"
        # The host, then the command: run here.
        fake.write_text('#!/bin/sh\nshift\nexec sh -c "$*"\n', encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setattr(backup, "ROOT", str(root))
        monkeypatch.setattr(backup, "connection", lambda config: ("here", [str(fake)]))
        machine = {"name": "mac"}
        monkeypatch.setattr(sync, "machine", lambda: machine["name"])
        server_root = str(root)
        monkeypatch.setattr(sync, "remote", lambda config, op, match="-", base=0, force=False, root=None, timeout=60: sync_remote.run(server_root, op, match, machine["name"], base, force))
        hour = {"id": "2026-01-01T10"}
        monkeypatch.setattr(backup, "copy_id", lambda now=None: hour["id"])
        monkeypatch.setattr(backup, "MARGIN_GB", -1e9)
        return tmp_path, root, machine, hour

    @staticmethod
    def machine(place, name):
        outputs = place / name / "outputs"
        (outputs / "matches").mkdir(parents=True)
        files = {"server.json": {"upload": "here:/site/", "key": "k"}}
        for path, content in files.items():
            (outputs / path).write_text(json.dumps(content), encoding="utf-8")
        return outputs

    @staticmethod
    def match(outputs, name="m"):
        match = outputs / "matches" / name
        match.mkdir()
        (match / "source.json").write_text("{}", encoding="utf-8")
        (match / "publish.json").write_text(json.dumps({"upload": "here:/site/", "key": "k"}), encoding="utf-8")
        (match / "answers.json").write_text("first", encoding="utf-8")
        (match / "embeddings.npz").write_text("big and unchanged", encoding="utf-8")
        return match

    @staticmethod
    def write(path, text, at):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (at, at))

    def test_a_match_pulled_with_the_other_machines_copies_reads_unchanged(self, place):
        tmp_path, root, machine, hour = place
        m = self.match(self.machine(tmp_path, "a"))
        (m / "publish.json").write_text(json.dumps({"light": "/home/mac/volleyball-stats/data/matches/m/reencoded/m_1440p.mp4"}), encoding="utf-8")
        os.utime(m / "publish.json", (1000, 1000))
        sync.push(m)

        machine["name"] = "pc"
        pulled = sync.pull("m", self.machine(tmp_path, "b"))

        assert json.loads((pulled / "publish.json").read_text(encoding="utf-8"))["light"] == "data/matches/m/reencoded/m_1440p.mp4"
        assert not sync.changed(pulled)

    def test_an_upload_brings_the_password_changed_on_the_other_machine(self, place):
        tmp_path, root, machine, hour = place
        a = self.machine(tmp_path, "a")
        self.write(a / "video_password.json", '{"password": "the new one"}', 2000)
        sync.push(self.match(a))
        machine["name"] = "pc"
        b = self.machine(tmp_path, "b")
        self.write(b / "video_password.json", '{"password": "the old one"}', 1000)

        sync.bring_password(b, sync.server(b))

        assert (b / "video_password.json").read_text(encoding="utf-8") == '{"password": "the new one"}'
        # One changed here since is kept.
        self.write(b / "video_password.json", '{"password": "newer here"}', 3000)
        sync.bring_password(b, sync.server(b))
        assert (b / "video_password.json").read_text(encoding="utf-8") == '{"password": "newer here"}'

    def test_two_machines_share_and_keep_every_copy(self, place):
        tmp_path, root, machine, hour = place
        a = self.machine(tmp_path, "a")
        m = self.match(a)
        self.write(m / "photo_shown.json", "{}", 1000)
        self.write(a / "courts" / "gym.json", "a's court", 1000)
        self.write(a / "feedback" / "feedback.log", "a1\n", 1000)
        self.write(a / "club" / "club.json", "old club", 1000)
        sync.push(m)
        assert (root / "2026-01-01T10" / "m" / "answers.json").read_text(encoding="utf-8") == "first"
        assert backup.state(a)["at"] and not backup.state(a)["error"]

        # The next hour: the copy starts as the one before, only the change goes up.
        hour["id"] = "2026-01-01T11"
        (m / "answers.json").write_text("second", encoding="utf-8")
        sync.push(m)
        before, after = root / "2026-01-01T10" / "m", root / "2026-01-01T11" / "m"
        assert (before / "answers.json").read_text(encoding="utf-8") == "first" and (after / "answers.json").read_text(encoding="utf-8") == "second"
        assert (before / "embeddings.npz").stat().st_ino == (after / "embeddings.npz").stat().st_ino

        # The other machine pulls it, adds its own court and report, edits the club: nothing of a's is lost.
        machine["name"] = "pc"
        b = self.machine(tmp_path, "b")
        sync.pull("m", b)
        assert (b / "matches" / "m" / "answers.json").read_text(encoding="utf-8") == "second" and (b / "courts" / "gym.json").exists()
        self.write(b / "courts" / "hall.json", "b's court", 2000)
        self.write(b / "feedback" / "feedback.log", "a1\nb1\n", 2000)
        self.write(b / "club" / "club.json", "new club", 2000)
        sync.keep_shared(b, sync.server(b))
        machine["name"] = "mac"
        self.write(a / "feedback" / "feedback.log", "a1\na2\n", 1500)
        sync.keep_shared(a, sync.server(a))
        assert sorted(p.name for p in (a / "courts").iterdir()) == ["gym.json", "hall.json"]
        assert (a / "club" / "club.json").read_text(encoding="utf-8") == "new club"
        assert (a / "feedback" / "feedback.log").read_text(encoding="utf-8").splitlines() == ["a1", "a2", "b1"]
        assert sorted(p.name for p in (root / "2026-01-01T11" / "courts").iterdir()) == ["gym.json", "hall.json"]

        # A shared change alone moves no match's version.
        version = sync_remote.read(str(root), "m")["version"]
        assert not sync.changed(m) and version == 2

        # The copies match this machine's; a damaged one is found.
        assert sync.verify(a) == []
        # Opening a match writes files of its own: no difference.
        (m / "review_time.jsonl").write_text("{}", encoding="utf-8")
        (m / "photo_shown.json").write_text("[1]", encoding="utf-8")
        assert not sync.changed(m) and sync.verify(a) == []
        (root / "2026-01-01T11" / "m" / "answers.json").write_text("damaged", encoding="utf-8")
        assert sync.verify(a) and backup.state(a)["problems"]

        # A match brought back from an older copy: this machine's set aside, the match left to send.
        server.restore(a, "2026-01-01T10", "m")
        assert (m / "answers.json").read_text(encoding="utf-8") == "first" and sync.changed(m)
        assert any(p.name.startswith("backup-sync-") for p in m.iterdir())
        with pytest.raises(PermissionError):
            server.restore(a, "2026-01-01T10", "m", open_match="m")

        # A file added since is set aside.
        (m / "added.json").write_text("{}", encoding="utf-8")
        server.restore(a, "2026-01-01T10", "m")
        assert not (m / "added.json").exists() and [p.name for p in m.glob("backup-sync-*/added.json")]

        # What sits beside the matches too, but the videos' password: the server opens to the one in use.
        for folder, password in ((root / "2026-01-01T10", "former"), (a, "in use")):
            (folder / matches.PASSWORD).write_text(password, encoding="utf-8")
        server.restore(a, "2026-01-01T10", "shared")
        assert (a / matches.PASSWORD).read_text(encoding="utf-8") == "in use"
        assert [p.name for p in (a / "courts").iterdir()] == ["gym.json"] and list(a.glob("backup-restore-*/courts/hall.json"))

        # Past the count kept, the oldest copies go, never a match's newest.
        sync.share_settings(sync.server(a), {"keep": 1})
        hour["id"] = "2026-01-01T12"
        sync.push(m)
        assert sorted(p.name for p in root.iterdir() if backup.COPY.fullmatch(p.name)) == ["2026-01-01T12"]
        assert (root / "2026-01-01T12" / "m" / "answers.json").read_text(encoding="utf-8") == "first"

    def test_a_roster_brought_back_and_a_club_removed_stay_so_on_both_machines(self, place):
        from volleyball_stats import club_settings, roster

        def keep(name, outputs):
            machine["name"] = name
            sync.keep_shared(outputs, sync.server(outputs))

        def entry(name, jersey, edited, **more):
            return {"name": name, "team": "A", "jersey": jersey, "vectors": {}, "edited": edited, **more}

        tmp_path, root, machine, hour = place
        a, b = self.machine(tmp_path, "a"), self.machine(tmp_path, "b")
        sync.push(self.match(a))
        self.write(a / roster.FILE, json.dumps({"players": [entry("Ana", 4, "2026-01-01T09:00:00"), entry("Bob", 5, "2026-01-01T09:00:00")]}), 1000)
        club_settings.save({"name": "Club", "accent": "#e30613", "header": "#111111"}, a / "club")
        os.utime(a / "club" / "club.json", (1000, 1000))
        keep("mac", a)
        keep("pc", b)
        # An hour later the other machine changes Ana, takes Bob out and adds Cleo.
        os.utime(root / hour["id"] / roster.FILE, (1000, 1000))
        hour["id"] = "2026-01-01T11"
        changed = [entry("Ana", 9, "2026-01-01T10:30:00", jerseyHand="2026-01-01"), entry("Bob", 5, "2026-01-01T10:30:00", removed=[]), entry("Cleo", 1, "2026-01-01T10:30:00")]
        (b / roster.FILE).write_text(json.dumps({"players": changed}), encoding="utf-8")
        keep("pc", b)
        keep("mac", a)
        assert {p["name"]: p["jersey"] for p in roster.read(a / roster.FILE)["players"]} == {"Ana": 9, "Bob": 5, "Cleo": 1}

        server.restore(a, "2026-01-01T10", "shared")
        club_settings.use("none", a / "club")
        for name, outputs in (("mac", a), ("pc", b), ("mac", a)):
            keep(name, outputs)
            shown = {p["name"]: p["jersey"] for p in roster.read(outputs / roster.FILE)["players"] if "removed" not in p}
            assert shown == {"Ana": 4, "Bob": 5} and club_settings.read(outputs / "club") is None

    def test_a_push_goes_into_the_newest_copy_even_one_of_a_later_hour(self, place):
        # The other machine's clock ahead (or the hour turned during the push): its newer copy is the one pulled.
        tmp_path, root, _, hour = place
        a = self.machine(tmp_path, "a")
        m = self.match(a)
        hour["id"] = "2026-01-01T11"
        sync.push(m)
        hour["id"] = "2026-01-01T10"
        (m / "answers.json").write_text("second", encoding="utf-8")
        sync.push(m)
        assert (root / "2026-01-01T11" / "m" / "answers.json").read_text(encoding="utf-8") == "second" and not (root / "2026-01-01T10").exists()
        assert sync_remote.newest(str(root))["m"] == "2026-01-01T11"

    def test_two_processes_of_one_machine_send_a_match_one_after_the_other(self, place, monkeypatch):
        # 21 Nov: the review's timer and the app's "Sauvegarder maintenant" sent the same matches together.
        tmp_path, root, _, _ = place
        a = self.machine(tmp_path, "a")
        self.match(a)
        copy = backup.backup

        def slow(match):
            copy(match)
            time.sleep(0.3)

        monkeypatch.setattr(backup, "backup", slow)
        failed = []
        both = [threading.Thread(target=lambda: failed.extend(sync.push_all(a))) for _ in range(2)]
        for t in both:
            t.start()
        for t in both:
            t.join()
        assert failed == [] and sync_remote.read(str(root), "m")["version"] == 1 and not sync.changed(a / "matches" / "m")

    def test_a_match_changed_on_both_machines_waits_for_the_owner_not_failing_the_backup(self, place, monkeypatch, capsys):
        from volleyball_stats import app, jobs

        tmp_path, _, machine, _ = place
        a = self.machine(tmp_path, "a")
        m = self.match(a)
        sync.push(m)
        machine["name"] = "pc"
        b = self.machine(tmp_path, "b")
        sync.pull("m", b)
        (b / "matches" / "m" / "answers.json").write_text("pc's", encoding="utf-8")
        sync.push(b / "matches" / "m")
        machine["name"] = "mac"
        (m / "answers.json").write_text("mac's", encoding="utf-8")
        assert sync.push_all(a) == []
        monkeypatch.setattr(app, "MATCHES", a / "matches")
        log = capsys.readouterr().out
        assert app.conflicts(log) == [{"name": "m", "title": None, "teams": None, "machine": "pc"}] and jobs.error_of(log) is None
        sync.keep(m)
        assert app.conflicts(log) == []

    def test_get_everything_brings_what_is_newer_and_asks_before_replacing_a_change_here(self, place, monkeypatch):
        from volleyball_stats import app, jobs

        tmp_path, _, machine, _ = place
        a = self.machine(tmp_path, "a")
        sync.push(self.match(a, "m"))
        sync.push(self.match(a, "n"))
        machine["name"] = "pc"
        b = self.machine(tmp_path, "b")
        assert sync.due(b) == [("m", False), ("n", False)]
        assert sync.pull_all(b) == [] and sync.due(b) == []
        (b / "matches" / "m" / "answers.json").write_text("pc's", encoding="utf-8")
        sync.push(b / "matches" / "m")
        machine["name"] = "mac"
        (a / "matches" / "m" / "answers.json").write_text("mac's", encoding="utf-8")
        assert sync.due(a) == [("m", True)]
        started = []
        monkeypatch.setattr(app, "MATCHES", a / "matches")
        monkeypatch.setattr(app, "OUTPUTS", a)
        monkeypatch.setattr(app, "server_state", lambda: {})
        monkeypatch.setattr(jobs, "start", lambda *args, **kwargs: started.append(args[1]))
        closed = []
        assert app.start_pull(False, "m", lambda: closed.append("m")) == {"due": 1, "changed": [{"name": "m", "title": None, "teams": None}]} and not started
        assert app.start_pull(True, "n", lambda: closed.append("n"))["due"] == 1 and started == ["pull"] and not closed
        # The review open on a match brought is closed first: it would go on with what it read before.
        app.start_pull(True, "m", lambda: closed.append("m"))
        assert closed == ["m"]
        assert sync.pull_all(a) == [] and (a / "matches" / "m" / "answers.json").read_text(encoding="utf-8") == "pc's"
        assert any(p.name.startswith("backup-sync-") for p in (a / "matches" / "m").iterdir())

    def test_the_site_tab_saved_unchanged_leaves_the_matches_unchanged(self, place):
        tmp_path, _, _, _ = place
        a = self.machine(tmp_path, "a")
        m = self.match(a)
        sync.push(m)
        (tmp_path / "k").write_text("", encoding="utf-8")
        server.save(a, {"address": "root@here", "folder": "/site", "key": str(tmp_path / "k")})
        server.save(a, {"address": "root@here", "folder": "/site", "key": str(tmp_path / "k")})
        sync.push(m)
        before = (m / "publish.json").stat().st_mtime_ns
        server.save(a, {"address": "root@here", "folder": "/site", "key": str(tmp_path / "k")})
        assert (m / "publish.json").stat().st_mtime_ns == before and not sync.changed(m)

    def test_a_failed_copy_is_noted_for_the_app(self, place, monkeypatch):
        tmp_path, _, _, _ = place
        a = self.machine(tmp_path, "a")
        m = self.match(a)
        monkeypatch.setattr(backup, "MARGIN_GB", 1e9)
        with pytest.raises(RuntimeError, match="free"):
            sync.push(m)
        assert "free" in backup.state(a)["error"]
        assert server.warning(a)["kind"] == "failed"

    def test_fetching_the_reports_sends_nothing(self, place):
        tmp_path, root, machine, hour = place
        a = self.machine(tmp_path, "a")
        sync.push(self.match(a))
        self.write(a / "feedback" / feedback.FETCHED, '{"at": 1}', 1000)
        sync.keep_shared(a, sync.server(a))
        hour["id"] = "2026-01-01T11"
        self.write(a / "feedback" / feedback.FETCHED, '{"at": 2}', time.time())
        sync.keep_shared(a, sync.server(a))
        assert not (root / "2026-01-01T11").exists()

    def test_an_edit_made_on_a_clock_running_late_is_kept_and_sent(self, place):
        tmp_path, root, machine, _ = place
        a = self.machine(tmp_path, "a")
        self.write(a / "club" / "club.json", "old club", 5000)
        sync.push(self.match(a))
        machine["name"] = "pc"
        b = self.machine(tmp_path, "b")
        sync.pull("m", b)
        sync.keep_shared(b, sync.server(b))
        # This machine's clock is an hour behind the other's.
        self.write(b / "club" / "club.json", "new club", 1400)
        sync.keep_shared(b, sync.server(b))
        assert (b / "club" / "club.json").read_text(encoding="utf-8") == "new club"
        assert (root / "2026-01-01T10" / "club" / "club.json").read_text(encoding="utf-8") == "new club"

    def test_an_edit_made_while_the_servers_files_come_is_sent(self, place, monkeypatch):
        tmp_path, root, _, _ = place
        a = self.machine(tmp_path, "a")
        self.write(a / "club" / "club.json", "old club", 1000)
        sync.push(self.match(a))
        merge = sync.merge_shared

        def slow(outputs, *args, **more):
            merge(outputs, *args, **more)
            (outputs / "club" / "club.json").write_text("new club", encoding="utf-8")

        monkeypatch.setattr(sync, "merge_shared", slow)
        sync.keep_shared(a, sync.server(a))
        assert (root / "2026-01-01T10" / "club" / "club.json").read_text(encoding="utf-8") == "new club"

    def test_a_copy_that_failed_leaves_the_match_to_the_other_machine(self, place, monkeypatch):
        tmp_path, root, _, _ = place
        a = self.machine(tmp_path, "a")
        m = self.match(a)

        def lost(match):
            raise RuntimeError("connection lost")

        monkeypatch.setattr(backup, "backup", lost)
        with pytest.raises(RuntimeError, match="connection lost"):
            sync.push(m)
        assert sync_remote.read(str(root), "m")["pushing"] is None

    def test_a_match_renamed_on_the_other_machine_follows_here_with_its_changes(self, place, monkeypatch):
        tmp_path, root, machine, _ = place
        monkeypatch.setattr(rename, "reviewing", lambda name: False)

        def filmed(match):
            """The match with what a rename moves: its video and its court."""
            folder = match.parents[2] / "data" / match.name
            folder.mkdir(parents=True)
            (folder / f"{match.name}.mp4").write_text("video", encoding="utf-8")
            files.write_source(match, folder / f"{match.name}.mp4", match / "court.json")

        def played(name):
            return {"players": [{"name": "Ana", "team": "A", "jersey": None, "vectors": {name: [1.0]}}]}

        a = self.machine(tmp_path, "a")
        m = self.match(a)
        for name in ("report.md", "court.json"):
            (m / name).write_text("{}", encoding="utf-8")
        filmed(m)
        (a / roster.FILE).write_text(json.dumps(played("m")), encoding="utf-8")
        sync.push(m)
        machine["name"] = "pc"
        b = self.machine(tmp_path, "b")
        here = sync.pull("m", b)
        filmed(here)
        sync.push(here)
        machine["name"] = "mac"
        sync.pull("m", a)
        # Renamed there, its copies too, and sent.
        filmed_a = a.parent / "data" / "m" / "m.mp4"
        files.write_source(m, filmed_a, m / "court.json")
        new = rename.rename_match(m, "n")
        backup.rename_copies(new, "m")
        sync.push(new)

        machine["name"] = "pc"
        (here / "answers.json").write_text("pc's", encoding="utf-8")
        assert [name for name, _ in sync.due(b)] == ["n"]
        assert sync.push_all(b) == []
        assert not here.exists() and (b / "matches" / "n" / "answers.json").read_text(encoding="utf-8") == "pc's"
        assert [sorted(p["vectors"]) for p in roster.read(b / roster.FILE)["players"]] == [["n"]]
        assert sorted(p.name for p in (root / "2026-01-01T10").iterdir() if (p / "source.json").exists()) == ["n"]
