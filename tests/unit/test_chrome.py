import json
from pathlib import Path

import pytest

from localdeck.chrome import list_profiles


@pytest.fixture
def chrome_root(tmp_path: Path) -> Path:
    fixture = Path("tests/fixtures/chrome_local_state.json").read_text()
    (tmp_path / "Local State").write_text(fixture)
    return tmp_path


def test_profiles_follow_last_active_order(chrome_root: Path) -> None:
    profiles = list_profiles(chrome_root)
    assert [item.key for item in profiles] == ["Profile 2", "Default"]
    assert profiles[0].name == "Música"
    assert profiles[0].path == chrome_root / "Profile 2"


def test_profiles_fall_back_to_default(tmp_path: Path) -> None:
    state = {"profile": {"info_cache": {"Default": {"name": "Principal"}}}}
    (tmp_path / "Local State").write_text(json.dumps(state))
    assert [item.key for item in list_profiles(tmp_path)] == ["Default"]
