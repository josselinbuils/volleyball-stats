from volleyball_stats import doctor


def test_fetch_models_tells_the_models_done_of_those_missing(monkeypatch, tmp_path, capsys):
    from volleyball_stats import ball, identity, tools

    monkeypatch.setattr(tools, "fetchable", lambda: False)

    paths = [tmp_path / "a.pt", tmp_path / "b.pt"]
    monkeypatch.setattr(doctor, "model_files", lambda: paths)
    monkeypatch.setattr(ball, "WEIGHTS_PATH", paths[0])
    monkeypatch.setattr(identity, "REID", paths[1])
    monkeypatch.setattr(ball, "load_model", lambda device: paths[0].write_text("x", encoding="utf-8"))
    monkeypatch.setattr(identity, "load_reid", lambda device: paths[1].write_text("x", encoding="utf-8"))

    doctor.fetch_models()

    told = [float(line.split()[1]) for line in capsys.readouterr().out.splitlines() if line.startswith("::progress ")]
    assert told == [0.0, 0.5, 1.0]


def test_fetch_models_fetches_ffmpeg_first_by_its_bytes(monkeypatch, tmp_path, capsys):
    from volleyball_stats import ball, tools

    paths = [tmp_path / "a.pt"]
    monkeypatch.setattr(doctor, "model_files", lambda: paths)
    monkeypatch.setattr(ball, "WEIGHTS_PATH", paths[0])
    monkeypatch.setattr(ball, "load_model", lambda device: paths[0].write_text("x", encoding="utf-8"))
    monkeypatch.setattr(tools, "fetchable", lambda: True)
    monkeypatch.setattr(tools.shutil, "which", lambda name: None)
    monkeypatch.setattr(tools, "fetch", lambda told: [told(0.5), told(1.0)])

    doctor.fetch_models()

    told = [float(line.split()[1]) for line in capsys.readouterr().out.splitlines() if line.startswith("::progress ")]
    assert told == [0.25, 0.5, 0.5, 1.0]


def test_tools_offers_the_download_where_the_app_installs_ffmpeg(monkeypatch, tmp_path):
    from volleyball_stats import git_check, tools

    monkeypatch.setattr(git_check, "ROOT", tmp_path)
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    monkeypatch.setattr(tools, "fetchable", lambda: True)
    found = doctor.tools()
    assert found["status"] == "error"
    # No .git: git is not needed.
    assert (found["missing"], found["fetch"], found["command"]) == (["ffmpeg", "ffprobe"], True, None)

    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(tools, "fetchable", lambda: False)
    found = doctor.tools()
    assert found["missing"] == ["ffmpeg", "ffprobe", "git"] and not found["fetch"] and found["command"]


def test_tools_offers_its_own_ffmpeg_over_another_version(monkeypatch, tmp_path):
    """Another version's scaler gives other pixels: the same match came out a rally apart on two machines."""
    from volleyball_stats import git_check, tools

    monkeypatch.setattr(git_check, "ROOT", tmp_path)
    monkeypatch.setattr(doctor.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(tools.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(tools, "fetchable", lambda: True)
    monkeypatch.setattr(tools, "version", lambda: "6.1.1")
    found = doctor.tools()
    assert (found["status"], found["fetch"], found["version"], found["wanted"], found["command"]) == ("warn", True, "6.1.1", tools.VERSION, None)
    monkeypatch.setattr(tools, "version", lambda: tools.VERSION)
    assert (doctor.tools()["status"], doctor.tools()["fetch"]) == ("ok", False)
    monkeypatch.setattr(tools, "version", lambda: "6.1.1")
    monkeypatch.setattr(tools, "fetchable", lambda: False)
    assert (doctor.tools()["status"], doctor.tools()["fetch"]) == ("ok", False)


def test_memory_judges_the_gigabytes_shown(monkeypatch):
    from volleyball_stats import procs

    # WSL given memory=16GB sees 15.6 GiB: the 16 GB asked are enough.
    monkeypatch.setattr(procs, "total_memory", lambda: 16770785280)
    assert doctor.memory()["status"] == "ok"
    monkeypatch.setattr(procs, "total_memory", lambda: 14 * 2**30)
    assert doctor.memory()["status"] == "warn"
    monkeypatch.setattr(procs, "total_memory", lambda: 10 * 2**30)
    assert doctor.memory()["status"] == "error"


def test_a_closed_warning_stays_closed_until_it_turns_worse(tmp_path):
    found = [{"id": "memory", "status": "warn"}, {"id": "disk", "status": "error"}]
    assert [c["closed"] for c in doctor.closed(tmp_path, found)] == [False, False]

    doctor.close(tmp_path, "memory", "warn")
    doctor.close(tmp_path, "disk", "error")
    assert [c["closed"] for c in doctor.closed(tmp_path, found)] == [True, False]
    assert not doctor.closed(tmp_path, [{"id": "memory", "status": "error"}])[0]["closed"]


def test_under_wsl_the_windows_drive_its_disk_grows_on_limits_the_room(tmp_path, monkeypatch):
    drive = tmp_path / "c"
    drive.mkdir()
    usage = {str(drive): 1e9, str(tmp_path): 500e9}
    monkeypatch.setattr(doctor.shutil, "disk_usage", lambda p: type("U", (), {"free": int(usage.get(str(p), 500e9))})())
    monkeypatch.setattr(doctor, "host_drive", lambda: drive)
    assert doctor.room(tmp_path) == (int(1e9), "C:")
    usage[str(drive)] = 900e9
    assert doctor.room(tmp_path) == (int(500e9), None)
    monkeypatch.setattr(doctor, "host_drive", lambda: None)
    assert doctor.room(tmp_path) == (int(500e9), None)


def test_the_room_a_match_needs_is_the_import_s_smaller_where_it_is_re_encoded(tmp_path, monkeypatch):
    from volleyball_stats import decode

    monkeypatch.setattr(doctor, "room", lambda path: (int(50e9), None))
    monkeypatch.setattr(doctor, "system", lambda: "linux")
    monkeypatch.setattr(decode, "nvenc", lambda codec: True)
    assert doctor.disk(tmp_path)["status"] == "warn" and doctor.disk(tmp_path)["need"] == 30
    monkeypatch.setattr(decode, "nvenc", lambda codec: False)
    assert doctor.disk(tmp_path)["status"] == "error" and doctor.disk(tmp_path)["need"] == 120


def test_the_drive_is_found_by_the_distribution_name(monkeypatch):
    listing = (
        "\r\nHKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Lxss\\{a}\r\n    BasePath    REG_SZ    D:\\wsl\\debian\r\n    DistributionName    REG_SZ    Debian\r\n"
        "\r\nHKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Lxss\\{b}\r\n    BasePath    REG_SZ    \\\\?\\C:\\Users\\Jérôme\\wsl\r\n    DistributionName    REG_SZ    Ubuntu-24.04\r\n"
    )
    monkeypatch.setattr(doctor, "system", lambda: "wsl")
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu-24.04")
    monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": listing})())
    monkeypatch.setattr(doctor.Path, "is_dir", lambda self: True)
    doctor.host_drive.cache_clear()
    try:
        assert doctor.host_drive() == doctor.Path("/mnt/c")
    finally:
        doctor.host_drive.cache_clear()
