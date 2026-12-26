import http.client
import json
import threading
import time

import pytest

from volleyball_stats import app, files, matches, network, presence, review_server
from volleyball_stats.review_server import list_page, match_list, openable, range_of, with_review


@pytest.fixture
def server(tmp_path, monkeypatch):
    """The review's server on the list of the matches of an empty folder, on a free port."""
    monkeypatch.setattr(app, "OUTPUTS", tmp_path)
    (tmp_path / "matches").mkdir()
    found = review_server.Server(tmp_path / "matches", "none", 0, tmp_path / "roster.json")
    threading.Thread(target=found.serve_forever, daemon=True).start()
    yield found
    found.shutdown()
    found.server_close()


def test_the_server_starts_without_looking_up_the_machines_name(tmp_path, monkeypatch):
    """`socket.getfqdn` took 35 s on GitHub's Macs before the server answered."""
    monkeypatch.setattr(app, "OUTPUTS", tmp_path)
    monkeypatch.setattr(review_server.socketserver.socket, "getfqdn", lambda *a: pytest.fail("looked the name up"))
    found = review_server.Server(tmp_path, "none", 0, tmp_path / "roster.json")
    found.server_close()

    assert found.port > 0 and found.server_port == found.port


def ask(server, method, path, body=None, headers=None):
    """The status, headers and body of `path` asked of `server`."""
    connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=10)
    connection.request(method, path, body, {"Content-Type": "application/json", **(headers or {})})
    got = connection.getresponse()
    return got.status, dict(got.getheaders()), got.read()


class TestServer:
    def test_is_quiet_when_a_page_goes_and_reports_any_other_error(self, server, capsys):
        for error in (BrokenPipeError(), ConnectionResetError(), ConnectionAbortedError()):
            try:
                raise error
            except OSError:
                server.handle_error(None, ("127.0.0.1", 1))
        assert capsys.readouterr().err == ""
        try:
            raise ValueError("bad answer")
        except ValueError:
            server.handle_error(None, ("127.0.0.1", 1))
        assert "bad answer" in capsys.readouterr().err

    def test_each_page_answers_with_and_without_a_trailing_slash(self, server):
        for path, there in (("/matches?x=1", "/matches/?x=1"), ("/review/", "/review"), ("/page/", "/page"), ("/", "/matches/"), ("/review", "/matches/")):
            status, headers, _ = ask(server, "GET", path)
            assert (status, headers["Location"]) == (302, there)

    def test_a_match_opened_in_a_new_tab_shows_the_list(self, server):
        match = server.out / "2026-01-01-a-vs-b"
        match.mkdir(parents=True)
        (match / "source.json").write_text("{}", encoding="utf-8")
        for path in ("/matches/2026-01-01-a-vs-b", "/matches/2026-01-01-a-vs-b/"):
            status, headers, _ = ask(server, "GET", path)
            assert (status, headers["Location"]) == (302, "/matches/")
        assert ask(server, "GET", "/matches/other")[0] == 404

    def test_without_a_match_it_serves_the_list(self, server):
        assert json.loads(ask(server, "GET", "/current")[2]) == {"name": None}
        status, headers, _ = ask(server, "GET", "/matches/")
        assert status == 200 and headers["Content-Type"].startswith("text/html")
        assert ask(server, "GET", "/nothing")[0] == 404

    def test_its_own_failure_is_told_not_the_connection_cut(self, server, monkeypatch):
        def full():
            raise OSError("No space left on device")

        monkeypatch.setattr(review_server, "match_list", lambda out: full())
        status, _, body = ask(server, "GET", "/matches.json")
        assert status == 500 and "No space left" in json.loads(body)["error"]

    def test_opens_only_a_match_of_the_list(self, server):
        status, _, body = ask(server, "POST", "/open", json.dumps({"name": "none"}))
        assert (status, json.loads(body)) == (400, {"error": "no such match"})
        assert ask(server, "POST", "/open", "{")[0] == 400

    def test_no_other_site_s_page_reads_an_answer(self, server):
        for path in ("/current", "/matches/", "/", "/nothing"):
            assert ask(server, "GET", path)[1]["Cross-Origin-Resource-Policy"] == "same-origin"

    def test_the_local_network_switched_only_when_free_and_told_as_the_server_listens(self, server, monkeypatch):
        restarted = []
        monkeypatch.setenv(network.SESSION, "0")
        monkeypatch.setattr(network, "address", lambda: None)
        server.lan = False
        monkeypatch.setattr(app, "restart_after", lambda args, lock=None: restarted.append(args))
        server.opening = "m"
        status, _, body = ask(server, "POST", "/app/network", json.dumps({"on": True}))
        assert (status, json.loads(body)) == (409, {"error": "busy"}) and not restarted and not network.shared(app.OUTPUTS)
        server.opening = None
        assert ask(server, "POST", "/app/network", json.dumps({"on": True}))[0] == 200
        # The one asked still listens on this machine alone.
        assert network.shared(app.OUTPUTS) and json.loads(ask(server, "GET", "/app/network")[2])["lan"] is False
        # Started again once its answer has left.
        deadline = time.monotonic() + 5
        while not restarted and time.monotonic() < deadline:
            time.sleep(0.01)
        assert len(restarted) == 1

    def test_refuses_another_site_and_what_needs_a_match(self, server):
        assert ask(server, "GET", "/current", headers={"Host": "evil.example:80"})[0] == 403
        assert ask(server, "POST", "/open", "{}", {"Origin": "http://evil.example"})[0] == 403
        assert ask(server, "POST", "/open", "{}", {"Content-Type": "text/plain"})[0] == 403
        assert ask(server, "POST", "/answer", "{}")[0] == 403
        assert ask(server, "POST", "/open", "{}", {"Content-Length": str(review_server.MAX_BODY + 1)})[0] == 413


