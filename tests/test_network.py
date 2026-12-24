import json
import subprocess

import pytest

from volleyball_stats import network
from volleyball_stats.network import mirrored_config, named_here
from volleyball_stats.review_server import same_site


def test_on_until_the_review_closes_unless_asked_for_every_start(tmp_path, monkeypatch):
    monkeypatch.delenv(network.SESSION, raising=False)
    assert not network.shared(tmp_path) and network.bind(tmp_path) == "127.0.0.1"
    network.share(tmp_path, True)
    assert network.shared(tmp_path) and network.bind(tmp_path) == "0.0.0.0"
    # A new start of the app: the switch is not in its environment.
    monkeypatch.delenv(network.SESSION)
    assert not network.shared(tmp_path)
    network.keep(tmp_path, True)
    assert network.shared(tmp_path) and network.always(tmp_path)
    # Off: not at the next starts either.
    network.share(tmp_path, False)
    assert not network.shared(tmp_path) and not network.always(tmp_path)
    monkeypatch.delenv(network.SESSION)
    (tmp_path / network.FILE).write_text("not json", encoding="utf-8")
    assert not network.shared(tmp_path)


def test_hosts_taken_with_and_without_the_network():
    assert named_here("127.0.0.1:8765", 8765, False) and named_here("localhost:8765", 8765, False)
    assert not named_here("192.168.1.20:8765", 8765, False)
    assert named_here("192.168.1.20:8765", 8765, True)
    assert named_here("pc-de-josselin.local:8765", 8765, True)
    # A site rebinding its own domain to this machine names that domain; another port is another server.
    assert not named_here("evil.example.com:8765", 8765, True)
    assert not named_here("192.168.1.20:9000", 8765, True)


def test_other_sites_stay_out_on_the_network():
    lan = {"Host": "192.168.1.20:8765", "Origin": "http://192.168.1.20:8765", "Sec-Fetch-Site": "same-origin"}
    assert same_site(lan, 8765, True) and not same_site(lan, 8765, False)
    assert not same_site({**lan, "Origin": "http://evil.example.com"}, 8765, True)
    assert not same_site({**lan, "Sec-Fetch-Site": "cross-site"}, 8765, True)


def test_wslconfig_set_to_mirrored_keeping_the_rest():
    text = "[wsl2]\r\n# 16 GB\r\nmemory=16GB\r\nnetworkingMode=nat\r\n\r\n[experimental]\r\nautoMemoryReclaim=dropCache\r\n"
    out = mirrored_config(text)
    assert out.count("networkingMode") == 1 and "networkingMode=mirrored\r\n" in out and "memory=16GB\r\n" in out
    assert out.index("networkingMode") < out.index("[experimental]")
    assert mirrored_config("") == "[wsl2]\nnetworkingMode=mirrored\n"
    assert mirrored_config("[experimental]\nx=1\n").endswith("[wsl2]\nnetworkingMode=mirrored\n")
    assert mirrored_config(out) == out
    assert mirrored_config("[wsl2]\nmemory=16GB\n\n[experimental]\nx=1\n") == "[wsl2]\nmemory=16GB\nnetworkingMode=mirrored\n\n[experimental]\nx=1\n"


def test_state_names_the_address_only_where_it_is_reachable(tmp_path, monkeypatch):
    monkeypatch.delenv(network.SESSION, raising=False)
    monkeypatch.setattr(network, "address", lambda: "192.168.1.20")
    monkeypatch.setattr(network, "local_name", lambda: "pc-de-josselin.local")
    monkeypatch.setattr(network, "wsl_mode", lambda: "nat")
    assert network.state(tmp_path, 8765, False) == {"lan": False, "always": False, "url": None, "named": None, "wsl": "nat"}
    monkeypatch.setattr(network, "wsl_mode", lambda: "mirrored")
    assert network.state(tmp_path, 8765, True)["url"] == "http://192.168.1.20:8765/"
    assert network.state(tmp_path, 8765, True)["named"] == "http://pc-de-josselin.local:8765/"
    monkeypatch.setattr(network, "wsl_mode", lambda: None)
    assert json.loads(json.dumps(network.state(tmp_path, 8765, True)))["url"] == "http://192.168.1.20:8765/"


def test_local_name_only_where_something_answers_to_it(tmp_path, monkeypatch):
    monkeypatch.setattr(network.socket, "gethostname", lambda: "PC-de-Josselin")
    monkeypatch.setattr(network, "AVAHI", tmp_path / "socket")
    monkeypatch.setattr(network.sys, "platform", "linux")
    monkeypatch.setattr(network, "in_wsl", lambda: False)
    assert network.local_name() is None
    (tmp_path / "socket").touch()
    assert network.local_name() == "pc-de-josselin.local"
    (tmp_path / "socket").unlink()
    # Under WSL Windows answers.
    monkeypatch.setattr(network, "in_wsl", lambda: True)
    assert network.local_name() == "pc-de-josselin.local"
    monkeypatch.setattr(network.sys, "platform", "darwin")
    monkeypatch.setattr(network.socket, "gethostname", lambda: "MacBook-Air.local")
    assert network.local_name() == "macbook-air.local"
    # A name the network's router gave, or one no address can hold.
    for name in ("mac.home", "pc de josé"):
        monkeypatch.setattr(network.socket, "gethostname", lambda name=name: name)
        assert network.local_name() is None


def test_wsl_set_up_for_the_network_only_once_the_firewall_rule_is_in(tmp_path, monkeypatch):
    config = tmp_path / ".wslconfig"
    config.write_text("[wsl2]\nmemory=16GB\n")
    monkeypatch.setattr(network, "wsl_config", lambda: config)
    code = [1]
    monkeypatch.setattr(network.subprocess, "run", lambda cmd, **_: subprocess.CompletedProcess(cmd, code[0], "", "refused"))
    with pytest.raises(OSError, match="refused"):
        network.configure_windows(8765)
    assert config.read_text() == "[wsl2]\nmemory=16GB\n"
    code[0] = 0
    network.configure_windows(8765)
    assert "networkingMode=mirrored" in config.read_text()
