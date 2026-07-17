import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from localdeck.models import PrerequisiteStatus

CHROME_APP = Path("/Applications/Google Chrome.app")


def _node_major(version: str) -> int:
    try:
        return int(version.removeprefix("v").split(".", 1)[0])
    except (AttributeError, TypeError, ValueError):
        return 0


def _node_version(path: str, run) -> str:
    try:
        result = run([path, "--version"], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout if result.returncode == 0 else ""


def node_supported(path: str | None, run=subprocess.run) -> bool:
    return bool(path) and _node_major(_node_version(path, run)) >= 22


def check_prerequisites(which: Callable[[str], str | None]) -> PrerequisiteStatus:
    python_ok = sys.version_info[:2] >= (3, 11)
    chrome_ok = CHROME_APP.exists()
    ffmpeg_ok = which("ffmpeg") is not None
    return PrerequisiteStatus(python_ok, chrome_ok, ffmpeg_ok, node_supported(which("node")))