class FakeReview:
    """A review that opens at once: the server's switching alone is tested."""

    def __init__(self, match, *_):
        self.match, self.lock, self.progress, self.closed, self.started = match, threading.Lock(), {}, False, False

    def start(self):
        self.started = True

    def close(self):
        self.closed = True

    def get(self, path, query):
        return review_server.reply({"match": self.match.name})

    def app_context(self):
        return {"open_match": self.match.name, "busy": lambda: False}


@pytest.fixture
def two(server, monkeypatch):
    """Two ready matches in the server's list, opened as FakeReviews; `gate` holds an opening until set."""
    gate = threading.Event()
    gate.set()

    def read(match, *args):
        gate.wait()
        if match.name == "broken":
            raise ValueError("no video")
        if match.name == "exits":
            raise SystemExit("unknown theme")
        return FakeReview(match)

    monkeypatch.setattr(review_server, "read_review", read)
    monkeypatch.setattr(review_server, "openable", lambda out, name: out / name)
    server.gate = gate
    return server


def opened(server, name):
    """Asks `server` to open `name`, then waits until it no longer opens."""
    status, _, body = ask(server, "POST", "/open", json.dumps({"name": name}))
    assert (status, json.loads(body)) == (200, {})
    for _ in range(200):
        if not server.opening:
            return
        time.sleep(0.01)
    raise AssertionError("still opening")


class TestSwitch:
    def test_opens_one_match_then_another_in_the_same_process(self, two):
        opened(two, "a")
        first = two.review
        assert first.started and json.loads(ask(two, "GET", "/current")[2]) == {"name": "a"}
        assert json.loads(ask(two, "GET", "/anything")[2]) == {"match": "a"}

        opened(two, "b")

        assert first.closed and two.review.match.name == "b" and two.review.started
        assert json.loads(ask(two, "GET", "/current")[2]) == {"name": "b"}

    def test_answers_busy_while_a_match_opens(self, two):
        two.gate.clear()
        assert ask(two, "POST", "/open", json.dumps({"name": "a"}))[0] == 200
        try:
            status, _, body = ask(two, "GET", "/current")
            assert (status, json.loads(body)) == (503, {"opening": "a"})
            assert ask(two, "GET", "/review.js")[0] == 503
            assert ask(two, "POST", "/answer", "{}")[0] == 503
            assert ask(two, "POST", "/open", json.dumps({"name": "b"}))[0] == 409
            assert not two.may_stop()
            status, _, body = ask(two, "POST", "/app/quit", "{}")
            assert (status, json.loads(body)) == (409, {"error": "busy"})
        finally:
            two.gate.set()

    def test_shows_the_list_when_a_match_fails_to_open(self, two):
        opened(two, "a")
        opened(two, "broken")

        assert two.review is None
        assert json.loads(ask(two, "GET", "/current")[2]) == {"name": None, "failed": "broken", "error": "no video"}
        opened(two, "exits")
        assert json.loads(ask(two, "GET", "/current")[2]) == {"name": None, "failed": "exits", "error": "unknown theme"}

    def test_a_rerun_stopped_part_way_is_put_back_first_but_while_the_update_runs(self, two, monkeypatch):
        found, running = [], [False, True]
        monkeypatch.setattr(review_server.learn, "put_back", lambda match: found.append(match.name))
        monkeypatch.setattr(review_server.jobs, "is_running", lambda outputs, job: running.pop(0))
        two.switch(two.out / "a")
        two.switch(two.out / "b")
        assert found == ["a"] and two.review.match.name == "b"

    def test_a_match_let_go_leaves_the_list_and_opens_again(self, two):
        opened(two, "a")
        first = two.review
        two.let_go()
        assert first.closed and json.loads(ask(two, "GET", "/current")[2]) == {"name": None}
        opened(two, "a")
        assert two.review.started and two.review is not first

    def test_starts_again_on_the_match_open_now(self, two, monkeypatch):
        assert "--with-window" not in two.arguments() and str(two.out / "a") not in two.arguments()
        opened(two, "a")
        monkeypatch.setattr(presence, "ON", True)

        args = two.arguments()

        assert args[0] == str(two.out / "a") and "--no-browser" in args and "--with-window" in args
        monkeypatch.setattr(presence, "APP", True)
        assert "--with-app" in two.arguments()


