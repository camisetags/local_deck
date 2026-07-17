import json
from pathlib import Path
from typing import Any

from localdeck.models import ChromeProfile


def _profile(key: str, details: dict[str, Any], root: Path) -> ChromeProfile:
    return ChromeProfile(key=key, name=details.get("name", key), path=root / key)


def list_profiles(chrome_root: Path) -> tuple[ChromeProfile, ...]:
    state = json.loads((chrome_root / "Local State").read_text())
    profile_state = state.get("profile", {})
    cache = profile_state.get("info_cache", {})
    order = profile_state.get("last_active_profiles", []) or ["Default"]
    return tuple(_profile(key, cache[key], chrome_root) for key in order if key in cache)
