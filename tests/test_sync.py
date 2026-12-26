import json
import os
import shutil
import subprocess
import time
from datetime import datetime

import pytest

from volleyball_stats import backup, sync, sync_remote


class TestRemote:
    @staticmethod
    def copy(root, day="2026-11-08"):
        (root / day / "m").mkdir(parents=True, exist_ok=True)
        (root / day / "m" / "source.json").write_text("{}", encoding="utf-8")

    def test_any_machine_sends_a_copy_from_the_servers_version_which_moves_it(self, tmp_path):
        root = str(tmp_path)

        assert sync_remote.run(root, "begin", "m", "mac", 0)["ok"]
        assert sync_remote.run(root, "commit", "m", "mac", 0)["version"] == 1
        # From the old version: the Mac's copy would be lost.
        assert not sync_remote.run(root, "begin", "m", "pc", 0)["ok"]
        assert sync_remote.run(root, "begin", "m", "pc", 1)["ok"]
        done = sync_remote.run(root, "commit", "m", "pc", 1)
        assert done["version"] == 2 and done["pushedBy"] == "pc"

    def test_one_machine_sends_at_a_time(self, tmp_path):
        root = str(tmp_path)
        sync_remote.run(root, "begin", "m", "mac", 0)

        refused = sync_remote.run(root, "begin", "m", "pc", 0)

        assert not refused["ok"] and refused["busy"]
        assert sync_remote.run(root, "status", "m", "pc")["busy"] and not sync_remote.run(root, "status", "m", "mac")["busy"]

    @pytest.mark.skipif(not shutil.which("cp"), reason="the server's cp")
    def test_keeping_this_machines_sets_the_servers_copy_aside(self, tmp_path):
        root = str(tmp_path)
        self.copy(tmp_path)
        sync_remote.run(root, "begin", "m", "mac", 0)
        sync_remote.run(root, "commit", "m", "mac", 0)

        forced = sync_remote.run(root, "begin", "m", "pc", 0, force=True)

        assert forced["ok"]
        assert [p.name for p in (tmp_path / "aside").glob("*-v1/m/source.json")] == ["source.json"]
        assert sync_remote.run(root, "commit", "m", "pc", 0)["version"] == 2

    def test_reads_the_records_of_the_old_claims(self, tmp_path):
        (tmp_path / "claims").mkdir()
        (tmp_path / "claims" / "m.json").write_text(json.dumps({"owner": "mac", "since": "x", "version": 3, "pushed": None, "pushedBy": "mac"}), encoding="utf-8")

        found = sync_remote.run(str(tmp_path), "status", "m", "pc")

        assert found["version"] == 3 and "owner" not in found and found["ok"] and not found["busy"]

    def test_lists_each_match_by_its_newest_copy(self, tmp_path):
        for day in ("2026-11-01", "2026-11-03"):
            (tmp_path / day / "m").mkdir(parents=True)
            (tmp_path / day / "m" / "source.json").write_text("{}", encoding="utf-8")
        (tmp_path / "2026-11-01" / "old").mkdir()
        (tmp_path / "2026-11-01" / "old" / "source.json").write_text("{}", encoding="utf-8")
        (tmp_path / "2026-11-03" / "courts").mkdir()

        found = sync_remote.run(str(tmp_path), "list", "-", "mac")["matches"]

        assert {k: v["day"] for k, v in found.items()} == {"m": "2026-11-03", "old": "2026-11-01"}
        assert found["m"]["version"] == 0 and found["m"]["pushedBy"] is None
        sync_remote.run(str(tmp_path), "begin", "m", "pc", 0)
        assert sync_remote.run(str(tmp_path), "list", "-", "mac")["matches"]["m"]["busy"]
        assert not sync_remote.run(str(tmp_path), "list", "-", "pc")["matches"]["m"]["busy"]

    def test_a_match_the_other_machine_is_sending_is_not_brought_half_copied(self, tmp_path, monkeypatch):
        brought = []
        monkeypatch.setattr(sync, "server", lambda outputs: {"upload": "root@host:/site/"})
        monkeypatch.setattr(sync, "remote", lambda *a, **k: {"matches": {"m": {"day": "2026-11-08", "version": 3, "busy": True, "pushing": {"machine": "pc"}}}})
        monkeypatch.setattr(sync, "rsync", lambda *a, **k: brought.append(a))

        with pytest.raises(RuntimeError, match="pc is sending it"):
            sync.pull("m", tmp_path / "outputs")
        assert brought == [] and not (tmp_path / "outputs" / "matches" / "m" / sync.STATE).exists()