class TestMatchList:
    @staticmethod
    def folder(out, name, date, finished=True):
        (out / name).mkdir(parents=True)
        video, court = out / f"{name}.mp4", out / f"{name}.json"
        video.touch()
        court.touch()
        files.write_source(out / name, video, court)
        (out / name / "teams.json").write_text(json.dumps({"date": date, "teams": [{"name": "A", "colour": None}, {"name": "B", "colour": None}], "scores": ["25-20", None]}), encoding="utf-8")
        if finished:
            (out / name / "report.md").touch()

    def test_lists_the_matches_with_a_source_newest_first_and_which_are_finished(self, tmp_path):
        self.folder(tmp_path, "old", "2026-10-29")
        self.folder(tmp_path, "new", "2026-11-02", finished=False)
        (tmp_path / "bench").mkdir()

        listed = match_list(tmp_path)

        assert [(m["path"], m["ready"]) for m in listed] == [("new", False), ("old", True)]
        assert listed[0]["sets"] == 1 and listed[0]["rallies"] == 0

    def test_counts_the_rallies_checked_in_the_review(self, tmp_path):
        self.folder(tmp_path, "m", "2026-10-29")
        (tmp_path / "m" / "review").mkdir()
        page = {"name": "m", "rallies": [{"set": 1, "key": key} for key in (10, 20, 30)]}
        (tmp_path / "m" / "review" / "data.js").write_text(f"window.MATCH = {json.dumps(page)};", encoding="utf-8")
        # A rally unchecked since, and one the page has no more.
        log = [{"checked": [10, 20, 99]}, {"unchecked": [20]}]
        (tmp_path / "m" / files.ANSWERS).write_text(json.dumps({"log": log}), encoding="utf-8")

        assert match_list(tmp_path)[0]["checked"] == 1

    def test_says_whose_page_is_online_and_late(self, tmp_path, monkeypatch):
        for name in ("late", "current", "local"):
            self.folder(tmp_path, name, "2026-10-29")
        monkeypatch.setattr(review_server.matches, "online", lambda out: [(out / name, None, None, {}) for name in ("late", "current")])
        monkeypatch.setattr(review_server.hosted, "read_hosted", lambda match: {"behind": match.name == "late"})

        assert {m["path"]: m.get("online") for m in match_list(tmp_path)} == {"late": "late", "current": "current", "local": None}

    def test_a_match_whose_video_is_gone_is_not_ready(self, tmp_path):
        self.folder(tmp_path, "m", "2026-10-29")
        (tmp_path / "m.mp4").unlink()

        assert not match_list(tmp_path)[0]["ready"]

    @pytest.mark.parametrize("damaged", [files.SOURCE, "teams.json"])
    def test_a_match_with_a_damaged_file_says_so_and_leaves_the_others(self, tmp_path, damaged):
        self.folder(tmp_path, "2026-10-29-a-vs-b", "2026-10-29")
        self.folder(tmp_path, "2026-11-02-c-vs-d", "2026-11-02")
        (tmp_path / "2026-11-02-c-vs-d" / damaged).write_text("", encoding="utf-8")

        assert [(m["path"], m["ready"], m.get("missing")) for m in match_list(tmp_path)] == [("2026-11-02-c-vs-d", False, "damaged"), ("2026-10-29-a-vs-b", True, None)]
        assert openable(tmp_path, "2026-10-29-a-vs-b") == tmp_path / "2026-10-29-a-vs-b"

    def test_opens_only_a_finished_match_of_the_list(self, tmp_path):
        self.folder(tmp_path, "done", "2026-10-29")
        self.folder(tmp_path, "running", "2026-11-02", finished=False)

        assert openable(tmp_path, "done") == tmp_path / "done"
        for name in ("running", "nothing", "../done"):
            with pytest.raises(LookupError):
                openable(tmp_path, name)

    def test_a_build_made_while_the_app_runs_waits_for_its_restart(self, tmp_path, monkeypatch):
        build = tmp_path / "build"
        (build / "assets").mkdir(parents=True)
        (build / "matches.html").write_text("old", encoding="utf-8")
        (build / "app.js").write_text("old", encoding="utf-8")
        monkeypatch.setattr(matches, "TEMPLATE", build)
        assert list_page("/matches/", tmp_path, "none")[0] == b"old"

        (build / "matches.html").write_text("new", encoding="utf-8")
        (build / "app.js").write_text("new", encoding="utf-8")

        assert list_page("/matches/", tmp_path, "none")[0] == b"old"
        assert list_page("/matches/app.js", tmp_path, "none")[0] == b"old"

    def test_the_page_lists_them_for_the_review_and_serves_only_its_own_files(self, tmp_path):
        self.folder(tmp_path, "m", "2026-10-29")

        html, kind = list_page("/matches/", tmp_path, "none")

        assert b"matches.js" in html and kind.startswith("text/html")
        body, _ = list_page("/matches/matches.js", tmp_path, "none")
        assert b'"review": true' in body
        listed = json.loads(list_page("/matches/listed.json", tmp_path, "none")[0])
        assert [m["path"] for m in listed["matches"]] == ["m"] and "first" in listed
        assert list_page("/matches/../../secret", tmp_path, "none") is None
        assert list_page("/matches/nothing.js", tmp_path, "none") is None
        assert list_page("/matches/scene3d.js", tmp_path, "none") is None
        assert list_page("/matches/../secret/data.js", tmp_path, "none") is None
        assert list_page("/matches/m/data.js", tmp_path, "none") is None
        (tmp_path / "m" / "review").mkdir()
        (tmp_path / "m" / "review" / "data.js").write_text("window.MATCH = {};", encoding="utf-8")
        assert list_page("/matches/m/data.js", tmp_path, "none")[0] == b"window.MATCH = {};"
        assert list_page("/matches/other/data.js", tmp_path, "none") is None
        # Nothing outside its folders, absolute or encoded.
        (tmp_path.parent / "secret.js").write_text("no", encoding="utf-8")
        for path in (f"/matches/{tmp_path.parent}/secret.js", f"/matches//{tmp_path.parent}/secret.js", "/matches/%2E%2E/%2E%2E/secret.js", "/matches/..%5C..%5Csecret.js"):
            assert list_page(path, tmp_path, "none") is None
        assert list_page(f"/matches/{tmp_path / 'm'}/data.js", tmp_path, "none") is None

    def test_the_page_shows_without_waiting_for_its_matches(self, tmp_path, monkeypatch):
        self.folder(tmp_path, "m", "2026-10-29")
        monkeypatch.setattr("volleyball_stats.review_server.match_list", lambda out: pytest.fail("the page waits for them"))

        assert list_page("/matches/", tmp_path, "none")
        assert list_page("/matches/matches.js", tmp_path, "none")

    def test_its_files_never_go_missing_while_another_load_makes_its_folder_again(self, tmp_path):
        self.folder(tmp_path, "m", "2026-10-29")
        list_page("/matches/", tmp_path, "none")
        loading = threading.Thread(target=lambda: [list_page("/matches/", tmp_path, "none") for _ in range(15)])
        loading.start()
        read = []
        while loading.is_alive():
            read.append(list_page("/matches/matches.js", tmp_path, "none"))
        loading.join()

        assert read and None not in read

    def test_the_server_s_matches_come_apart_and_only_for_a_machine_keeping_its_matches_there(self, tmp_path, monkeypatch):
        out = tmp_path / "matches"
        self.folder(out, "m", "2026-10-29")
        reached = []
        monkeypatch.setattr("volleyball_stats.sync.listing", lambda outputs: reached.append(outputs) or {"m": {}, "2026-11-02-x": {}})

        list_page("/matches/", out, "none")
        assert json.loads(list_page("/matches/remote.json", out, "none")[0]) == []
        assert not reached
        (tmp_path / "server.json").write_text("{}", encoding="utf-8")
        found = json.loads(list_page("/matches/remote.json", out, "none")[0])

        assert [(m["path"], m["date"], m["remote"]) for m in found] == [("2026-11-02-x", "2026-11-02", True)]


