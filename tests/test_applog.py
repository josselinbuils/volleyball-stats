import io
import json
import re
import sys

from volleyball_stats import app, applog


def test_output_kept_and_served(tmp_path, monkeypatch):
    log = tmp_path / "app.log"
    log.write_text("x" * 50 + "\n" + "old\n", encoding="utf-8")
    monkeypatch.setattr(applog, "MAX_BYTES", 20)
    monkeypatch.setattr(applog, "KEEP_BYTES", 10)
    shown = io.StringIO()
    monkeypatch.setattr(sys, "stdout", shown)
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    applog.start(log)
    monkeypatch.setattr(applog, "MAX_BYTES", 2000)
    print("Traceback: boom")
    applog.start(log)  # once only
    assert shown.getvalue() == "Traceback: boom\n"
    text = log.read_text(encoding="utf-8")
    # Trimmed to its last whole lines, then appended to, each line stamped with its time.
    assert text.startswith("old\n") and re.search(r"\n\d\d:\d\d:\d\d Traceback: boom\n$", text) and text.count("---") == 2
    monkeypatch.setattr(app, "LOG", log)
    assert "boom" in json.loads(app.handle("GET", "/app/log", "", {}, list)[0])["text"]


def test_no_terminal(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    applog.start(tmp_path / "app.log")
    print("still kept", file=sys.stderr)
    assert "still kept" in (tmp_path / "app.log").read_text(encoding="utf-8")


def test_stamped_by_line_and_trimmed_as_it_writes(tmp_path, monkeypatch):
    log = tmp_path / "app.log"
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    applog.start(log)
    print("one", end="", file=sys.stderr)
    print(" two\nthree", file=sys.stderr)
    lines = log.read_text(encoding="utf-8").splitlines()[-2:]
    assert [re.sub(r"^\d\d:\d\d:\d\d ", "", line) for line in lines] == ["one two", "three"] and all(re.match(r"\d\d:\d\d:\d\d ", line) for line in lines)
    monkeypatch.setattr(applog, "MAX_BYTES", 200)
    monkeypatch.setattr(applog, "KEEP_BYTES", 100)
    for k in range(50):
        print(f"line {k}", file=sys.stderr)
    text = log.read_text(encoding="utf-8")
    assert len(text) <= 200 and text.rstrip().endswith("line 49") and re.match(r"\d\d:\d\d:\d\d line", text)
