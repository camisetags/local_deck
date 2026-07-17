from functools import partial
from subprocess import CompletedProcess

import pytest

from localdeck.prerequisites import check_prerequisites, node_supported


def test_reports_missing_ffmpeg():
    status = check_prerequisites(lambda name: "/ok" if name != "ffmpeg" else None)
    assert status.ffmpeg is False
    assert status.chrome is True


def node_result(version, returncode=0):
    return CompletedProcess(["node", "--version"], returncode, version, "")


def node_run(version, *args, **kwargs):
    return node_result(version)


def test_accepts_node_22_or_newer():
    run = partial(node_run, "v22.21.0\n")
    assert node_supported("/opt/homebrew/bin/node", run) is True


@pytest.mark.parametrize("version", ["v21.9.0", "unknown", ""])
def test_rejects_old_or_invalid_node(version):
    run = partial(node_run, version)
    assert node_supported("/opt/homebrew/bin/node", run) is False


def test_rejects_node_execution_failure():
    def fail(*args, **kwargs):
        raise OSError("node indisponível")

    assert node_supported("/missing/node", fail) is False


def test_status_reports_missing_node():
    status = check_prerequisites(lambda name: None if name == "node" else "/ok")
    assert status.node is False