class TestMerged:
    @staticmethod
    def player(name, team, jersey, edits=None, **vectors):
        return {"name": name, "team": team, "jersey": jersey, "vectors": vectors, **(edits or {})}

    @staticmethod
    def merged(mine, theirs, ours=lambda match: True, teams=({}, {})):
        return sync.merged({"players": mine, "teams": teams[0]}, {"players": theirs, "teams": teams[1]}, ours)

    def test_each_match_from_the_machine_whose_copy_is_not_behind(self):
        mine = [self.player("Ana", "A", None, m1=[1], m2=[2])]
        theirs = [self.player("Ana", "A", 7, m1=[9], m2=[8]), self.player("Bob", "A", None, m2=[5], m3=[6])]

        out = self.merged(mine, theirs, lambda match: match == "m1")

        assert out == {"players": [self.player("Ana", "A", 7, m1=[1], m2=[8]), self.player("Bob", "A", None, m2=[5], m3=[6])]}

    def test_a_match_only_here_stays(self):
        out = self.merged([self.player("Ana", "A", 4, m1=[1])], [], lambda match: False)

        assert out["players"] == [self.player("Ana", "A", 4, m1=[1])]

    def test_a_player_renamed_on_the_holding_machine_leaves_the_old_name(self):
        out = self.merged([self.player("Anna", "A", None, m1=[1])], [self.player("Ana", "A", None, m1=[1])])

        assert [p["name"] for p in out["players"]] == ["Anna"]

    def test_an_edit_made_here_or_there_is_kept_whoever_holds_the_matches(self):
        edited = self.player("Anna", "A", 4, {"edited": "2026-12-12T10:00:00", "was": ["Ana"], "picture": "p.jpg", "jerseyHand": "2026-12-12"}, **{"2026-12-01-a": [1]})
        new = self.player("Cleo", "A", None, {"edited": "2026-12-12T11:00:00"})
        old = [self.player("Ana", "A", 7, **{"2026-12-01-a": [1], "2026-12-08-b": [2]})]
        want = [{**edited, "vectors": old[0]["vectors"]}, new]

        assert self.merged([edited, new], old)["players"] == want
        assert self.merged(old, [edited, new])["players"] == want
        assert self.merged(old, [edited, new], lambda match: False)["players"] == want

    def test_the_number_of_a_match_played_since_it_was_typed(self):
        typed = self.player("Ana", "A", 4, {"edited": "2026-12-01T10:00:00", "jerseyHand": "2026-12-01"})
        later, before = self.player("Ana", "A", 7, **{"2026-12-10-a": [1]}), self.player("Ana", "A", 7, **{"2026-11-10-a": [1]})

        assert self.merged([typed], [later])["players"][0]["jersey"] == 7
        assert self.merged([before], [typed])["players"][0]["jersey"] == 4

    def test_a_player_removed_stays_out_whatever_the_other_machine_s_matches(self):
        gone = self.player("Ana", "A", 7, {"edited": "2026-12-12T10:00:00", "removed": ["m1"]}, m1=[1])

        assert self.merged([self.player("Ana", "A", 7, m1=[1])], [gone])["players"][0]["removed"] == ["m1"]
        assert self.merged([gone], [self.player("Ana", "A", 7, m1=[1], m2=[1])])["players"][0]["removed"] == ["m1"]

    def test_a_team_removed_or_renamed_since_does_not_come_back(self):
        added, removed = {"edited": "2026-12-12T10:00:00"}, {"edited": "2026-12-12T12:00:00", "removed": True}
        ana = self.player("Ana", "A", 7, {"edited": "2026-12-12T11:00:00"})

        assert self.merged([], [ana], teams=({"A": removed}, {"A": added})) == {"players": [], "teams": {"A": removed}}
        assert self.merged([], [ana], teams=({}, {"A": added})) == {"players": [ana], "teams": {"A": added}}


