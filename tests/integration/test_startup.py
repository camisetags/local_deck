import subprocess
import sys
from functools import partial
from pathlib import Path

import pytest

from localdeck import main as startup


PROJECT_ROOT = Path(__file__).parents[2]


class Response:
    def close(self):
        return None


class FakePortPicker:
    def __init__(self):
        self.calls = []

    def __call__(self, port):
        self.calls.append(port)
        if port == 8765:
            raise OSError("busy")
        return 49321


def test_server_config_is_loopback(monkeypatch):
    monkeypatch.setattr(startup, "available_port", lambda: 8765)
    config = startup.server_config()
    assert config.host == "127.0.0.1"
    assert config.port == 8765


def test_uses_free_port_when_preferred_is_busy(monkeypatch):
    picker = FakePortPicker()
    monkeypatch.setattr(startup, "_claimable_port", picker)
    assert startup.available_port() == 49321
    assert picker.calls == [8765, 0]


def test_runtime_requires_venv(monkeypatch):
    monkeypatch.setattr(sys, "prefix", sys.base_prefix)
    with pytest.raises(startup.IsolatedRuntimeRequired):
        startup.require_venv()


def test_browser_opens_only_after_readiness():
    probes = iter([OSError("starting"), Response()])
    probe = partial(_next_probe, probes)
    opened = []
    startup.open_page("http://127.0.0.1:8765", probe, opened.append, lambda _: None)
    assert opened == ["http://127.0.0.1:8765"]


def _next_probe(probes, *_args, **_kwargs):
    result = next(probes)
    if isinstance(result, Exception):
        raise result
    return result


def test_main_starts_uvicorn_on_selected_loopback(monkeypatch):
    config = startup.ServerConfig("127.0.0.1", 49321)
    calls = _capture_main_calls(monkeypatch, config)
    startup.main()
    assert calls == [("browser", config.url), ("server", config.host, config.port)]


def _capture_main_calls(monkeypatch, config):
    calls = []
    monkeypatch.setattr(startup, "require_venv", lambda: None)
    monkeypatch.setattr(startup, "server_config", lambda: config)
    monkeypatch.setattr(startup, "start_browser", lambda url: calls.append(("browser", url)))
    monkeypatch.setattr(startup.uvicorn, "run", partial(_record_server, calls))
    return calls


def _record_server(calls, *_args, **kwargs):
    calls.append(("server", kwargs["host"], kwargs["port"]))


def test_start_command_explains_missing_venv(tmp_path):
    script = tmp_path / "start.command"
    script.write_text((PROJECT_ROOT / "start.command").read_text(), encoding="utf-8")
    result = subprocess.run(["/bin/zsh", script], capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert "python3 -m venv .venv" in result.stdout
    assert ".venv/bin/python -m pip install -e '.[dev]'" in result.stdout


@pytest.mark.parametrize("shell", ["/bin/zsh", "/bin/bash"])
def test_start_command_uses_project_venv(tmp_path, shell):
    script = tmp_path / "start.command"
    script.write_text((PROJECT_ROOT / "start.command").read_text(), encoding="utf-8")
    _write_fake_runtime(tmp_path)
    result = subprocess.run([shell, script], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "-m localdeck.main"


def _write_fake_runtime(root):
    runtime = root / ".venv/bin/python"
    runtime.parent.mkdir(parents=True)
    runtime.write_text('#!/bin/zsh\nprint -r -- "$@"\n', encoding="utf-8")
    runtime.chmod(0o755)
