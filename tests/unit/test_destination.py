from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import pytest

from localdeck.destination import (
    DestinationRegistry,
    InvalidDestination,
    UnknownDestination,
    macos_picker,
)


def test_registry_resolves_only_authorized_id(tmp_path):
    registry = DestinationRegistry(lambda: tmp_path)
    chosen = registry.choose()
    assert chosen is not None
    assert registry.resolve(chosen.id) == tmp_path.resolve()
    with pytest.raises(UnknownDestination):
        registry.resolve(str(tmp_path))


def test_choose_exposes_only_an_opaque_id_and_folder_name(tmp_path):
    chosen = DestinationRegistry(lambda: tmp_path).choose()
    assert chosen is not None
    assert asdict(chosen) == {"id": chosen.id, "name": tmp_path.name}
    assert str(tmp_path) not in chosen.id


def test_choose_returns_none_when_picker_is_cancelled():
    assert DestinationRegistry(lambda: None).choose() is None


def test_choose_rejects_a_file(tmp_path):
    file_path = tmp_path / "song.mp3"
    file_path.touch()
    with pytest.raises(InvalidDestination):
        DestinationRegistry(lambda: file_path).choose()


def test_choose_rejects_a_non_writable_folder(tmp_path, monkeypatch):
    monkeypatch.setattr("localdeck.destination.os.access", lambda path, mode: False)
    with pytest.raises(InvalidDestination):
        DestinationRegistry(lambda: tmp_path).choose()


def test_macos_picker_returns_the_selected_path(monkeypatch):
    result = SimpleNamespace(returncode=0, stdout="/tmp/Music\n")
    monkeypatch.setattr("localdeck.destination.subprocess.run", lambda *args, **kwargs: result)
    assert macos_picker() == Path("/tmp/Music")


def test_macos_picker_returns_none_after_cancellation(monkeypatch):
    result = SimpleNamespace(returncode=1, stdout="")
    monkeypatch.setattr("localdeck.destination.subprocess.run", lambda *args, **kwargs: result)
    assert macos_picker() is None