class TestRelativeCopies:
    def test_the_other_machines_paths_become_the_projects(self, tmp_path):
        (tmp_path / "publish.json").write_text(json.dumps({"light": "/home/pc/volleyball-stats/data/matches/m/reencoded/a.mp4", "small": str(tmp_path / "publish.json"), "key": "~/.ssh/k"}), encoding="utf-8")

        sync.relative_copies(tmp_path)

        given = json.loads((tmp_path / "publish.json").read_text(encoding="utf-8"))
        assert given == {"light": "data/matches/m/reencoded/a.mp4", "small": str(tmp_path / "publish.json"), "key": "~/.ssh/k"}

    def test_a_windows_path_becomes_the_projects(self, tmp_path):
        (tmp_path / "publish.json").write_text(json.dumps({"light": "D:\\volleyball-stats\\data\\matches\\m\\reencoded\\a.mp4"}), encoding="utf-8")

        sync.relative_copies(tmp_path)

        assert json.loads((tmp_path / "publish.json").read_text(encoding="utf-8")) == {"light": "data/matches/m/reencoded/a.mp4"}


class TestChanged:
    def test_a_file_changed_since_the_last_sync(self, tmp_path):
        match = tmp_path / "m"
        match.mkdir()
        (match / "answers.json").write_text("a", encoding="utf-8")
        assert sync.changed(match)

        sync.remember(match, 3, backup.signature([match]))

        assert not sync.changed(match) and sync.local(match)["version"] == 3
        (match / "answers.json").write_text("bb", encoding="utf-8")
        assert sync.changed(match)

    def test_looking_at_a_match_does_not_change_it(self, tmp_path):
        match = tmp_path / "m"
        match.mkdir()
        (match / "answers.json").write_text("a", encoding="utf-8")
        sync.remember(match, 3, backup.signature([match]))
        for name in backup.QUIET:
            (match / name).write_text("{}\n", encoding="utf-8")
        assert not sync.changed(match)

    def test_what_the_app_makes_again_does_not_change_it(self, tmp_path):
        match = tmp_path / "m"
        match.mkdir()
        for name in ("answers.json", *backup.DERIVED):
            (match / name).write_text("a", encoding="utf-8")
        newest = time.time() + 60
        os.utime(match / "answers.json", (newest, newest))
        # A state written before the derived files stopped counting is read too.
        for before in (False, True):
            sync.remember(match, 3, backup.signature([match], derived=before))
            for name in backup.DERIVED:
                os.utime(match / name, (newest + 60, newest + 60))
            assert not sync.changed(match)
        os.utime(match / "answers.json", (newest + 120, newest + 120))
        assert sync.changed(match)

    def test_derived_files_are_those_their_modules_write(self):
        from volleyball_stats import jerseys, likeness, pictures

        assert set(backup.DERIVED) == {pictures.PHOTO_SCORES, pictures.PHOTO_VECTORS, pictures.PHOTO_CANDIDATES, pictures.PHOTO_SHOWN, jerseys.PICTURES, likeness.SEEN}


