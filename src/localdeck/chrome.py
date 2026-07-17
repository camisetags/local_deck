import json
from pathlib import Path
from typing import Any

from localdeck.models import ChromeProfile


class ProfileDiscoveryError(RuntimeError):
    pass


def _profile(key: str, details: dict[str, Any], root: Path) -> ChromeProfile:
    name = details.get("name", key)
    return ChromeProfile(key=key, name=name if isinstance(name, str) else key, path=root / key)


def _parse_state(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ProfileDiscoveryError("O estado de perfis do Chrome não está disponível") from error


def _read_state(path: Path) -> dict[str, Any]:
    state = _parse_state(path)
    if not isinstance(state, dict):
        raise ProfileDiscoveryError("O estado de perfis do Chrome não é válido")
    return state


def _profile_keys(profile_state: dict[str, Any], cache: dict[str, Any]) -> list[str]:
    recent = profile_state.get("last_active_profiles", [])
    recent = recent if isinstance(recent, list) else []
    ordered = list(dict.fromkeys(key for key in recent if isinstance(key, str) and key in cache))
    ordered.extend(sorted(key for key in cache if key not in ordered))
    return ordered


def _details(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _profiles(keys: list[str], cache: dict[str, Any], root: Path) -> tuple[ChromeProfile, ...]:
    return tuple(_profile(key, _details(cache[key]), root) for key in keys)


def list_profiles(chrome_root: Path) -> tuple[ChromeProfile, ...]:
    state = _read_state(chrome_root / "Local State")
    profile_state = state.get("profile", {})
    profile_state = profile_state if isinstance(profile_state, dict) else {}
    cache = profile_state.get("info_cache", {})
    cache = cache if isinstance(cache, dict) else {}
    return _profiles(_profile_keys(profile_state, cache), cache, chrome_root)
