import json
from pathlib import Path

import pytest

from localdeck.chrome import ProfileDiscoveryError, list_profiles

CORRUPT_STATES = [
    {"profile": []},
    {"profile": {"info_cache": []}},
    {"profile": {"last_active_profiles": {}}},
    {"profile": {"last_active_profiles": [1]}},
    {"profile": {"info_cache": {"Default": []}}},
]
MISSING_STATES = [{}, {"profile": {}}]


@pytest.fixture
def chrome_root(tmp_path: Path) -> Path:
    fixture = Path("tests/fixtures/chrome_local_state.json").read_text()
    (tmp_path / "Local State").write_text(fixture)
    return tmp_path


def test_profiles_follow_last_active_order(chrome_root: Path) -> None:
    profiles = list_profiles(chrome_root)
    assert [item.key for item in profiles] == ["Profile 2", "Default", "Profile 7"]
    assert profiles[0].name == "Música"
    assert profiles[0].path == chrome_root / "Profile 2"


def test_profiles_fall_back_to_default(tmp_path: Path) -> None:
    state = {"profile": {"info_cache": {"Default": {"name": "Principal"}}}}
    (tmp_path / "Local State").write_text(json.dumps(state))
    assert [item.key for item in list_profiles(tmp_path)] == ["Default"]


@pytest.mark.parametrize("state", MISSING_STATES)
def test_missing_nested_fields_use_empty_fallback(tmp_path: Path, state: dict) -> None:
    (tmp_path / "Local State").write_text(json.dumps(state))
    assert list_profiles(tmp_path) == ()


def test_profiles_deduplicate_recent_and_sort_remaining(tmp_path: Path) -> None:
    cache = {"Profile 9": {}, "Default": {}, "Profile 3": {}}
    state = {"profile": {"info_cache": cache, "last_active_profiles": ["Profile 9", "Profile 9"]}}
    (tmp_path / "Local State").write_text(json.dumps(state))
    assert [item.key for item in list_profiles(tmp_path)] == ["Profile 9", "Default", "Profile 3"]


@pytest.mark.parametrize("content", [None, "not-json"])
def test_invalid_local_state_raises_safe_domain_error(tmp_path: Path, content: str | None) -> None:
    if content is not None:
        (tmp_path / "Local State").write_text(content)
    with pytest.raises(ProfileDiscoveryError) as caught:
        list_profiles(tmp_path)
    assert str(tmp_path) not in str(caught.value)


@pytest.mark.parametrize("state", CORRUPT_STATES)
def test_nested_corruption_raises_safe_domain_error(tmp_path: Path, state: dict) -> None:
    (tmp_path / "Local State").write_text(json.dumps(state))
    with pytest.raises(ProfileDiscoveryError) as caught:
        list_profiles(tmp_path)
    assert str(tmp_path) not in str(caught.value)


def _record_reads(original, reads):
    def read(path, *args, **kwargs):
        reads.append(path.name)
        return original(path, *args, **kwargs)

    return read


def test_profile_discovery_reads_only_local_state(chrome_root: Path, monkeypatch) -> None:
    reads = []
    original = Path.read_text
    monkeypatch.setattr(Path, "read_text", _record_reads(original, reads))
    list_profiles(chrome_root)
    assert reads == ["Local State"]