class TestOwn:
    @staticmethod
    def copied(tmp_path):
        match = tmp_path / "outputs" / "matches" / "m"
        match.mkdir(parents=True)
        (match / "answers.json").write_text("a", encoding="utf-8")
        sync.remember(match, 3, backup.signature([match]))
        copy = tmp_path / "test" / "matches" / "m"
        shutil.copytree(match, copy)
        return match, copy

    def test_a_copy_of_a_match_never_reaches_the_server(self, tmp_path, monkeypatch):
        match, copy = self.copied(tmp_path)
        (copy / "publish.json").write_text(json.dumps({"upload": "root@host:/site/", "key": "k"}), encoding="utf-8")
        (copy / "answers.json").write_text("test", encoding="utf-8")
        monkeypatch.setattr(sync, "remote", lambda *a, **k: pytest.fail("reached the server"))

        assert sync.own(match) and not sync.own(copy)
        assert sync.check(copy) is None
        with pytest.raises(RuntimeError, match="a copy of"):
            sync.push(copy)
        with pytest.raises(RuntimeError, match="a copy of"):
            sync.pull("m", copy.parent.parent)

    def test_the_same_folder_spelled_otherwise_is_its_own(self, tmp_path):
        match, _ = self.copied(tmp_path)
        try:
            (tmp_path / "link").symlink_to(match.parent, target_is_directory=True)
        except OSError:
            pytest.skip("no links here (Windows without the right)")
        state = sync.local(match)
        (match / sync.STATE).write_text(json.dumps({**state, "folder": str(tmp_path / "link" / match.name)}), encoding="utf-8")

        assert sync.own(match)

    def test_a_moved_match_takes_its_state(self, tmp_path):
        match, copy = self.copied(tmp_path)
        shutil.rmtree(match)

        assert sync.own(copy) and sync.local(copy)["folder"] == str(copy.resolve()) and sync.local(copy)["version"] == 3

    def test_a_state_written_before_it_named_its_folder_takes_it(self, tmp_path):
        match = tmp_path / "m"
        match.mkdir()
        (match / sync.STATE).write_text(json.dumps({"version": 4, "signature": None}), encoding="utf-8")

        assert sync.own(match) and sync.local(match) == {"version": 4, "signature": None, "folder": str(match.resolve())}


