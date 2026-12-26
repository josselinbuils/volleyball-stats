import io
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from volleyball_stats import app, awake, doctor, files, jobs, lens, matches, presence

# The camera of the owner's matches, as its card's files name it.
OSMO = {"model": "DJI OsmoAction3", "size": [3840, 2160], "fps": 50.0}


class TestApp:
    @pytest.fixture(autouse=True)
    def room(self, monkeypatch):
        """Room for every run: no test depends on the machine's free disk (CI's runners have less than a run asks)."""
        monkeypatch.setattr(doctor, "room", lambda path: (1e12, None))

    @pytest.fixture
    def place(self, tmp_path, monkeypatch):
        monkeypatch.setattr(app, "OUTPUTS", tmp_path / "outputs")
        monkeypatch.setattr(app, "MATCHES", tmp_path / "outputs" / "matches")
        monkeypatch.setattr(app, "DATA", tmp_path / "data" / "matches")
        monkeypatch.setattr(app, "COURTS", tmp_path / "outputs" / "courts")
        return tmp_path

    @staticmethod
    def match(place, name, *names):
        folder = place / "outputs" / "matches" / name
        folder.mkdir(parents=True)
        (folder / "teams.json").write_text(json.dumps({"teams": [{"name": "A", "colour": None}, {"name": "B", "colour": None}], "date": "2026-11-01"}), encoding="utf-8")
        for file in names:
            (folder / file).write_text("{}", encoding="utf-8")
        return folder

    @staticmethod
    def job(place, name, **fields):
        folder = jobs.folder(place / "outputs")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.json").write_text(json.dumps({"id": name, "kind": "import", "steps": [], "started": 1.0, "ended": 2.0, **fields}), encoding="utf-8")

    def test_tells_what_each_match_waits_for(self, place, monkeypatch):
        # No pipeline of this machine's: one running for real would name these one-letter matches.
        monkeypatch.setattr(app, "commands_running", lambda: "")
        monkeypatch.setattr(awake, "laptop", lambda: None)
        self.match(place, "a")
        self.match(place, "b", app.COURT)
        self.match(place, "c", files.SOURCE)
        self.match(place, "d", "report.md")
        self.match(place, "e")
        self.job(place, "e", failed="court", error="No stored court matches")
        self.match(place, "f", app.COURT)
        self.job(place, "f", kind="pipeline", failed="pipeline", error="boom")
        self.match(place, "g")
        self.job(place, "g", kind="court", failed="court", error="no fit", manual=True)
        found = {m["name"]: m for m in app.preparing([{"path": "d", "ready": True}])}
        assert {k: m["state"] for k, m in found.items()} == {"a": "court", "b": "check", "c": "stalled", "e": "court", "f": "failed", "g": "court"}
        assert found["g"]["fitFailed"] and not found["e"]["fitFailed"]
        # No video: no time; a machine that cannot tell is asked to stay open.
        assert found["b"]["seconds"] is None and not found["b"]["slow"] and found["b"]["laptop"]
        # A stopped analysis starts again where it was: the share kept (none here), its time for the rest.
        assert found["f"]["resume"] == 0.0 and "seconds" in found["f"] and found["c"]["resume"] == 0.0 and "resume" not in found["b"]

    def test_tells_when_the_card_imported_from_may_be_taken_out(self, place):
        self.match(place, "m")
        self.job(place, "m", card="OSMO (E:)")
        assert app.preparing([])[0]["card"] == {"name": "OSMO (E:)", "busy": False}
        # Still copied: its runner just starting, then the copy, then the court looked for.
        for step, busy in ((None, True), ("import", True), ("court", False)):
            record = {"id": "m", "kind": "import", "steps": [{"name": "import", "args": []}], "started": time.time(), "card": "OSMO (E:)", **({"step": step} if step else {})}
            (jobs.folder(place / "outputs") / "m.json").write_text(json.dumps(record), encoding="utf-8")
            assert app.preparing([])[0]["card"]["busy"] is busy

    def test_names_the_card_or_disk_an_import_reads(self, monkeypatch):
        monkeypatch.setattr(app.doctor, "system", lambda: "wsl")
        monkeypatch.setattr(app, "windows_drives", lambda: [("D", ""), ("E", "OSMO ACTION")])
        assert [app.drive_of(Path(p)) for p in ("/mnt/e/DCIM/a.MP4", "/mnt/d/m.mp4", "/mnt/c/Users/x/Downloads/m.mp4", "/home/x/m.mp4")] == ["OSMO ACTION (E:)", "D:", None, None]
        monkeypatch.setattr(app.doctor, "system", lambda: "windows")
        assert [app.drive_of(Path(p)) for p in ("E:\\DCIM\\a.MP4", "C:\\Users\\x\\m.mp4")] == ["OSMO ACTION (E:)", None]
        if os.name == "nt":
            return  # A Mac's paths would get a drive's letter.
        monkeypatch.setattr(app.doctor, "system", lambda: "mac")
        assert [app.drive_of(Path(p)) for p in ("/Volumes/SD_Card/DCIM/a.MP4", "/Volumes/Macintosh HD/Users/x/m.mp4", "/Users/x/m.mp4")] == ["SD_Card", None, None]

    def test_releases_the_card_in_every_mount_namespace(self, monkeypatch):
        # A service started while the card was mounted keeps its own copy of the mount: Windows could not eject it.
        ran, run = [], subprocess.run
        monkeypatch.setattr(app.doctor, "system", lambda: "wsl")
        monkeypatch.setattr(app.subprocess, "run", lambda args, **_: ran.append(args))
        app.release([Path("/mnt/e/DCIM/a.MP4"), Path("/mnt/e/DCIM/b.MP4"), Path("/mnt/c/Users/x/m.mp4")])
        assert len(ran) == 1 and ran[0][-3:] == [app.UNMOUNT, "sh", "/mnt/e"] and "nsenter" in app.UNMOUNT
        if os.name != "nt":
            assert run(["sh", "-n", "-c", app.UNMOUNT]).returncode == 0

    def test_a_stopped_analysis_tells_the_share_of_its_tracking_kept(self, place, monkeypatch):
        from volleyball_stats import resume

        monkeypatch.setattr(awake, "laptop", lambda: False)
        folder = self.match(place, "m", app.COURT)
        self.job(place, "m", kind="pipeline", failed="pipeline", error="stopped")
        resume.start(folder / resume.FOLDER, "k", 4 * resume.CHUNK)
        resume.save(folder / resume.FOLDER, resume.CHUNK, [], [], None)
        assert app.preparing([])[0]["resume"] == 0.25
        (folder / "ball.csv").write_text("", encoding="utf-8")
        (folder / "players.csv").write_text("", encoding="utf-8")
        assert app.preparing([])[0]["resume"] == 1.0

    def test_lists_the_tasks_running_or_just_ended(self, place):
        import time

        self.match(place, "m")
        self.job(place, "old", kind="hosting")
        self.job(place, "m", kind="pipeline", ended=time.time(), failed="pipeline", error="boom")
        review = {"running": True, "steps": ["page", "copies"], "done": 1, "stage": None, "fraction": 0.6, "part": 0.2, "left": 30.0, "elapsed": 9.0, "late": False}
        found = {t["id"]: t for t in app.tasks(review, "m")}
        assert set(found) == {"review", "m"}
        assert found["review"]["step"] == "copies" and found["review"]["teams"] == ["A", "B"] and found["review"]["running"]
        assert found["m"]["failed"] and found["m"]["match"] == "m" and not found["m"]["running"]
        self.job(place, "s", kind="pipeline", ended=time.time(), failed="pipeline", error="stopped")
        assert "s" not in {t["id"] for t in app.tasks(None)}
        failed = app.tasks({"running": False, "failed": "copies", "error": "boom"}, "m")[0]
        assert failed["step"] == "copies" and failed["failed"] and app.tasks(None) == [found["m"]]

    def test_the_automatic_backup_is_the_site_tabs_job_and_one_runs_at_a_time(self, place, monkeypatch):
        started = []
        monkeypatch.setattr(jobs, "start", lambda outputs, job_id, kind, steps, **extra: started.append((job_id, extra)))
        app.start_backup(auto=True)
        app.start_backup()
        assert started == [(app.BACKUP, {"auto": True}), (app.BACKUP, {})]
        monkeypatch.undo()
        monkeypatch.setattr(app, "OUTPUTS", place / "outputs")
        monkeypatch.setattr(jobs, "state", lambda outputs: [{"id": app.BACKUP, "kind": "backup", "running": True, "auto": True, "started": 1.0}])
        assert app.tasks(None)[0]["auto"]
        monkeypatch.setattr(jobs, "is_running", lambda outputs, job_id: True)
        with pytest.raises(jobs.Running):
            app.start_backup()

    def test_swaps_the_sides(self, place):
        folder = self.match(place, "a")
        app.swap("a")
        assert [t["name"] for t in json.loads((folder / "teams.json").read_text(encoding="utf-8"))["teams"]] == ["B", "A"]

    def test_deletes_only_a_match_not_reviewed(self, place):
        self.match(place, "a")
        (place / "data" / "matches" / "a").mkdir(parents=True)
        (place / "outputs" / "cache" / "gesture" / "a").mkdir(parents=True)
        (place / "outputs" / "cache" / "play").mkdir(parents=True)
        for kept in ("a.u8", "a.json", "ab.u8"):
            (place / "outputs" / "cache" / "play" / kept).touch()
        app.delete("a")
        assert not (place / "outputs" / "matches" / "a").exists() and not (place / "data" / "matches" / "a").exists()
        assert not (place / "outputs" / "cache" / "gesture" / "a").exists()
        assert [p.name for p in (place / "outputs" / "cache" / "play").iterdir()] == ["ab.u8"]
        self.match(place, "b", "identity_answers.json")
        with pytest.raises(PermissionError):
            app.delete("b")

    def test_refuses_an_analysis_or_a_training_without_room_for_it(self, place, monkeypatch):
        self.match(place, "a")
        started = []
        monkeypatch.setattr(doctor, "busy", lambda: {"status": "ok"})
        monkeypatch.setattr(app, "court_of", lambda name: place)
        monkeypatch.setattr(jobs, "start", lambda *a, **k: started.append(a[1]))
        monkeypatch.setattr(doctor, "room", lambda path: (5e9, "C:"))
        for route, needed in (("run", 6), ("learn", 20)):
            answer = app.handle("POST", f"/app/{route}", "", {"match": "a"}, list)
            assert answer[2] == 409 and json.loads(answer[0])["error"] == f"disk:{needed}:C:"
        assert not started
        monkeypatch.setattr(doctor, "room", lambda path: (1e12, None))
        assert app.handle("POST", "/app/learn", "", {}, list)[2] == 200 and started == [app.LEARN]

    def test_carries_the_teams_to_the_import(self):
        assert app.team_flag([{"name": " A ", "colour": "#ff0000"}, {"name": "B"}]) == "A:#ff0000,B"
        for teams in ([{"name": "A,B"}, {"name": "C"}], [{"name": "A"}], [{"name": "A", "colour": "nope"}, {"name": "B"}]):
            with pytest.raises(ValueError):
                app.team_flag(teams)

    def test_refuses_paths_out_of_the_matches(self, place):
        assert app.handle("POST", "/app/swap", "", {"match": "../x"}, list)[2] == 400
        assert app.handle("GET", "/app/image", "match=..&kind=start", {}, list)[2] == 404
        assert app.handle("GET", "/other", "", {}, list) is None

    def test_lists_the_teams_played_most_matches_first(self, place):
        self.match(place, "one")
        (self.match(place, "two") / "teams.json").write_text(json.dumps({"teams": [{"name": "C"}, {"name": "B"}]}), encoding="utf-8")
        assert app.played_teams() == ["B", "A", "C"]

    def test_the_net_is_the_last_match_s_else_a_men_s(self, place):
        assert app.last_net() == 2.43
        (self.match(place, "2026-01-01-a") / "teams.json").write_text(json.dumps({"teams": [], "net": 2.24}), encoding="utf-8")
        (self.match(place, "2026-02-01-b") / "teams.json").write_text(json.dumps({"teams": []}), encoding="utf-8")
        assert app.last_net() == 2.24

    def test_saves_the_server_for_every_match(self, place):
        folder = self.match(place, "one")
        (folder / "source.json").write_text(json.dumps({"video": str(folder / "one.mp4"), "court": str(folder / "court.json")}), encoding="utf-8")
        (folder / "publish.json").write_text(json.dumps({"club": 2, "video": True}), encoding="utf-8")
        (place / "k").write_text("", encoding="utf-8")
        body = {"address": "root@1.2.3.4", "folder": "/srv/site", "key": str(place / "k"), "url": "https://x.org/v"}
        answer = app.handle("POST", "/app/server", "", body, list)
        assert answer[2] == 200 and json.loads(answer[0])["server"] == {**body, "folder": "/srv/site/", "url": "https://x.org/v/"}
        assert json.loads((place / "outputs" / "matches" / "one" / "publish.json").read_text(encoding="utf-8")) == {
            "club": 2, "video": True, "upload": "root@1.2.3.4:/srv/site/", "key": str(place / "k"), "url": "https://x.org/v/", "site": "outputs/hosted"
        }
        assert app.handle("POST", "/app/server", "", {**body, "address": "nobody"}, list)[2] == 400
        assert app.handle("POST", "/app/server", "", {**body, "address": "-oProxyCommand@x"}, list)[2] == 400
        assert app.handle("POST", "/app/server", "", {**body, "key": str(place / "gone")}, list)[0] == json.dumps({"error": "key"}).encode()

    def test_looks_for_a_court_in_a_named_gym_renames_and_deletes_gyms_and_keeps_a_view_found_elsewhere(self, place, monkeypatch):
        from volleyball_stats.court import Calibration

        courts = place / "outputs" / "courts"
        monkeypatch.setattr(app, "COURTS", courts)
        monkeypatch.setattr(app, "video_of", lambda name: place / f"{name}.mp4")
        started = []
        monkeypatch.setattr(app.jobs, "start", lambda outputs, job_id, kind, steps, **extra: started.append((steps[0][1], extra)))
        Calibration(np.eye(3), size=[1280, 720]).save(courts / "aspom" / "a.json")
        folder = self.match(place, "m")

        assert app.handle("POST", "/app/court/auto", "", {"match": "m", "gym": "Gymnase Dorat"}, list)[2] == 200
        assert started[0][0][-2:] == ["--gym", "gymnase_dorat"] and started[0][1] == {"gym": "gymnase_dorat"}
        # Placed by hand in a new gym: its name kept as typed.
        clicks = {k: [float(i), 2.0] for i, k in enumerate(["corner_left_far", "corner_right_far", "corner_left_near", "corner_right_near"])}
        assert app.handle("POST", "/app/court/fit", "", {"match": "m", "clicks": clicks, "court": "Salle Bègles"}, list)[2] == 200
        assert "salle_begles" in started[-1][0] and (courts / "salle_begles" / ".name.json").read_text(encoding="utf-8") == '{"name": "Salle Bègles"}'
        answer = app.handle("POST", "/app/courts/rename", "", {"gym": "aspom", "name": "Dorat"}, list)
        assert json.loads(answer[0])["gyms"] == [{"name": "dorat", "label": "Dorat", "views": 1, "picture": False}]
        assert app.handle("POST", "/app/courts/rename", "", {"gym": "dorat", "name": "?!"}, list)[2] == 400
        # Found with the camera elsewhere: a view of its gym once its lines are approved.
        Calibration(np.eye(3), size=[1280, 720]).save(folder / app.COURT)
        (folder / "court_gym.json").write_text(json.dumps({"gym": "dorat", "new": True}), encoding="utf-8")
        app.keep_view("m")
        assert json.loads(app.handle("GET", "/app/courts", "", None, list)[0])["gyms"] == [{"name": "dorat", "label": "Dorat", "views": 2, "picture": False}]
        app.keep_view("m")
        assert json.loads(app.handle("POST", "/app/courts/delete", "", {"gym": "dorat"}, list)[0])["gyms"] == []

    def test_starts_a_placement_from_the_newest_of_the_court_the_search_s_miss_and_the_clicks(self, place, monkeypatch):
        import os

        from volleyball_stats import court
        from volleyball_stats.court import Calibration

        courts = place / "outputs" / "courts"
        monkeypatch.setattr(app, "COURTS", courts)
        folder = self.match(place, "m")
        get = lambda: json.loads(app.handle("GET", "/app/court/start", "match=m", None, list)[0])
        assert get() == {}
        (folder / app.GUESS).write_text(json.dumps({"gym": "dorat", "clicks": {"corner_left_far": [1, 2]}}), encoding="utf-8")
        assert get() == {"gym": "Dorat", "clicks": {"corner_left_far": [1, 2]}}
        # Placed by hand since: its own court, its gym the view it made.
        calibration = Calibration(np.diag([10.0, 10.0, 1.0]), clicks={"post_far": [5, -50]}, size=[1280, 720])
        calibration.save(folder / app.COURT)
        calibration.save(courts / "dorat" / "m.json")
        Calibration(np.eye(3), size=[1280, 720]).save(courts / "dorat" / "other.json")
        os.utime(folder / app.GUESS, (1, 1))
        answer = get()
        assert answer["gym"] == "Dorat" and answer["clicks"]["corner_left_near"] is None and answer["clicks"]["corner_right_near"] == [90.0, 45.0]
        assert answer["clicks"]["post_far"] is None and answer["clicks"]["post_near"] is None
        # Clicks that did not fit, newer: they, with the gym given.
        (folder / app.CLICKS).write_text(json.dumps({"corner_left_far": [3, 4]}), encoding="utf-8")
        jobs_folder = app.jobs.folder(place / "outputs")
        jobs_folder.mkdir(parents=True, exist_ok=True)
        (jobs_folder / "m.json").write_text(json.dumps({"id": "m", "kind": "court", "steps": [{"name": "court", "args": ["fit", "--court", "dorat", "--out", "x"]}]}), encoding="utf-8")
        assert get() == {"gym": "Dorat", "clicks": {"corner_left_far": [3, 4]}}
        # The gym as it was named.
        court.name(courts, "dorat", "DORAT")
        assert get()["gym"] == "DORAT"
        assert app.handle("GET", "/app/court/start", "match=../x", None, list)[2] == 404

    def test_fits_a_clicked_court_with_its_cameras_lens(self, place, monkeypatch):
        started = []
        monkeypatch.setattr(app.jobs, "start", lambda outputs, job_id, kind, steps, manual: started.append(steps[0][1]))
        folder = self.match(place, "m")
        clicks = {"corner_left_far": [1, 2], "attack_left_far": [3, 4], "center_far": [5, 6], "corner_left_near": [7, 8]}
        # Imported before cameras were told apart: the outputs folder's one lens, once calibrated.
        app.fit_court("m", clicks, "Gym")
        (place / "outputs" / lens.LEGACY).write_text("{}", encoding="utf-8")
        app.fit_court("m", clicks, "Gym")
        assert "--lens" not in started[0] and started[1][-2:] == ["--lens", str(place / "outputs" / lens.LEGACY)]
        # Its camera named: that camera's profile, none for one unknown, which the card says.
        (folder / lens.CAMERA).write_text(json.dumps(OSMO), encoding="utf-8")
        app.fit_court("m", clicks, "Gym")
        assert started[2][-1].endswith("dji_osmoaction3_3840x2160_50.json") and app.lens_need("m") is None
        (folder / lens.CAMERA).write_text(json.dumps({**OSMO, "model": "Apple iPhone 15"}), encoding="utf-8")
        app.fit_court("m", clicks, "Gym")
        assert "--lens" not in started[3] and app.lens_need("m") == "none"
        # Calibrated since a court placed without it: to place again.
        (folder / app.COURT).write_text(json.dumps({"lens": None}), encoding="utf-8")
        own = place / "outputs" / lens.OWN / "iphone.json"
        own.parent.mkdir()
        own.write_text(json.dumps({"camera": {**OSMO, "model": "Apple iPhone 15"}, "made": "2026-11-26T10:00:00"}), encoding="utf-8")
        assert app.lens_need("m") == "refit"
        assert [(k["model"], k["own"]) for k in app.lens_state()["lenses"]] == [("Apple iPhone 15", True), ("DJI OsmoAction3", False)]

    def test_calibrates_on_the_recordings_first_chapter(self, place, monkeypatch):
        started = []
        monkeypatch.setattr(app.jobs, "start", lambda outputs, job_id, kind, steps: started.append((job_id, kind, steps[0][1])))
        monkeypatch.setattr(app, "chapters_of", lambda source, recording: [type("Chapter", (), {"path": Path(f"{source}/{recording}a.mp4")})(), None])
        assert app.handle("POST", "/app/lens/calibrate", "", {"source": "card", "recording": 2}, list)[2] == 200
        assert started == [("lens", "lens", ["volleyball_stats.lens", "calibrate", str(Path("card/2a.mp4")), "--outputs", str(place / "outputs")])]
        assert app.handle("GET", "/app/board", "", {}, list)[1] == "image/png"
        self.job(place, "lens", kind="lens")
        result = {"camera": OSMO, "views": 4, "kept": False, "why": "views"}
        (jobs.folder(place / "outputs") / "lens.log").write_text("board on 4 frames\n" + lens.RESULT + json.dumps(result) + "\n", encoding="utf-8")
        assert app.lens_state()["job"]["result"] == result

    def test_tests_the_framing_then_places_its_court_by_hand(self, place, monkeypatch):
        from volleyball_stats import placement

        started = []
        monkeypatch.setattr(app.jobs, "start", lambda outputs, job_id, kind, steps: started.append((job_id, steps[0][1])))
        monkeypatch.setattr(app, "chapters_of", lambda source, recording: [type("Chapter", (), {"path": Path(f"{source}/{recording}a.mp4")})()])
        assert app.handle("POST", "/app/placement/test", "", {"source": "card", "recording": 1}, list)[2] == 200
        assert started[0] == ("placement", ["volleyball_stats.placement", "test", str(Path("card/1a.mp4")), "--outputs", str(place / "outputs")])
        # No stored court matched: the test's picture, to click.
        folder = place / "outputs" / placement.FOLDER
        folder.mkdir(parents=True)
        (folder / placement.BACKGROUND).write_bytes(b"png")
        self.job(place, "placement", kind="placement")
        assert app.placement_state()["court"] and app.placement_state()["verdict"] is None
        assert app.handle("GET", "/app/placement/image", "kind=background", {}, list)[:2] == (b"png", "image/png")
        assert app.handle("GET", "/app/placement/image", "kind=picture", {}, list)[2] == 404
        clicks = {"corner_left_far": [1, 2], "attack_left_far": [3, 4], "center_far": [5, 6], "corner_left_near": [7, 8]}
        assert app.handle("POST", "/app/placement/fit", "", {"clicks": {"corner_left_far": [1, 2]}, "court": "Gym"}, list)[2] == 400
        assert app.handle("POST", "/app/placement/fit", "", {"clicks": clicks, "court": "Salle Jean Zay"}, list)[2] == 200
        assert started[1][1][:2] == ["volleyball_stats.placement", "fit"] and started[1][1][-4:] == ["--court", "salle_jean_zay", "--outputs", str(place / "outputs")]
        assert json.loads((folder / "clicks.json").read_text(encoding="utf-8")) == clicks
        (folder / placement.VERDICT).write_text(json.dumps({"found": True, "ok": True}), encoding="utf-8")
        assert app.placement_state()["verdict"] == {"found": True, "ok": True} and not app.placement_state()["court"]

    def test_the_pages_language_is_one_it_names_else_french(self):
        assert [app.language(body) for body in ({"lang": "en"}, {}, {"lang": "../en"}, {"lang": 3}, {"lang": "--code"})] == ["en", "fr", "fr", "fr", "fr"]

    def test_exports_only_the_matches_ready(self, place, monkeypatch):
        started = []
        monkeypatch.setattr(app.jobs, "start", lambda outputs, job_id, kind, steps: started.append(steps[0][1]))
        listed = lambda: [{"path": "one", "name": "one", "ready": True}, {"path": "two", "ready": False}, {"path": "three", "ready": True, "missing": "video"}]  # noqa: E731
        answer = json.loads(app.handle("GET", "/app/export", "", {}, listed)[0])
        assert [m["path"] for m in answer["matches"]] == ["one"] and answer["file"] is None
        assert app.handle("POST", "/app/export", "", {"matches": ["two"]}, listed)[2] == 400
        assert app.handle("POST", "/app/export", "", {"matches": []}, listed)[2] == 400
        assert app.handle("GET", "/app/export/file", "", {}, listed)[2] == 404
        assert app.handle("POST", "/app/export", "", {"matches": ["one"], "folder": "../x"}, listed)[2] == 400
        assert app.handle("POST", "/app/export", "", {"matches": ["one"], "folder": "matches"}, listed)[2] == 200
        assert started == [["volleyball_stats.matches", "--export", str(place / "outputs" / "export" / "site.zip"), "--folder", "matches", "--match", str(place / "outputs" / "matches" / "one")]]
        # Once done: the zip, and the matches it holds.
        self.job(place, "export", kind="export", steps=[{"name": "export", "args": started[0]}])
        (place / "outputs" / "export" / "site.zip").parent.mkdir(parents=True)
        (place / "outputs" / "export" / "site.zip").write_bytes(b"zip")
        answer = json.loads(app.handle("GET", "/app/export", "", {}, listed)[0])
        assert answer["file"]["size"] == 3 and answer["file"]["matches"] == ["one"] and answer["file"]["folder"] == "matches"
        assert app.handle("GET", "/app/export/file", "", {}, listed)[:2] == (place / "outputs" / "export" / "site.zip", "application/zip")

    def test_puts_online_the_matches_picked(self, place, monkeypatch):
        started = []
        monkeypatch.setattr(app.jobs, "start", lambda outputs, job_id, kind, steps: started.append(steps[0][1]))
        monkeypatch.setattr(app, "server_state", lambda: {})
        monkeypatch.setattr(app.server, "listed", lambda outputs: [{"name": "one", "new": False}, {"name": "two", "new": False}, {"name": "new", "new": True}])
        first = []
        monkeypatch.setattr(app.server, "first_upload", lambda outputs, names, video: first.append((names, video)))
        matches = str(place / "outputs" / "matches")
        assert app.handle("POST", "/app/server/host", "", {}, list)[2] == 200
        assert started[-1] == ["volleyball_stats.matches", "--all", matches, "--lang", "fr"]
        assert app.handle("POST", "/app/server/host", "", {"matches": ["two"], "lang": "en"}, list)[2] == 200
        assert started[-1] == ["volleyball_stats.matches", "--all", matches, "--only", "two", "--lang", "en"]
        for wrong in (["three"], [], "two"):
            assert app.handle("POST", "/app/server/host", "", {"matches": wrong}, list)[2] == 400
        assert len(started) == 2 and not first
        # A match not online yet: its first upload's choice made, the videos' password chosen with the first video.
        assert app.handle("POST", "/app/server/host", "", {"matches": ["new", "one"], "video": False}, list)[2] == 200
        assert first == [(["new"], False)] and started[-1][-6:-2] == ["--only", "new", "--only", "one"]
        chosen = []
        from volleyball_stats import matches as app_matches

        monkeypatch.setattr(app_matches, "password", lambda outputs: None)
        monkeypatch.setattr(app_matches, "set_password", lambda outputs, password: chosen.append(password))
        assert app.handle("POST", "/app/server/host", "", {"matches": ["new"], "video": True, "password": "secret-one"}, list)[2] == 200
        assert first[-1] == (["new"], True) and chosen == ["secret-one"]
        # The pages' code alone.
        assert app.handle("POST", "/app/server/host", "", {"code": True}, list)[2] == 200
        assert started[-1] == ["volleyball_stats.matches", "--all", matches, "--code"]

    def test_the_videos_password_shown_and_changed_unless_an_upload_runs(self, place, monkeypatch):
        set_ = []
        monkeypatch.setattr(app, "server_state", lambda: {})
        monkeypatch.setattr(matches, "set_password", lambda outputs, password: set_.append(password))
        monkeypatch.setattr(matches, "password", lambda outputs: "secret-one")
        assert json.loads(app.handle("POST", "/app/server/password/get", "", {}, list)[0]) == {"password": "secret-one", "key": matches.fingerprint("secret-one")}
        assert app.handle("POST", "/app/server/password", "", {"password": "new-password"}, list)[2] == 200
        assert set_ == ["new-password"]
        # The open match's review may be uploading.
        assert app.handle("POST", "/app/server/password", "", {"password": "other-one"}, list, lambda: True)[2] == 409
        monkeypatch.setattr(app.jobs, "is_running", lambda outputs, job: job == app.HOSTING)
        assert app.handle("POST", "/app/server/password", "", {"password": "other-one"}, list)[2] == 409
        assert set_ == ["new-password"]

    def test_the_social_endpoint_s_tokens_and_switch(self, place, monkeypatch):
        from volleyball_stats import social

        done = []
        monkeypatch.setattr(social, "view", lambda outputs: {"on": True})
        monkeypatch.setattr(social, "switch", lambda outputs, on: done.append(on))
        monkeypatch.setattr(social, "create", lambda outputs, name, days: f"https://x.org/social/{name}/{days}")
        monkeypatch.setattr(social, "revoke", lambda outputs, token: done.append(token))
        assert json.loads(app.handle("POST", "/app/social/token", "", {"name": "IA", "days": 7}, list)[0]) == {"link": "https://x.org/social/IA/7", "on": True}
        assert app.handle("POST", "/app/social/on", "", {"on": "yes"}, list)[2] == 400
        assert app.handle("POST", "/app/social/revoke", "", {"id": "a"}, list)[2] == 200
        assert app.handle("POST", "/app/social/on", "", {"on": False}, list)[2] == 200
        monkeypatch.setattr(app.jobs, "is_running", lambda outputs, job: job == app.HOSTING)
        assert app.handle("POST", "/app/social/on", "", {"on": True}, list)[2] == 409
        assert done == ["a", False]

    def test_the_update_starts_unless_answers_are_being_applied(self, monkeypatch):
        started = []
        monkeypatch.setattr(app.jobs, "start", lambda outputs, job_id, kind, steps: started.append(steps[0][1]))
        monkeypatch.setattr(app, "learn_state", lambda listed: {})

        assert app.handle("POST", "/app/learn", "", {}, list, lambda: True)[2] == 409
        assert not started
        assert app.handle("POST", "/app/learn", "", {}, list, lambda: False)[2] == 200
        # Nor an upload, an export or a bringing of matches.
        for route in ("server/host", "export", "netlify/publish", "server/pull"):
            assert app.handle("POST", f"/app/{route}", "", {}, list, lambda: True)[2] == 409
        assert started == [["volleyball_stats.learn", "--update", str(app.MATCHES)]]
        # From a match's review, that match only.
        app.handle("POST", "/app/learn", "", {"here": True}, list, lambda: False, open_match="m")
        assert started[-1] == ["volleyball_stats.learn", "--update", str(app.MATCHES), "--only", "m"]
        app.handle("POST", "/app/learn", "", {"here": True}, list, lambda: False)
        assert started[-1] == ["volleyball_stats.learn", "--update", str(app.MATCHES)]

    def test_the_update_leaves_the_running_program_to_the_next_start_on_windows(self, monkeypatch):
        # Windows refuses to replace the `stats.exe` a server runs from: the libraries synced only, no sync at the restart.
        runs = []
        monkeypatch.setattr(app.updates, "git", lambda root: False)
        monkeypatch.setattr(app.updates, "install", lambda root: "a" * 40)
        monkeypatch.setattr(app, "uv", lambda: "uv")
        monkeypatch.setattr(app.subprocess, "run", lambda cmd, **_: runs.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", ""))
        app.update()
        assert runs[0][:4] == ["uv", "sync", "--inexact", "--no-install-project"]
        for windows, synced in ((True, False), (False, True)):
            monkeypatch.setattr(app.procs, "WINDOWS", windows)
            assert ("--no-sync" not in app.restart_command(["--port", "1"])) == synced

    @pytest.mark.skipif(not shutil.which("git"), reason="no git")
    def test_an_update_over_a_change_of_this_machine_takes_the_new_code_and_keeps_the_change_in_the_stash(self, monkeypatch, tmp_path, capsys):
        def git(where, *args):
            subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

        (tmp_path / "up").mkdir()
        git(tmp_path / "up", "init", "-q", "-b", "main")
        (tmp_path / "up" / "w.json").write_text('{"a": 1}\n')
        git(tmp_path / "up", "add", "w.json")
        git(tmp_path / "up", "commit", "-qm", "one")
        git(tmp_path, "clone", "-q", "up", "down")
        (tmp_path / "up" / "w.json").write_text('{"a": 2}\n')
        git(tmp_path / "up", "commit", "-qam", "two")
        (tmp_path / "down" / "w.json").write_text('{"a": 3}\n')
        # The stash a commit: a machine without git's identity (CI) has it from here.
        for key in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
            monkeypatch.setenv(key, "t@t")
        monkeypatch.setattr(app.git_check, "ROOT", tmp_path / "down")
        monkeypatch.setattr(app.updates, "git", lambda root: True)
        monkeypatch.setattr(app, "uv", lambda: None)

        app.update()

        assert (tmp_path / "down" / "w.json").read_text() == '{"a": 2}\n'
        assert "w.json" in capsys.readouterr().err
        stash = subprocess.run(["git", "-C", str(tmp_path / "down"), "stash", "show", "-p"], capture_output=True, text=True).stdout
        assert '+{"a": 3}' in stash

    def test_an_update_whose_libraries_failed_stays_due_and_holds_nothing(self, monkeypatch, tmp_path):
        monkeypatch.setattr(app.git_check, "ROOT", tmp_path)
        monkeypatch.setattr(app.updates, "git", lambda root: False)
        monkeypatch.setattr(app.updates, "install", lambda root: "a" * 40)
        monkeypatch.setattr(app, "uv", lambda: "uv")
        monkeypatch.setattr(app.jobs, "state", lambda outputs: [])
        code = []
        monkeypatch.setattr(app.subprocess, "run", lambda cmd, **_: subprocess.CompletedProcess(cmd, code.pop() if code else 1, "", "offline"))
        assert app.handle("POST", "/app/update", "", {}, list)[2] == 409
        assert not app.UPDATING.is_set()
        assert app.updates.behind(tmp_path)["behind"] == 1 and app.git_check.behind(tmp_path)["behind"] == 1
        code.append(0)
        app.update()
        assert not (tmp_path / app.updates.UNSYNCED).exists()

    def test_updates_an_install_by_itself_when_idle(self, monkeypatch, place):
        done, restarted, idle, asked = [], threading.Event(), [False], []
        monkeypatch.setattr(app.updates, "installed", lambda root: {"commit": "b" if done else "a"})
        monkeypatch.setattr(app.updates, "behind", lambda root: asked.append("behind") or {"behind": 2})
        monkeypatch.setattr(app, "update", lambda: done.append(app.handle("POST", "/app/import", "", {}, list)[2]))
        app.auto_update(lambda: asked.append("idle") or idle[0], restarted.set, every=0.01)
        time.sleep(0.05)
        # A job or a review open: it waits. Asked last: a job may start during the feed's request.
        assert not done and not restarted.is_set() and asked[:2] == ["behind", "idle"]
        idle[0] = True
        assert restarted.wait(1)
        # Nothing else starts meanwhile, the pages show it.
        assert done == [409] and app.tasks()[0] == {"id": "code", "kind": "code", "running": True}
        app.UPDATING.clear()

    def test_an_automatic_update_bringing_nothing_never_starts_the_server_again(self, monkeypatch, tmp_path):
        done, restarted, code = [], [], ["a"]
        monkeypatch.setattr(app.git_check, "ROOT", tmp_path)
        monkeypatch.setattr(app.updates, "installed", lambda root: {"commit": code[-1]})
        # The feed names a commit GitHub's archive does not hold yet.
        monkeypatch.setattr(app.updates, "behind", lambda root: {"behind": 1})
        monkeypatch.setattr(app, "update", lambda: done.append(app.UPDATING.is_set()))
        thread = app.auto_update(lambda: True, lambda: restarted.append(code[-1]), every=0.01)
        deadline = time.monotonic() + 5
        while len(done) < 3 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert done[:3] == [True] * 3 and not restarted
        # Once it does.
        monkeypatch.setattr(app, "update", lambda: code.append("b"))
        thread.join(5)
        assert restarted == ["b"]
        app.UPDATING.clear()

    def test_a_restart_that_fails_leaves_the_app_s_actions_free(self, monkeypatch):
        def refused(*args):
            raise OSError("no such program")

        lock = threading.Lock()
        monkeypatch.setattr(app, "restart_command", lambda args: ["stats"])
        monkeypatch.setattr(app.procs, "WINDOWS", False)
        monkeypatch.setattr(app.os, "execv", refused)
        app.UPDATING.set()
        app.restart_after([], lock)
        deadline = time.monotonic() + 5
        while (app.UPDATING.is_set() or lock.locked()) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert not app.UPDATING.is_set() and not lock.locked()

    def test_uninstalls_what_the_installers_put_and_keeps_the_rest(self, monkeypatch, tmp_path):
        monkeypatch.setattr(app.procs, "WINDOWS", False)
        monkeypatch.setattr(app, "stop", lambda port: 0)

        def install(home, uv_ours):
            root, cache, pythons, tool = home / "volleyball-stats", home / ".cache/uv", home / ".local/share/uv/python", home / ".local/bin/uv"
            made = [root / "src/pkg/mod.py", root / "src/pkg/__pycache__/mod.pyc", root / ".venv/lib/x", root / "models/m.pt", root / "notes.txt", root / "outputs/matches/m/teams.json", cache / "wheel", pythons / "cpython/bin/python", tool, home / ".local/bin/uvx", home / ".local/bin/volleyball-stats", home / ".local/share/volleyball-stats/ffmpeg/bin/ffmpeg"]
            for path in made + ([home / ".local/share/volleyball-stats/uv-installed"] if uv_ours else []):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x", encoding="utf-8")
            (root / ".install.json").write_text(json.dumps({"commit": "a" * 40, "files": ["src/pkg/mod.py"]}), encoding="utf-8")
            monkeypatch.setenv("HOME", str(home))
            monkeypatch.setattr(app.git_check, "ROOT", root)
            monkeypatch.setattr(app, "OUTPUTS", root / "outputs")
            monkeypatch.setattr(app, "UV_OURS", home / ".local/share/volleyball-stats/uv-installed")
            monkeypatch.setattr(app.shortcut, "LAUNCHER", home / ".local/bin/volleyball-stats")
            monkeypatch.setattr(app.shortcut, "MADE", home / ".local/share/volleyball-stats/shortcut")
            monkeypatch.setattr(app.shortcut, "APPLICATIONS", home / "Applications")
            monkeypatch.setattr(app, "uv", lambda: str(tool))
            monkeypatch.setattr(app.subprocess, "run", lambda command, **_: app.subprocess.CompletedProcess(command, 0, str(cache if command[1] == "cache" else pythons) + "\n"))
            return root, cache, pythons, tool

        root, cache, pythons, tool = install(tmp_path / "a", uv_ours=True)
        assert app.uninstall(8765, matches=False) == 0
        # The user's own file and the matches stay; uv, brought by the installers, goes with its cache and Pythons.
        assert sorted(p.name for p in root.iterdir()) == ["notes.txt", "outputs"]
        assert not any(p.exists() for p in (cache, pythons, tool, tool.with_name("uvx"), tool.with_name("volleyball-stats"), tmp_path / "a/.local/share/volleyball-stats"))
        # No install left to remove (as in a git checkout): nothing removed.
        assert app.uninstall(8765, matches=True) == 1 and (root / "outputs").exists()

        # uv there before: only its cache, the room the libraries took, emptied.
        root, cache, pythons, tool = install(tmp_path / "b", uv_ours=False)
        assert app.uninstall(8765, matches=True) == 0
        assert sorted(p.name for p in root.iterdir()) == ["notes.txt"] and not cache.exists() and pythons.exists() and tool.exists()

    def test_leaves_a_git_checkout_to_its_owner(self, monkeypatch):
        asked = threading.Event()
        monkeypatch.setattr(app.updates, "installed", lambda root: None)
        monkeypatch.setattr(app.updates, "behind", lambda root: asked.set())
        app.auto_update(lambda: True, lambda: None, every=3600)
        assert not asked.wait(0.1)

    def test_refuses_to_quit_while_applying(self):
        assert app.handle("POST", "/app/quit", "", {}, list, lambda: True)[2] == 409
        assert app.handle("POST", "/app/quit", "", {}, list, lambda: False)[2] == 200

    def test_opens_the_page_in_a_window_of_its_own(self, monkeypatch):
        monkeypatch.setattr(app.shutil, "which", lambda name: "/usr/bin/chromium" if name == "chromium" else None)
        assert app.app_window("http://127.0.0.1:8765/", "linux") == ["chromium", "--app=http://127.0.0.1:8765/"]
        monkeypatch.setattr(app.shutil, "which", lambda name: None)
        assert app.app_window("http://127.0.0.1:8765/", "linux") is None
        edge = Path(__file__)
        monkeypatch.setitem(app.APP_BROWSERS, "windows", ["C:\\nowhere\\chrome.exe", str(edge)])
        assert app.app_window("http://127.0.0.1:8765/", "windows") == [str(edge), "--app=http://127.0.0.1:8765/"]

    def test_under_wsl_opens_the_page_once_windows_reaches_the_server(self, monkeypatch):
        tries, shown = iter([False, False, True]), []
        monkeypatch.setattr(app, "reached_from_windows", lambda url: next(tries))
        monkeypatch.setattr(app, "show", lambda url: shown.append(url))
        monkeypatch.setattr(app.time, "sleep", lambda s: None)
        app.open_once_reached("http://127.0.0.1:8765/")
        assert shown == ["http://127.0.0.1:8765/"] and next(tries, None) is None

    def test_reads_the_word_after_stats(self):
        assert app.parse([]) == (None, [])
        assert app.parse(["browser", "m", "--port", "9000"]) == ("browser", ["m", "--port", "9000"])
        assert app.parse(["server", "m"]) == ("server", ["m"])
        assert app.parse(["stop"]) == ("stop", [])
        assert app.parse(["m", "--no-browser"]) == ("server", ["m"])
        assert app.parse(["--stop"]) == ("stop", [])
        assert {command: app.OPENING[command] for command in (None, "browser", "server")} == {None: "window", "browser": "tab", "server": None}

    def test_refuses_to_start_at_a_lowered_priority(self, monkeypatch):
        monkeypatch.setattr(app.procs, "priority", lambda: 5)
        monkeypatch.setattr(app.os, "chdir", lambda path: None)
        monkeypatch.setattr(app.shortcut, "update_launcher", lambda: None)
        monkeypatch.setattr(app, "already_open", lambda port: False)
        monkeypatch.setattr(app.sys, "argv", ["stats", "server"])
        # Set back as it was once the test ends.
        monkeypatch.setenv(app.git_check.CHECKED_ENV, "")
        with pytest.raises(SystemExit, match="lowered priority"):
            app.main()
        # The jobs it starts fetch nothing: the app tells whether the code is late.
        assert os.environ[app.git_check.CHECKED_ENV] == "1"

    def test_hears_from_the_pages(self, monkeypatch):
        pages = presence.Presence()
        monkeypatch.setattr(presence, "PAGES", pages)
        app.handle("POST", "/app/alive", "", {"id": "a"}, list)
        assert "a" in pages.pages
        app.handle("POST", "/app/leaving", "", {"id": "a"}, list)
        assert not pages.pages and pages.left_at is not None

    def test_an_app_opening_a_match_is_open(self, monkeypatch):
        def answers(code):
            def urlopen(url, timeout):
                raise app.urllib.error.HTTPError(url, code, "", {}, None)

            monkeypatch.setattr(app.urllib.request, "urlopen", urlopen)
            return app.already_open(1)

        assert answers(503) and not answers(404)
        # Another program on the port answers its own page, or JSON of its own.
        for body, ours in ((b'{"name": null}', True), (b"<html>", False), (b'{"status": 1}', False)):
            monkeypatch.setattr(app.urllib.request, "urlopen", lambda url, timeout, body=body: io.BytesIO(body))
            assert app.already_open(1) is ours

    def test_the_club_waits_for_an_update_making_the_open_match_again(self, monkeypatch):
        monkeypatch.setattr(app.jobs, "is_running", lambda outputs, job: job == app.LEARN)
        monkeypatch.setattr(app.club_settings, "save", lambda body: pytest.fail("saved"))
        refused = app.handle("POST", "/app/club", "", {"name": "x"}, list, open_match="m")
        assert refused[2] == 409 and json.loads(refused[0]) == {"error": "busy"}
        # And for the open match's run, refused before anything is saved.
        monkeypatch.setattr(app.jobs, "is_running", lambda outputs, job: False)
        monkeypatch.setattr(app.club_settings, "use", lambda theme: pytest.fail("saved"))
        for route, body in (("club", {"name": "x"}), ("club/theme", {"id": "none"})):
            assert app.handle("POST", f"/app/{route}", "", body, list, lambda: True, open_match="m")[2] == 409

    def test_stops_nothing_when_not_running(self, monkeypatch):
        monkeypatch.setattr(app, "already_open", lambda port: False)
        assert app.stop(1) == 0

    def test_answers_an_unreadable_video(self, tmp_path):
        (tmp_path / "DJI_cut.mp4").write_bytes(b"not a video")
        answer = app.handle("POST", "/app/scan", "", {"source": str(tmp_path)}, list)
        assert answer[2] == 400 and json.loads(answer[0])["error"] == "unreadable:DJI_cut.mp4"

    def test_previews_a_recording_and_refuses_one_not_there(self, tmp_path):
        from test_import_match import TestImport

        card = TestImport.card(tmp_path)
        picture = app.handle("GET", "/app/preview", f"source={card}&recording=1&at=3", {}, list)
        assert picture[1:] == ("image/jpeg", 200) and picture[0][:2] == b"\xff\xd8"
        assert app.handle("GET", "/app/preview", f"source={card}&recording=2&at=3", {}, list)[2] == 400

    def test_estimates_the_time_left(self):
        tracking = {"started": 0.0, "stepStarted": 0.0, "step": "pipeline", "stage": "tracking", "progress": 0.5, "duration": app.TOOK_VIDEO_S}
        left = app.time_left(tracking, 100.0)
        assert left > 100.0
        assert app.time_left({**tracking, "duration": app.TOOK_VIDEO_S / 10}, 100.0) < left
        assert app.time_left({"started": 0.0, "step": "import", "progress": 0.25}, 100.0) == pytest.approx(300.0)

    def test_tells_the_match_an_update_rebuilds(self):
        job = {"started": 0.0, "stepStarted": 0.0, "step": "hosting", "stage": "match 2/5", "progress": 0.5}
        assert app.told(job, 60.0) == {"stage": "match", "n": 2, "of": 5, "elapsed": 60.0, "left": pytest.approx(60.0), "late": False}
        assert app.told({**job, "stage": "upload"}, 60.0)["n"] is None
        # A stage outlasting its last duration with nothing counted: no time left to tell.
        late = app.told({**job, "toldLeft": 900.0, "late": 1.0}, 60.0)
        assert (late["left"], late["late"]) == (None, True)


class TestPickVideo:
    def run_as(self, monkeypatch, kind, stdout=b"", returncode=0):
        ran = []

        def run(command, **_):
            ran.append(command)
            return app.subprocess.CompletedProcess(command, returncode, stdout, b"")

        monkeypatch.setattr(app.doctor, "system", lambda: kind)
        monkeypatch.setattr(app.subprocess, "run", run)
        return ran

    @pytest.mark.skipif(os.name == "nt", reason="a Mac's paths")
    def test_gives_the_videos_picked_in_the_finder(self, monkeypatch):
        ran = self.run_as(monkeypatch, "mac", "/Users/léa/Movies/a.mp4\n/Users/léa/Movies/b.mp4\n".encode())
        assert app.picker() == "mac" and app.pick("files") == ["/Users/léa/Movies/a.mp4", "/Users/léa/Movies/b.mp4"]
        assert ran[0][0] == "osascript" and "multiple selections allowed" in " ".join(ran[0])
        self.run_as(monkeypatch, "mac", b"/Volumes/OSMO/DCIM/\n")
        assert app.pick("folder") == ["/Volumes/OSMO/DCIM"]

    def test_a_window_closed_without_a_video_gives_none(self, monkeypatch):
        self.run_as(monkeypatch, "mac", b"", 1)
        assert app.pick() is None
        self.run_as(monkeypatch, "wsl", b"\r\n")
        assert app.pick() is None
        with pytest.raises(ValueError):
            app.pick("anything")

    @pytest.mark.skipif(os.name == "nt", reason="WSL's paths")
    def test_under_wsl_gives_windows_paths_as_wsl_sees_them_their_drive_mounted(self, monkeypatch):
        mounted = []
        ran = self.run_as(monkeypatch, "wsl", "E:\\DCIM\\DJI_001\\match é.MP4\r\nE:\\DCIM\\DJI_001\\b.MP4\r\n".encode())
        monkeypatch.setattr(app, "mount", lambda drive: mounted.append(drive))
        monkeypatch.setattr(app.os.path, "ismount", lambda path: False)
        assert app.pick("files") == ["/mnt/e/DCIM/DJI_001/match é.MP4", "/mnt/e/DCIM/DJI_001/b.MP4"]
        assert mounted == ["E", "E"] and ran[0][0] == "powershell.exe" and "Multiselect" in ran[0][-1]
        # The window opens on top of the page's.
        assert "TopMost = $true" in ran[0][-1] and "ShowDialog($top)" in ran[0][-1]
        ran = self.run_as(monkeypatch, "wsl", b"C:\\Users\\a\\Videos\r\n")
        assert app.pick("folder") == ["/mnt/c/Users/a/Videos"] and "FolderBrowserDialog" in ran[0][-1]

    @pytest.mark.skipif(os.name == "nt", reason="Linux's paths")
    def test_a_linux_desktop_uses_its_own_tool_and_none_means_no_window(self, monkeypatch):
        self.run_as(monkeypatch, "linux", b"/home/a/m.mp4\n/home/a/n.mp4\n")
        monkeypatch.setenv("DISPLAY", ":0")
        monkeypatch.setattr(app.shutil, "which", lambda name: "/usr/bin/kdialog" if name == "kdialog" else None)
        assert app.picker() == "kdialog" and app.pick() == ["/home/a/m.mp4", "/home/a/n.mp4"]
        monkeypatch.setattr(app.shutil, "which", lambda name: None)
        assert app.picker() is None
        with pytest.raises(LookupError, match="picker"):
            app.pick()
        monkeypatch.setattr(app.shutil, "which", lambda name: "/usr/bin/zenity")
        monkeypatch.delenv("DISPLAY")
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        assert app.picker() is None

    def test_on_windows_gives_its_paths_and_drives_as_they_are(self, monkeypatch):
        ran = self.run_as(monkeypatch, "windows", "E:\\DCIM\\DJI_001\\match é.MP4\r\n".encode())
        assert app.picker() == "windows" and app.pick("files") == [str(Path("E:\\DCIM\\DJI_001\\match é.MP4"))] and ran[0][0] == "powershell.exe"
        self.run_as(monkeypatch, "windows", "C:|Windows\r\nE:|OSMO ACTION\r\n".encode())
        monkeypatch.setattr(app.Path, "home", lambda: Path("/nowhere"))
        assert [(s["path"], s["name"], s.get("drive")) for s in app.sources()] == [(str(Path("E:\\")), "OSMO ACTION (E:)", None)]

    def test_names_windows_drives_as_windows_does(self, monkeypatch):
        self.run_as(monkeypatch, "wsl", "C:|Windows\r\nD:|\r\nE:|OSMO ACTION\r\n".encode())
        monkeypatch.setattr(app, "windows_home", lambda: None)
        monkeypatch.setattr(app.os.path, "ismount", lambda path: False)
        monkeypatch.setattr(app.Path, "home", lambda: Path("/nowhere"))
        assert [(s["name"], s.get("drive")) for s in app.sources()] == [("D:", "D"), ("OSMO ACTION (E:)", "E")]


class TestSources:
    def test_several_videos_picked_together_are_one_source(self, tmp_path):
        assert app.paths_of(str(tmp_path)) == tmp_path
        assert app.paths_of([str(tmp_path / "a.mp4")]) == tmp_path / "a.mp4"
        assert app.paths_of([str(tmp_path / "a.mp4"), str(tmp_path / "b.mp4")]) == [tmp_path / "a.mp4", tmp_path / "b.mp4"]
        with pytest.raises(ValueError):
            app.paths_of([])
        assert app.query_source({"source": ["x"]}) == "x" and app.query_source({"source": ["x", "y"]}) == ["x", "y"]