class TestRange:
    def test_reads_byte_ranges_for_the_video_to_seek(self):
        assert range_of("bytes=0-99", 1000) == (0, 99)
        assert range_of("bytes=500-", 1000) == (500, 999)
        assert range_of("bytes=-100", 1000) == (900, 999)
        assert range_of("bytes=0-5000", 1000) == (0, 999)

    def test_has_no_range_without_a_header_or_past_the_end(self):
        assert range_of(None, 1000) is None
        assert range_of("bytes=2000-", 1000) is None

    def test_a_malformed_range_is_ignored(self):
        for header in ("bytes=abc-", "bytes=5-2", "bytes=-", "bytes=1-x", "bytes=-1e3"):
            assert range_of(header, 1000) is None


class TestWithReview:
    def test_loads_review_js_after_data_js_with_or_without_its_hash(self):
        for src in ("data.js", "data.js?v=1b236973b3"):
            html = f'<script defer src="{src}"></script><script defer src="./assets/index.js"></script>'

            assert with_review(html) == f'<script defer src="{src}"></script><script defer src="review.js"></script><script defer src="./assets/index.js"></script>'


class TestTeamRename:
    @staticmethod
    def review(tmp_path, monkeypatch, code):
        import subprocess as sp

        from volleyball_stats import review_server as rs

        r = rs.Review.__new__(rs.Review)
        r.match, r.progress, r.roster = tmp_path / "old", None, tmp_path / "roster.json"
        r.stopped, r.later, r.wake = threading.Event(), threading.Event(), threading.Event()
        r.side = [threading.Thread(target=r.stopped.wait, daemon=True)]
        r.side[0].start()
        opened = []
        r.opens = lambda name: lambda: opened.append(name)
        seen = []
        monkeypatch.setattr(rs, "set_team", lambda *_: None)
        monkeypatch.setattr(rs.rename, "target_name", lambda _: "new")
        monkeypatch.setattr(rs.jobs, "state", lambda _: [])
        monkeypatch.setattr(rs.subprocess, "run", lambda cmd, **_: seen.append(r.side[0].is_alive()) or sp.CompletedProcess(cmd, code, "", "in use"))
        return r, seen, opened

    def test_the_work_beside_the_requests_ends_before_its_files_move(self, tmp_path, monkeypatch):
        r, seen, opened = self.review(tmp_path, monkeypatch, 0)
        got = r.post_team(None, {"team": 1, "name": "B"})
        got.then()
        assert seen == [False] and json.loads(got.body) == {"renamed": "new"} and opened == ["new"]

    def test_a_rename_that_fails_opens_the_match_again_under_its_name(self, tmp_path, monkeypatch):
        r, seen, opened = self.review(tmp_path, monkeypatch, 1)
        got = r.post_team(None, {"team": 1, "name": "B"})
        got.then()
        assert got.status == 400 and json.loads(got.body) == {"error": "in use"} and opened == ["old"]