class TestPush:
    @staticmethod
    def local(at: str) -> str:
        return datetime.strptime(at, "%Y-%m-%dT%H:%M:%S%z").astimezone().strftime("%H:%M")

    @pytest.mark.skipif(not hasattr(time, "tzset"), reason="no time zone to set")
    def test_the_servers_time_said_in_this_machines(self, tmp_path, monkeypatch):
        monkeypatch.setenv("TZ", "Europe/Paris")
        time.tzset()
        try:
            assert sync.shown({"pushed": "2026-11-15T19:13:32+0000", "pushedBy": "pc"}, tmp_path / "m")["at"] == "20:13"
        finally:
            monkeypatch.undo()
            time.tzset()

    @staticmethod
    def setup(tmp_path, monkeypatch, answers: dict):
        match = tmp_path / "outputs" / "matches" / "m"
        match.mkdir(parents=True)
        (match / "publish.json").write_text(json.dumps({"upload": "root@host:/site/", "key": "k"}), encoding="utf-8")
        calls = []

        def remote(config, op, match="-", base=0, force=False, timeout=60):
            calls.append((op, base, force))
            return {"version": 2, "pushed": "2026-11-08T14:02:00+0100", "pushedBy": "mac", "pushing": None, "busy": False, **answers[op]}

        monkeypatch.setattr(sync, "remote", remote)
        monkeypatch.setattr(sync, "merge_shared", lambda *args, **kwargs: calls.append(("merge", None, None)))
        monkeypatch.setattr(sync.backup, "backup", lambda m: calls.append(("backup", None, None)))
        return match, calls

    def test_refused_when_another_machine_sent_a_newer_copy(self, tmp_path, monkeypatch):
        match, calls = self.setup(tmp_path, monkeypatch, {"begin": {"ok": False}})

        with pytest.raises(sync.Conflict) as error:
            sync.push(match)

        assert calls == [("begin", 0, False)] and error.value.claim == {**error.value.claim, "machine": "mac", "at": self.local("2026-11-08T14:02:00+0100"), "changed": True}

    def test_waits_while_another_machine_sends_it(self, tmp_path, monkeypatch):
        match, _ = self.setup(tmp_path, monkeypatch, {"begin": {"ok": False, "busy": True, "pushing": {"machine": "mac", "at": 0}}})

        with pytest.raises(RuntimeError, match="mac is sending it"):
            sync.push(match)

    def test_copies_then_takes_the_new_version(self, tmp_path, monkeypatch):
        match, calls = self.setup(tmp_path, monkeypatch, {"begin": {"ok": True, "version": 0}, "commit": {"ok": True, "version": 1}})

        sync.push(match)

        assert calls == [("begin", 0, False), ("merge", None, None), ("backup", None, None), ("commit", 0, False)] and sync.local(match)["version"] == 1

    def test_a_push_cut_off_after_the_servers_commit_is_this_machines_own(self, tmp_path, monkeypatch):
        match, _ = self.setup(tmp_path, monkeypatch, {"begin": {"ok": True, "version": 4}, "commit": {"ok": True, "version": 5}})

        def stopped(*args):
            raise SystemExit

        monkeypatch.setattr(sync, "remember", stopped)
        with pytest.raises(SystemExit):
            sync.push(match)
        monkeypatch.undo()
        (match / "answers.json").write_text("changed since", encoding="utf-8")

        assert sync.settle(match, {"version": 5, "pushedBy": sync.machine(), "pushing": None})
        assert sync.local(match)["version"] == 5 and "sending" not in sync.local(match) and sync.changed(match)

    def test_another_machines_newer_copy_is_not_taken_for_this_ones(self, tmp_path):
        match = tmp_path / "m"
        match.mkdir()
        (match / sync.STATE).write_text(json.dumps({"version": 4, "signature": None, "sending": {"from": 4, "signature": [0, 0.0]}}), encoding="utf-8")

        assert not sync.settle(match, {"version": 5, "pushedBy": "mac", "pushing": None})
        assert not sync.settle(match, {"version": 6, "pushedBy": sync.machine(), "pushing": None})
        assert sync.local(match)["version"] == 4

    def test_keeping_this_machines_sends_it_over_the_newer_one(self, tmp_path, monkeypatch):
        match, calls = self.setup(tmp_path, monkeypatch, {"begin": {"ok": True}, "commit": {"ok": True, "version": 3}})

        sync.keep(match)

        assert calls[0] == ("begin", 0, True) and sync.local(match)["version"] == 3


