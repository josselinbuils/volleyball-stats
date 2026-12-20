import json
import shutil
import subprocess
from pathlib import Path

import pytest

from volleyball_stats.feedback import read


class TestRead:
    def test_reads_the_reports_and_skips_what_is_not_one(self, tmp_path):
        report = {"match": "first_match", "time": 61.5, "rally": 3, "kind": "player", "comment": "C'est Jade"}
        lines = [json.dumps({"received": "2026-10-31T15:00:00+00:00", "report": json.dumps(report)}), "not json", json.dumps({"received": "x", "report": "{cut"})]
        (tmp_path / "feedback.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

        assert read(tmp_path / "feedback.log") == [{**report, "received": "2026-10-31T15:00:00+00:00"}]

    def test_a_flag_s_details_sent_later_complete_it(self, tmp_path):
        flag = {"id": "a1", "match": "m", "time": 61.5, "kind": "flag", "comment": ""}
        details = {**flag, "kind": "player", "comment": "C'est Jade"}
        other = {"id": "b2", "match": "m", "time": 90.0, "kind": "flag", "comment": ""}
        lines = [json.dumps({"received": f"t{k}", "report": json.dumps(r)}) for k, r in enumerate((flag, other, details))]
        (tmp_path / "feedback.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

        assert read(tmp_path / "feedback.log") == [{**details, "received": "t0"}, {**other, "received": "t1"}]

    def test_a_crafted_report_is_skipped_or_cut_to_its_known_fields_and_the_review_reads_the_rest(self, tmp_path):
        from volleyball_stats import review_questions

        good = {"id": "a1", "match": "m", "time": 12.0, "real": 30.5, "rally": 0, "clip": None, "kind": "flag", "shown": "x", "comment": ""}
        crafted = [
            {"id": []},
            {"match": "m", "time": "abc"},
            {"match": "m", "time": [1]},
            {"match": "m", "time": 1e400},
            {"match": "m", "time": 5.0, "id": {"x": 1}, "clip": "x", "rally": "2", "comment": 3, "extra": "dropped"},
        ]
        lines = [json.dumps({"received": "t", "report": json.dumps(r)}) for r in (*crafted, good)]
        (tmp_path / "feedback").mkdir()
        (tmp_path / "feedback" / "feedback.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

        assert read(tmp_path / "feedback" / "feedback.log") == [
            {"match": "m", "received": "t"},
            {"match": "m", "received": "t"},
            {"match": "m", "received": "t"},
            {"match": "m", "time": 5.0, "comment": None, "rally": None, "clip": None, "received": "t"},
            {**good, "received": "t"},
        ]
        match = tmp_path / "matches" / "m"
        match.mkdir(parents=True)
        found = review_questions.reports(match)
        assert [r.get("time") for r in found] == [None, 5.0, 12.0]
        page = {"rallies": [{"start": 4.0, "end": 14.0, "set": 1, "winner": 1}], "contacts": [], "people": {}}
        for r in found:
            json.dumps(review_questions.report_question(r, page, 50.0), allow_nan=False)

    def test_bytes_no_text_holds_a_number_too_long_and_a_comments_own_separators_stop_nothing(self, tmp_path):
        good = {"id": "a1", "match": "m", "time": 12.0, "comment": "one\u2028two"}
        line = lambda report: json.dumps({"received": "t", "report": report}, ensure_ascii=False).encode()  # noqa: E731
        lines = [b"\xff\xfe", line('{"match": "m", "time": 1' + "0" * 400 + "}"), line(json.dumps(good, ensure_ascii=False))]
        (tmp_path / "feedback.log").write_bytes(b"\n".join(lines) + b"\n")

        assert read(tmp_path / "feedback.log") == [{**good, "received": "t"}]


class TestFetch:
    def test_keeps_a_dated_copy_then_empties_the_online_log(self, tmp_path, monkeypatch):
        from volleyball_stats import feedback

        calls = []

        def run(cmd, **_):
            calls.append(cmd)
            if cmd[0] == "scp":
                Path(cmd[-1]).write_text('{"report": "{}"}\n', encoding="utf-8")

        monkeypatch.setattr(feedback.subprocess, "run", run)
        got = feedback.fetch(tmp_path, "root@host:/srv/vbs/site/", "~/key")

        assert got is not None and got.parent == tmp_path and got.name.startswith("feedback-")
        assert calls[0][-2] == "root@host:/srv/vbs/feedback/feedback.log"
        log = "/srv/vbs/feedback/feedback.log"
        assert calls[1][-2:] == ["root@host", f"tail -c +18 {log} > {log}.rest && cat {log}.rest > {log}; rm -f {log}.rest"]

    def test_two_hostings_fetched_in_the_same_second_keep_both_logs(self, tmp_path, monkeypatch):
        from volleyball_stats import feedback

        def run(cmd, **_):
            if cmd[0] == "scp":
                Path(cmd[-1]).write_text(f'{{"report": "{cmd[-2]}"}}\n', encoding="utf-8")

        monkeypatch.setattr(feedback.subprocess, "run", run)
        monkeypatch.setattr(feedback.time, "strftime", lambda _: "20261129-120000")
        first = feedback.fetch(tmp_path, "root@one:/srv/vbs/site/", "~/key")
        second = feedback.fetch(tmp_path, "root@two:/srv/vbs/site/", "~/key")

        assert first != second and "one" in first.read_text(encoding="utf-8") and "two" in second.read_text(encoding="utf-8")

    def test_an_empty_log_leaves_nothing(self, tmp_path, monkeypatch):
        from volleyball_stats import feedback

        calls = []

        def run(cmd, **_):
            calls.append(cmd)
            if cmd[0] == "scp":
                Path(cmd[-1]).write_text("", encoding="utf-8")

        monkeypatch.setattr(feedback.subprocess, "run", run)

        assert feedback.fetch(tmp_path, "root@host:/srv/vbs/site/", "~/key") is None
        assert len(calls) == 1 and not list(tmp_path.iterdir())


class TestFetchAll:
    def test_counts_each_match_s_new_reports_once_by_its_name_now(self, tmp_path, monkeypatch):
        from volleyball_stats import feedback

        for name, publish in (("new_name", {"upload": "root@h:/srv/site/", "key": "k"}), ("other", {"upload": "root@h:/srv/site/", "key": "k"}), ("local", None)):
            (tmp_path / "matches" / name).mkdir(parents=True)
            if publish:
                (tmp_path / "matches" / name / "publish.json").write_text(json.dumps(publish), encoding="utf-8")
        (tmp_path / "matches" / "new_name" / "source.json").write_text(json.dumps({"aliases": ["old_name"]}), encoding="utf-8")
        fetched = []

        def fetch(folder, upload, key):
            fetched.append((upload, key))
            log = folder / f"feedback-{len(fetched)}.log"
            folder.mkdir(parents=True, exist_ok=True)
            reports = [{"id": "a", "match": "old_name"}, {"id": "b", "match": "other"}, {"id": "c", "match": "gone"}]
            log.write_text("".join(json.dumps({"received": "t", "report": json.dumps(r)}) + "\n" for r in reports), encoding="utf-8")
            return log

        monkeypatch.setattr(feedback, "fetch", fetch)

        assert feedback.fetch_all(tmp_path) == {"new_name": 1, "other": 1}
        # One hosting, fetched once; the same reports again are not new.
        assert fetched == [("root@h:/srv/site/", "k")]
        assert feedback.fetch_all(tmp_path) == {}
        assert feedback.last_fetch(tmp_path) > 0

    def test_fetches_nothing_without_a_hosting(self, tmp_path, monkeypatch):
        from volleyball_stats import feedback

        (tmp_path / "matches" / "m").mkdir(parents=True)
        monkeypatch.setattr(feedback, "fetch", lambda *_: (_ for _ in ()).throw(AssertionError("fetched")))

        assert feedback.fetch_all(tmp_path) == {}
        assert not (tmp_path / "feedback").exists()


@pytest.mark.skipif(not shutil.which("sh") or not shutil.which("tail"), reason="the hosting's shell")
def test_a_report_sent_while_a_fetch_copies_the_log_stays_online(tmp_path, monkeypatch):
    from volleyball_stats import feedback

    online = tmp_path / "feedback" / "feedback.log"
    online.parent.mkdir()
    online.write_text("copied\n", encoding="utf-8")

    real = subprocess.run

    def run(cmd, **_):
        if cmd[0] == "scp":
            Path(cmd[-1]).write_bytes(online.read_bytes())
            # Sent between the copy and the emptying.
            with open(online, "a", encoding="utf-8") as f:
                f.write("later\n")
        else:
            real(["sh", "-c", cmd[-1]], check=True)

    monkeypatch.setattr(feedback.subprocess, "run", run)
    got = feedback.fetch(tmp_path / "here", f"root@host:{tmp_path}/site/", "~/key")
    monkeypatch.undo()

    assert got.read_text(encoding="utf-8") == "copied\n" and online.read_text(encoding="utf-8") == "later\n"


def test_a_bad_time_of_the_last_fetch_never_stops_the_watch(tmp_path, monkeypatch):
    from volleyball_stats import feedback

    (tmp_path / "feedback").mkdir()
    (tmp_path / "feedback" / feedback.FETCHED).write_text(json.dumps({"at": "yesterday"}), encoding="utf-8")
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        raise KeyboardInterrupt

    monkeypatch.setattr(feedback.time, "sleep", sleep)
    with pytest.raises(KeyboardInterrupt):
        feedback.watch(tmp_path)
    assert waits == [0.0]


def test_the_reports_left_are_those_no_answer_handled(tmp_path):
    from volleyball_stats import files, review_questions

    match = tmp_path / "matches" / "m"
    match.mkdir(parents=True)
    (tmp_path / "feedback").mkdir()
    reports = [{"id": "a", "match": "m", "time": 1.0}, {"id": "b", "match": "m", "time": 2.0}, {"id": "c", "match": "other", "time": 3.0}]
    (tmp_path / "feedback" / "feedback-1.log").write_text("".join(json.dumps({"received": "t", "report": json.dumps(r)}) + "\n" for r in reports), encoding="utf-8")
    keys = review_questions.reports_left(match)

    assert len(keys) == 2
    (match / files.ANSWERS).write_text(json.dumps({"log": [{"id": f"report:{keys[0]}", "choice": "report"}]}), encoding="utf-8")
    assert review_questions.reports_left(match) == keys[1:]