def test_corrections_sent_from_a_state_another_window_changed_are_refused(tmp_path):
    from types import SimpleNamespace

    from volleyball_stats.review_answers import seen_as
    from volleyball_stats.review_server import Edit, Review

    fingerprint = lambda log: seen_as(tmp_path, log)  # noqa: E731

    class Past(Exception):
        """The save went on past the check."""

    def page_index():
        raise Past

    log = [{"id": "edit:1", "choice": "report", "changes": {"touches": [1]}, "applied": False}]
    me = SimpleNamespace(match=tmp_path, questions=SimpleNamespace(build=lambda asked: ({}, {}), table=[], page_index=page_index), shown=set())
    sent = {"id": "edit:2", "choice": "report", "changes": {}}

    refused = Review.post_answer(me, Edit("/answer", list(log), list(log)), {**sent, "seen": fingerprint([])})
    assert refused.status == 409 and json.loads(refused.body) == {"error": "stale"}
    # What a restart adds, or another window answers or names, is not replaced by the save.
    restarted = [{"id": "lock", "choice": "locked", "applied": True}, {"id": "touch:5", "choice": "none", "applied": False}, *log]
    for body, now in (({**sent, "seen": fingerprint(log)}, log), ({**sent, "seen": fingerprint(log)}, restarted), (sent, log)):
        with pytest.raises(Past):
            Review.post_answer(me, Edit("/answer", list(now), list(now)), body)
    # Analysed again since: the corrections name its rallies and touches of before.
    before = fingerprint(log)
    (tmp_path / "rallies.csv").write_text("start_frame,end_frame\n60,250\n", encoding="utf-8")
    refused = Review.post_answer(me, Edit("/answer", list(log), list(log)), {**sent, "seen": before})
    assert refused.status == 409 and json.loads(refused.body) == {"error": "stale"}