class TestCheck:
    @staticmethod
    def setup(tmp_path, monkeypatch, version: int, here: int, changed: bool):
        match = tmp_path / "outputs" / "matches" / "m"
        match.mkdir(parents=True)
        (match / "publish.json").write_text(json.dumps({"upload": "root@host:/site/", "key": "k"}), encoding="utf-8")
        sync.remember(match, here, backup.signature([match]))
        if changed:
            (match / "answers.json").write_text("new", encoding="utf-8")
        pulled = []
        monkeypatch.setattr(sync, "remote", lambda *a, **k: {"version": version, "day": "2026-11-08", "pushed": "2026-11-08T14:02:00+0100", "pushedBy": "mac", "ok": True, "busy": False})
        monkeypatch.setattr(sync, "pull", lambda name, outputs: pulled.append(name))
        return match, pulled

    def test_brings_the_newer_copy_when_nothing_changed_here(self, tmp_path, monkeypatch):
        match, pulled = self.setup(tmp_path, monkeypatch, version=3, here=2, changed=False)

        assert sync.check(match) is None and pulled == ["m"]

    def test_asks_which_to_keep_when_both_changed(self, tmp_path, monkeypatch):
        match, pulled = self.setup(tmp_path, monkeypatch, version=3, here=2, changed=True)

        found = sync.check(match)

        assert (found["machine"], found["at"], found["copy"], found["changed"]) == ("mac", TestPush.local("2026-11-08T14:02:00+0100"), "2026-11-08", True) and pulled == []
        # The server's copy's time and this machine's own last change, each with its day.
        assert datetime.fromisoformat(found["theirs"]) == datetime.fromisoformat("2026-11-08T14:02:00+01:00")
        assert datetime.fromisoformat(found["mine"]).timestamp() == int((match / "answers.json").stat().st_mtime)

    def test_reads_files_of_the_servers_copy(self, tmp_path, monkeypatch):
        match = tmp_path / "outputs" / "matches" / "m"
        match.mkdir(parents=True)
        asked = []
        monkeypatch.setattr(sync, "server", lambda outputs: {"upload": "root@host:/site/", "key": "k"})
        monkeypatch.setattr(sync.backup, "there", lambda config, command, timeout: asked.append(command) or '{"log": []}\x1e\x1e')

        assert sync.copy_texts(match, "2026-11-08T14", ("answers.json", "names.json")) == {"answers.json": '{"log": []}'}
        assert f"cd {sync.backup.ROOT}/2026-11-08T14/m && " in asked[0]

    def test_nothing_when_this_copy_is_the_servers(self, tmp_path, monkeypatch):
        match, pulled = self.setup(tmp_path, monkeypatch, version=2, here=2, changed=True)

        assert sync.check(match) is None and pulled == []


class TestAutoChoice:
    def test_off_until_this_machine_chooses_it(self, tmp_path):
        assert not sync.auto(tmp_path)
        sync.set_auto(tmp_path, True)
        assert sync.auto(tmp_path)
        sync.set_auto(tmp_path, False)
        assert not sync.auto(tmp_path)

    def test_a_machine_keeps_its_matches_on_the_server_once_it_chose_to(self, tmp_path):
        (tmp_path / "matches" / "m").mkdir(parents=True)
        assert not sync.active(tmp_path)
        (tmp_path / "matches" / "m" / sync.STATE).write_text("{}", encoding="utf-8")
        assert sync.active(tmp_path)
        (tmp_path / "matches" / "m" / sync.STATE).unlink()
        (tmp_path / sync.SERVER).write_text("{}", encoding="utf-8")
        assert sync.active(tmp_path)
        (tmp_path / sync.SERVER).unlink()
        sync.set_auto(tmp_path, True)
        assert sync.active(tmp_path)


class TestBehind:
    def test_names_the_matches_newer_on_the_server(self, tmp_path, monkeypatch):
        found = []
        for name, version in (("same", 3), ("behind", 2), ("unsent", 0)):
            match = tmp_path / "matches" / name
            match.mkdir(parents=True)
            sync.remember(match, version, (0, 0.0))
            found.append(match)
        monkeypatch.setattr(sync, "listing", lambda outputs: {"same": {"version": 3, "pushedBy": "pc"}, "behind": {"version": 3, "pushedBy": "mac"}})

        assert sync.behind(found) == {"behind": "mac"}

    def test_nothing_when_this_machine_keeps_no_match_on_the_server(self, tmp_path):
        match = tmp_path / "matches" / "m"
        match.mkdir(parents=True)

        assert sync.behind([match]) == {}


class TestAuto:
    def test_each_machine_s_own_on_by_default_once_a_server_is_set(self, tmp_path, monkeypatch):
        assert not sync.auto(tmp_path)
        monkeypatch.setattr(sync, "server", lambda outputs: {"upload": "root@host:/site/", "key": "k"})
        assert sync.auto(tmp_path)
        sync.set_auto(tmp_path, False)
        assert not sync.auto(tmp_path)


