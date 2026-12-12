import io
import json
import os
import zipfile

import pytest

from volleyball_stats import updates

SHA_A, SHA_B = "a" * 40, "b" * 40


def archive(path, sha, files):
    with zipfile.ZipFile(path, "w") as z:
        z.comment = sha.encode()
        for name, text in files.items():
            z.writestr(f"volleyball-stats-main/{name}", text)
    return path


def test_install_writes_the_code_then_an_update_removes_what_went(tmp_path):
    root = tmp_path / "app"
    first = archive(tmp_path / "1.zip", SHA_A, {"pyproject.toml": "a", "src/old.py": "x", "src/kept.py": "1"})
    assert updates.install(root, first) == SHA_A
    (root / "outputs").mkdir()
    (root / "outputs/match.json").write_text("mine", encoding="utf-8")

    second = archive(tmp_path / "2.zip", SHA_B, {"pyproject.toml": "b", "src/kept.py": "2", "src/new/one.py": "n"})
    assert updates.install(root, second) == SHA_B

    assert not (root / "src/old.py").exists()
    assert (root / "src/kept.py").read_text(encoding="utf-8") == "2"
    assert (root / "src/new/one.py").exists()
    assert (root / "outputs/match.json").read_text(encoding="utf-8") == "mine"
    assert updates.commit(root) == SHA_B
    assert json.loads((root / updates.INSTALLED).read_text(encoding="utf-8"))["files"] == ["pyproject.toml", "src/kept.py", "src/new/one.py"]
    assert not list(root.glob(".update-*"))


def test_an_update_leaves_a_file_the_same_as_it_was(tmp_path):
    root = tmp_path / "app"
    updates.install(root, archive(tmp_path / "1.zip", SHA_A, {"pyproject.toml": "a", "src/same.py": "s", "src/changed.py": "1"}))
    for name in ("same.py", "changed.py"):
        os.utime(root / "src" / name, (1000, 1000))

    updates.install(root, archive(tmp_path / "2.zip", SHA_B, {"pyproject.toml": "a", "src/same.py": "s", "src/changed.py": "2"}))

    assert (root / "src/same.py").stat().st_mtime == 1000 and (root / "src/changed.py").stat().st_mtime != 1000
    assert (root / "src/changed.py").read_text(encoding="utf-8") == "2"


def test_install_refuses_a_git_checkout_and_a_file_out_of_place(tmp_path):
    (tmp_path / "git/.git").mkdir(parents=True)
    with pytest.raises(RuntimeError):
        updates.install(tmp_path / "git", archive(tmp_path / "1.zip", SHA_A, {"a": "1"}))
    with zipfile.ZipFile(tmp_path / "bad.zip", "w") as z:
        z.comment = SHA_A.encode()
        z.writestr("volleyball-stats-main/a", "1")
        z.writestr("volleyball-stats-main/../../evil", "1")
    with pytest.raises(RuntimeError):
        updates.install(tmp_path / "app", tmp_path / "bad.zip")
    assert not (tmp_path / "evil").exists()


def test_the_feed_s_commits_come_with_their_whole_subject(monkeypatch):
    entry = "<entry><id>tag:github.com,2008:Grit::Commit/{sha}</id><title>\n  cut sho…\n</title><content type=\"html\">\n  &lt;pre style=&#39;w:81ex&#39;&gt;{message}&lt;/pre&gt;\n</content></entry>"
    text = "<feed><title>Recent</title>" + entry.format(sha=SHA_B, message="fix: a tab&amp;#39;s own address\n\nIts body.") + entry.format(sha=SHA_A, message="feat: first") + "</feed>"
    monkeypatch.setattr(updates, "_feed", None)
    monkeypatch.setattr(updates, "get", lambda url, timeout: io.BytesIO(text.encode()))

    assert updates.subjects() == {SHA_B: "fix: a tab's own address", SHA_A: "feat: first"}
    assert updates.feed() == [SHA_B, SHA_A]


def test_behind_and_newer_by_the_feed(monkeypatch, tmp_path):
    commits = {"c" * 40: "feat: third", SHA_B: "fix: second", SHA_A: "feat: first"}
    monkeypatch.setattr(updates, "subjects", lambda: commits)
    (tmp_path / updates.INSTALLED).write_text(json.dumps({"commit": SHA_A, "files": []}), encoding="utf-8")
    assert updates.behind(tmp_path)["behind"] == 2 and updates.behind(tmp_path)["changes"] == ["feat: third", "fix: second"]
    (tmp_path / updates.INSTALLED).write_text(json.dumps({"commit": "d" * 40, "files": []}), encoding="utf-8")
    assert updates.behind(tmp_path)["behind"] == 3
    (tmp_path / updates.INSTALLED).write_text(json.dumps({"commit": "c" * 40, "files": []}), encoding="utf-8")
    assert updates.behind(tmp_path) is None

    assert updates.newer(SHA_B, SHA_A) and not updates.newer(SHA_A, SHA_B)
    assert updates.newer(SHA_B, "d" * 40) and not updates.newer("d" * 40, SHA_A) and not updates.newer("d" * 40, "e" * 40)


def test_tls_trusts_githubs_root_when_the_system_lacks_it(monkeypatch):
    monkeypatch.setattr(updates.ssl, "create_default_context", lambda: updates.ssl.SSLContext(updates.ssl.PROTOCOL_TLS_CLIENT))
    roots = [dict(field[0] for field in cert["subject"]).get("commonName") for cert in updates.tls.__wrapped__().get_ca_certs()]
    assert "USERTrust ECC Certification Authority" in roots
