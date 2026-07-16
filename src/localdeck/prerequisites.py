import sys
from collections.abc import Callable
from pathlib import Path

from localdeck.models import PrerequisiteStatus

CHROME_APP = Path("/Applications/Google Chrome.app")


def check_prerequisites(which: Callable[[str], str | None]) -> PrerequisiteStatus:
    python_ok = sys.version_info[:2] >= (3, 11)
    chrome_ok = CHROME_APP.exists()
    return PrerequisiteStatus(python_ok, chrome_ok, which("ffmpeg") is not None)