class TestServer:
    def test_an_address_without_its_folder_takes_the_matchs(self, tmp_path):
        (tmp_path / "matches" / "m").mkdir(parents=True)
        (tmp_path / "matches" / "m" / "publish.json").write_text(json.dumps({"upload": "root@h:/site/", "key": "k", "url": "https://x/"}), encoding="utf-8")
        (tmp_path / sync.SERVER).write_text(json.dumps({"upload": "root@h:", "key": "k2"}), encoding="utf-8")
        assert sync.server(tmp_path) == {"upload": "root@h:/site/", "key": "k2", "url": "https://x/"}
        (tmp_path / sync.SERVER).write_text(json.dumps({"upload": "root@h:/other/", "key": "k2"}), encoding="utf-8")
        assert sync.server(tmp_path)["upload"] == "root@h:/other/"

    def test_a_match_s_damaged_file_leaves_the_server_to_the_others(self, tmp_path):
        for name, text in (("a", "{"), ("b", json.dumps({"upload": "root@h:/site/", "key": "k"}))):
            (tmp_path / "matches" / name).mkdir(parents=True)
            (tmp_path / "matches" / name / "publish.json").write_text(text, encoding="utf-8")
        assert sync.server(tmp_path) == {"upload": "root@h:/site/", "key": "k"} and sync.auto(tmp_path)


class TestCutPull:
    @staticmethod
    def setup(tmp_path, monkeypatch, fail: bool):
        match = tmp_path / "outputs" / "matches" / "m"
        match.mkdir(parents=True)
        (match / "answers.json").write_text("old", encoding="utf-8")
        sync.remember(match, 2, backup.signature([match]))
        (match / "answers.json").write_text("changed here", encoding="utf-8")
        calls = []

        def rsync(config, source, target, *options, times=True):
            calls.append(options)
            (target / "answers.json").write_text("server's", encoding="utf-8")
            if fail:
                raise RuntimeError("connection closed")

        monkeypatch.setattr(sync, "server", lambda outputs: {"upload": "root@host:/site/"})
        monkeypatch.setattr(sync, "remote", lambda *a, **k: {"matches": {"m": {"day": "2026-11-08", "version": 3}}})
        monkeypatch.setattr(sync, "rsync", rsync)
        monkeypatch.setattr(sync, "merge_shared", lambda *a, **k: None)
        monkeypatch.setattr(sync, "merge_roster", lambda *a, **k: None)
        return match, calls

    def test_a_bringing_cut_off_is_brought_again_never_sent_as_this_machines(self, tmp_path, monkeypatch):
        match, calls = self.setup(tmp_path, monkeypatch, fail=True)
        with pytest.raises(RuntimeError):
            sync.pull("m", match.parent.parent)

        assert not sync.changed(match) and sync.local(match)["version"] == 2
        assert "--delay-updates" in calls[0] and any(o.startswith("--backup-dir") for o in calls[0])
        brought = []
        monkeypatch.setattr(sync, "pull", lambda name, outputs, copy=None: brought.append(name))
        assert sync.push(match) is False and sync.check(match) is None and brought == ["m", "m"]

    def test_brought_again_it_still_sets_this_machines_changes_aside(self, tmp_path, monkeypatch):
        match, calls = self.setup(tmp_path, monkeypatch, fail=True)
        with pytest.raises(RuntimeError):
            sync.pull("m", match.parent.parent)
        monkeypatch.setattr(sync, "rsync", lambda config, source, target, *options, times=True: calls.append(options))

        sync.pull("m", match.parent.parent)

        assert any(o.startswith("--backup-dir") for o in calls[1])
        assert "pulling" not in sync.local(match) and sync.local(match)["version"] == 3 and not sync.changed(match)


    def test_cut_off_before_any_file_came_the_match_is_as_before_and_its_next_changes_count(self, tmp_path, monkeypatch):
        match, _ = self.setup(tmp_path, monkeypatch, fail=True)
        (match / "answers.json").write_text("old", encoding="utf-8")
        sync.remember(match, 2, backup.signature([match]))

        def cut(*args, **kwargs):
            raise RuntimeError("connection closed")

        monkeypatch.setattr(sync, "rsync", cut)
        monkeypatch.setattr(sync, "remote", lambda config, op, *a, **k: {"matches": {"m": {"day": "2026-11-08", "version": 3}}} if op == "list" else {"day": "2026-11-08", "version": 3})
        assert sync.check(match) is None
        assert "pulling" not in sync.local(match) and sync.local(match)["version"] == 2 and not sync.changed(match)

        # Corrected then: a change on both sides, the owner's choice.
        (match / "answers.json").write_text("corrected since", encoding="utf-8")
        assert sync.changed(match) and sync.check(match)["changed"]

    def test_part_brought_it_does_not_open_until_finished_what_it_holds_set_aside(self, tmp_path, monkeypatch):
        match, calls = self.setup(tmp_path, monkeypatch, fail=True)
        sync.remember(match, 2, backup.signature([match]))
        with pytest.raises(RuntimeError):
            sync.pull("m", match.parent.parent)
        assert not any(o.startswith("--backup-dir") for o in calls[0])

        with pytest.raises(RuntimeError, match="connection closed"):
            sync.check(match)
        assert any(o.startswith("--backup-dir") for o in calls[1])

    def test_a_match_not_here_cut_off_before_any_file_came_is_brought_again(self, tmp_path, monkeypatch):
        match, _ = self.setup(tmp_path, monkeypatch, fail=True)

        def cut(*args, **kwargs):
            raise RuntimeError("connection closed")

        monkeypatch.setattr(sync, "rsync", cut)
        with pytest.raises(RuntimeError):
            sync.pull("m", tmp_path / "other")
        new = tmp_path / "other" / "matches" / "m"
        assert sync.cut_off(new) and not sync.changed(new)