def test_a_match_analysed_again_whose_page_failed_is_read_from_its_new_rallies(tmp_path, monkeypatch):
    import threading
    from types import SimpleNamespace

    from volleyball_stats import review_server
    from volleyball_stats.review_server import Review

    done = []
    (tmp_path / "rallies.csv").write_text("start_frame,end_frame\n1,2\n", encoding="utf-8")
    me = SimpleNamespace(
        match=tmp_path, video=None, court=None, theme="", site=tmp_path / "review", progress={}, updating=lambda: False, lock=threading.Lock(), questions=SimpleNamespace(load=lambda: done.append("read")),
        history=[], shown=set(), answers=tmp_path / "answers.json", stale_photos=tmp_path / "stale", page_changed=lambda: None, generation=0,
    )
    me.page_mark = lambda: Review.page_mark(me)
    me.page_seen = me.page_mark()
    monkeypatch.setattr(review_server.web, "review_page", lambda *_: done.append("page"))
    Review.follow(me)
    assert not done
    (tmp_path / "rallies.csv").unlink()
    Review.follow(me)
    assert done == ["page", "read"]
    Review.follow(me)
    assert done == ["page", "read"]


def test_an_unknown_change_or_putting_online_a_match_never_hosted_fails_and_saves_nothing(tmp_path):
    from types import SimpleNamespace

    from volleyball_stats.review_server import Edit, Review

    me = SimpleNamespace(posts={}, edits={"/host": None}, match=tmp_path, video=None)
    assert Review.post(me, "/nothing", {}).status == 404
    for change in (Review.post_host, Review.post_host_all, Review.post_reports):
        refused = change(me, Edit("/host", [], []), {"video": False})
        assert refused.status == 409 and json.loads(refused.body) == {"error": "this match has no hosting"}


