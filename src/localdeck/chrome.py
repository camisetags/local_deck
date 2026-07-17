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


def _field(source: dict[str, Any], key: str, expected: type, fallback: Any) -> Any:
    if key not in source:
        return fallback
    value = source[key]
    if not isinstance(value, expected):
        raise ProfileDiscoveryError("O estado de perfis do Chrome contém dados inválidos")
    return value


def _profile_keys(profile_state: dict[str, Any], cache: dict[str, Any]) -> list[str]:
    recent = _field(profile_state, "last_active_profiles", list, [])
    if not all(isinstance(key, str) for key in recent):
        raise ProfileDiscoveryError("O estado de perfis do Chrome contém dados inválidos")
    ordered = list(dict.fromkeys(key for key in recent if key in cache))
    ordered.extend(sorted(key for key in cache if key not in ordered))
    return ordered


def _validate_cache(cache: dict[str, Any]) -> None:
    if not all(isinstance(details, dict) for details in cache.values()):
        raise ProfileDiscoveryError("O estado de perfis do Chrome contém dados inválidos")


def _profiles(keys: list[str], cache: dict[str, Any], root: Path) -> tuple[ChromeProfile, ...]:
    return tuple(_profile(key, cache[key], root) for key in keys)


def list_profiles(chrome_root: Path) -> tuple[ChromeProfile, ...]:
    state = _read_state(chrome_root / "Local State")
    profile_state = _field(state, "profile", dict, {})
    cache = _field(profile_state, "info_cache", dict, {})
    _validate_cache(cache)
    return _profiles(_profile_keys(profile_state, cache), cache, chrome_root)