class TestSharedMerge:
    @staticmethod
    def merge(tmp_path, monkeypatch, failing):
        def rsync(config, source, target, *options, times=True):
            if source.rstrip("/").endswith(failing[0]):
                raise failing[1]("rsync said")

        monkeypatch.setattr(sync, "newest_copy", lambda config: "2026-12-06")
        monkeypatch.setattr(sync, "rsync", rsync)
        sync.merge_shared(tmp_path, {"upload": "root@host:/site/"}, roster=False)

    def test_only_a_source_not_there_is_missing_not_a_file_left_behind(self, tmp_path, monkeypatch):
        said = []
        monkeypatch.setattr(sync.subprocess, "run", lambda command, **kwargs: subprocess.CompletedProcess(command, 23, "", said[-1]))
        config = {"upload": "root@host:/site/", "key": "k"}
        for line in (
            'rsync: [sender] change_dir "/b/2026/club" failed: No such file or directory (2)\nrsync error: some files/attrs were not transferred (code 23)',
            'rsync: link_stat "/b/2026/club/" failed: No such file or directory (2)',
            "rsync(12): error: /b/2026/club/: (l)stat: No such file or directory",
        ):
            said.append(line)
            with pytest.raises(sync.Missing):
                sync.rsync(config, "/b/2026/club/", tmp_path)
        for line in ('rsync: [sender] send_files failed to open "/b/2026/club/logo.png": Permission denied (13)', "rsync(12): error: /b/2026/club/logo.png: (l)stat: No such file or directory", ""):
            said.append(line)
            with pytest.raises(RuntimeError) as error:
                sync.rsync(config, "/b/2026/club/", tmp_path)
            assert not isinstance(error.value, sync.Missing)

    def test_a_file_not_in_the_copy_is_passed(self, tmp_path, monkeypatch):
        self.merge(tmp_path, monkeypatch, (backup.SHARED[0], sync.Missing))

    def test_a_connection_lost_is_not_taken_for_a_file_missing(self, tmp_path, monkeypatch):
        with pytest.raises(RuntimeError, match="rsync said"):
            self.merge(tmp_path, monkeypatch, (backup.SHARED[0], RuntimeError))
