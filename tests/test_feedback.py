import json
from pathlib import Path

from volleyball_stats.feedback import read


class TestRead:
    def test_reads_the_reports_and_skips_what_is_not_one(self, tmp_path):
        report = {"match": "first_match", "time": 61.5, "rally": 3, "kind": "player", "comment": "C'est Maeva"}
        lines = [json.dumps({"received": "2026-10-31T15:00:00+00:00", "report": json.dumps(report)}), "not json", json.dumps({"received": "x", "report": "{cut"})]
        (tmp_path / "feedback.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

        assert read(tmp_path / "feedback.log") == [{**report, "received": "2026-10-31T15:00:00+00:00"}]

    def test_a_flag_s_details_sent_later_complete_it(self, tmp_path):
        flag = {"id": "a1", "match": "m", "time": 61.5, "kind": "flag", "comment": ""}
        details = {**flag, "kind": "player", "comment": "C'est Maeva"}
        other = {"id": "b2", "match": "m", "time": 90.0, "kind": "flag", "comment": ""}
        lines = [json.dumps({"received": f"t{k}", "report": json.dumps(r)}) for k, r in enumerate((flag, other, details))]
        (tmp_path / "feedback.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

        assert read(tmp_path / "feedback.log") == [{**details, "received": "t0"}, {**other, "received": "t1"}]

    def test_a_crafted_report_is_skipped_or_cut_to_its_known_fields_and_the_review_reads_the_rest(self, tmp_path):
        from volleyball_stats import review_questions

        good = {"id": "a1", "match": "m", "time": 12.0, "rally": 0, "clip": None, "kind": "flag", "shown": "x", "comment": ""}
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
        assert calls[1][-2:] == ["root@host", ": > /srv/vbs/feedback/feedback.log"]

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
        feedback.seen(tmp_path, "other")
        assert feedback.news(tmp_path)["matches"] == {"new_name": ["a"]}

    def test_fetches_nothing_without_a_hosting(self, tmp_path, monkeypatch):
        from volleyball_stats import feedback

        (tmp_path / "matches" / "m").mkdir(parents=True)
        monkeypatch.setattr(feedback, "fetch", lambda *_: (_ for _ in ()).throw(AssertionError("fetched")))

        assert feedback.fetch_all(tmp_path) == {}
        assert not (tmp_path / "feedback").exists()