def test_the_review_puts_nothing_online_beside_the_site_tab_s_upload_nor_changes_under_the_app_s_update(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from volleyball_stats.review_server import Edit, Review

    (tmp_path / matches.PUBLISH).write_text("{}", encoding="utf-8")
    me = SimpleNamespace(posts={}, edits={"/host": None}, match=tmp_path, video=None)
    for running in (app.HOSTING, app.PULL):
        monkeypatch.setattr(review_server.jobs, "is_running", lambda outputs, job, running=running: job == running)
        for change in (Review.post_host, Review.post_host_all):
            refused = change(me, Edit("/host", [], []), {"video": False})
            assert refused.status == 409 and json.loads(refused.body) == {"error": "running"}
    app.UPDATING.set()
    try:
        for path in ("/apply", "/host"):
            refused = Review.post(me, path, {})
            assert refused.status == 409 and json.loads(refused.body) == {"error": "busy"}
    finally:
        app.UPDATING.clear()


def test_the_code_s_remote_is_fetched_once_a_minute_whatever_the_pages_asking(monkeypatch):
    from volleyball_stats import git_check

    fetched = []
    monkeypatch.setattr(git_check, "behind", lambda root: fetched.append(root) or {"behind": len(fetched)})
    monkeypatch.setattr(review_server, "known_behind", [float("-inf"), None])
    now = [1000.0]
    monkeypatch.setattr(review_server.time, "monotonic", lambda: now[0])

    assert [review_server.behind_now() for _ in range(3)] == [{"behind": 1}] * 3
    now[0] += review_server.BEHIND_S
    assert review_server.behind_now() == {"behind": 2}


def test_a_page_gone_before_its_answer_still_restarts_the_server_and_a_failed_restart_frees_the_review(monkeypatch):
    from types import SimpleNamespace

    done = []

    def gone(found):
        raise BrokenPipeError

    with pytest.raises(BrokenPipeError):
        review_server.Handler.answer(SimpleNamespace(send=gone), lambda: review_server.Reply(b"", "text/plain", 200, lambda: done.append(1)))
    assert done == [1]

    lock = threading.Lock()
    monkeypatch.setattr(app.procs, "WINDOWS", False)
    monkeypatch.setattr(app, "restart_command", lambda args: ["/nowhere/python"])
    monkeypatch.setattr(app.time, "sleep", lambda s: None)
    started = []
    monkeypatch.setattr(app.threading, "Thread", lambda target, daemon: SimpleNamespace(start=lambda: started.append(target)))
    app.restart_after([], lock)
    started[0]()
    assert not lock.locked()


def test_an_apply_gives_the_names_proposed_its_page_showed_but_on_a_card_named_since(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from volleyball_stats import review_server
    from volleyball_stats.review_server import Review

    monkeypatch.setattr(review_server.identity, "read_names", lambda match: [])
    monkeypatch.setattr(review_server.identity, "named", lambda table, entries: {(2, 8): {"name": "Alexandre"}})
    given = []
    me = SimpleNamespace(match=tmp_path, questions=SimpleNamespace(table=[]), give_name=given.append)
    Review.give_proposed(me, [
        {"team": 2, "identity": 1, "name": "Sylvain", "jersey": 30},
        {"team": 2, "identity": 8, "name": "Maeva", "jersey": 10},
        {"team": 2, "identity": 5, "name": " ", "jersey": None},
    ])
    assert given == [{"team": 2, "identity": 1, "name": "Sylvain", "jersey": 30}]
    assert [json.loads(line)["card"] for line in (tmp_path / "review_time.jsonl").read_text().splitlines()] == ["2:1"]


class TestFilmRuns:
    @staticmethod
    def review(tmp_path, monkeypatch):
        """A review's runs alone, their films faked (`build`, given what `film.build` takes)."""
        from contextlib import nullcontext

        r = review_server.Review.__new__(review_server.Review)
        r.match, r.video, r.court = tmp_path, tmp_path / "v.mp4", tmp_path / "c.json"
        r.progress, r.failure, r.took, r.at_start, r.acting = {}, {}, {}, {"data": None, "action": None}, None
        r.stopping, r.films_error = threading.Event(), None
        r.review_data = lambda: {}
        monkeypatch.setattr(review_server.awake, "held", nullcontext)
        return r

    def test_a_film_that_fails_is_said_on_the_page_and_the_run_goes_on(self, tmp_path, monkeypatch):
        r, asked, done = self.review(tmp_path, monkeypatch), [], []

        def build(*args):
            asked.append(args[4:])
            raise RuntimeError("ffmpeg: no such encoder")

        monkeypatch.setattr(review_server.film, "build", build)

        r.run_steps([("film", lambda: r.filming("players", "en", ["Ana"])), ("page", lambda: done.append("page"))])

        assert asked == [(["Ana"], "players", r.shared, r.stopping, "en")]
        assert (done, r.films_error, r.failure, r.progress) == (["page"], "ffmpeg: no such encoder", {}, {})

    def test_stopped_the_films_made_are_kept_and_an_upload_ends_there(self, tmp_path, monkeypatch):
        r, done, seen = self.review(tmp_path, monkeypatch), [], []

        def build(*args):
            seen.append(json.loads(r.get_progress({}).body)["stops"])
            r.post_stop({})

        monkeypatch.setattr(review_server.film, "build", build)

        r.run_steps([("films", lambda: r.filming("players", "fr")), ("page", lambda: done.append("page"))])
        assert (done, seen, r.films_error, "films" in r.took, "page" in r.took) == (["page"], [True], None, False, True)

        r.run_steps([("films", lambda: r.filming("players", "fr", ends=True)), ("hosting", lambda: done.append("hosting"))])
        assert (done, r.failure, r.progress, "films" in r.took) == (["page"], {}, {}, False)

    def test_only_a_step_making_films_stops(self, tmp_path, monkeypatch):
        r, seen = self.review(tmp_path, monkeypatch), []

        def apply():
            seen.append(json.loads(r.get_progress({}).body)["stops"])
            r.post_stop({})
            seen.append(r.stopping.is_set())

        r.run_steps([("pipeline", apply)])
        r.post_stop({})

        assert seen == [False, False] and not r.stopping.is_set() and "pipeline" in r.took


def test_undoing_after_the_match_s_end_moved_keeps_the_pins_on_pieces_shown(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from volleyball_stats import identity, review_server as rs
    from volleyball_stats.review_server import Edit, Review

    past, kept = {"track": 3, "frame": 900}, {"track": 3, "frame": 100}
    merge = {"id": "merge:1:2:5", "choice": "same", "same": [[past, {"track": 4, "frame": 50}]]}
    monkeypatch.setattr(rs, "set_end", lambda match, time: None)
    monkeypatch.setattr(rs, "match_end", lambda match: 16.0)
    monkeypatch.setattr(identity, "read_names", lambda match: [])
    pieces = {900: (3, 800, 1000), 100: (3, 0, 200), 50: (4, 0, 200)}
    questions = SimpleNamespace(fps=50.0, past_end=lambda until: {(3, 800, 1000): kept}, segment_of=lambda ref: pieces[ref["frame"]])
    me = SimpleNamespace(match=tmp_path, questions=questions, answers=tmp_path / "answers.json", history=[{"log": [merge], "names": [1], "applied": False}], waiting=lambda log: {})
    e = Edit("/end", [merge], [merge])

    Review.post_end(me, e, {"time": 16.0})

    assert e.log[0]["same"][0][0] == kept and me.history[0]["log"][0]["same"][0][0] == kept and me.history[0]["names"] is None


def test_the_answers_naming_a_card_follow_its_new_name(tmp_path):
    from types import SimpleNamespace

    from volleyball_stats import identity
    from volleyball_stats.review import APPLIED
    from volleyball_stats.review_answers import write_names
    from volleyball_stats.review_server import Edit, Review

    table = [(1, 0, 100, 1, 3), (2, 0, 100, 1, 4), (3, 0, 100, 2, 3)]
    said = lambda name, number=3, team=1: {"id": f"touch:{number}", "touch": [{"frame": 10 * number, "team": team, "identity": number, "name": name}], "applied": True}  # noqa: E731
    cards = lambda *names: write_names(tmp_path, [{"ref": {"track": k, "frame": 5}, "name": n, "jersey": None} for k, n in enumerate(names, 1)])  # noqa: E731
    me = SimpleNamespace(match=tmp_path, questions=SimpleNamespace(table=table), answers=tmp_path / "answers.json", history=[{"log": [said("Julie")]}])
    (tmp_path / APPLIED).write_text(json.dumps({"answers": {"touch": said("Julie")["touch"]}}), encoding="utf-8")
    names_in = lambda log: [e["touch"][0]["name"] for e in log]  # noqa: E731

    # The other team's namesake keeps theirs.
    e = Edit("/name", [said("Julie"), said("Julie", team=2)], [])
    cards("Julia", "Léa", "Julie")
    Review.follow_name(me, e, 1, 3, "Julie")
    assert names_in(e.log) == ["Julia", "Julie"] and names_in(me.history[0]["log"]) == ["Julia"]
    assert json.loads((tmp_path / APPLIED).read_text(encoding="utf-8"))["answers"]["touch"][0]["name"] == "Julia"
    # Two names swapped: each card's answers go with it.
    e = Edit("/name", [said("Léa", 3), said("Léa", 4)], [])
    cards("Léa", "Julia")
    Review.follow_name(me, e, 1, 4, "Léa")
    assert names_in(e.log) == ["Léa", "Julia"]
    assert identity.named(table, identity.read_names(tmp_path))[1, 4]["name"] == "Julia"


def test_an_undo_after_a_player_is_renamed_in_the_teams_keeps_the_new_name(tmp_path):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from volleyball_stats import identity
    from volleyball_stats.review_answers import write_names
    from volleyball_stats.review_server import Review

    name = lambda said: write_names(tmp_path, [{"ref": {"track": 1, "frame": 5}, "name": said, "jersey": None}])  # noqa: E731
    before = {"id": "touch:3", "touch": [{"frame": 30, "team": team, "identity": 3, "name": "Julie"} for team in (1, 2)]}
    me = SimpleNamespace(match=tmp_path, questions=SimpleNamespace(table=[(1, 0, 100, 1, 3)]), history=[{"log": [before], "names": [1]}], updating=lambda: False, free=nullcontext, page_changed=lambda: None)
    me.page_mark = lambda: identity.read_names(tmp_path)
    name("Julie")

    with Review.naming(me):
        name("Julia")

    # The other team's namesake keeps theirs.
    assert me.history[0]["names"] is None and [t["name"] for t in me.history[0]["log"][0]["touch"]] == ["Julia", "Julie"]


def test_a_name_of_the_other_team_moves_the_card_there(tmp_path):
    from types import SimpleNamespace

    from volleyball_stats.review_server import Edit, Review, reply

    entry = {"id": "team:1:5", "team": [{"track": 3, "frame": 10, "team": 2}], "applied": False}
    me = SimpleNamespace(match=tmp_path, give_name=lambda body: None, follow_name=lambda *card: None, questions=SimpleNamespace(table=[], to_other_team=lambda team, number: entry), history=[], answers=tmp_path / "answers.json", waiting=lambda log: {"answered": len(log)})
    saved = Review.post_name(me, Edit("/name", [], []), {"team": 1, "identity": 5, "name": "Someone", "moved": True})
    assert saved.status == reply({}).status and json.loads(saved.body) == {"answered": 1}
    assert me.history == [{"log": [], "names": None, "applied": False}]
