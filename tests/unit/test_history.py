import json

import pytest

from localdeck.history import History


def test_missing_history_is_empty_without_creating_files(tmp_path):
    assert History(tmp_path).completed() == set()
    assert not (tmp_path / ".localdeck").exists()


def test_record_creates_destination_specific_history(tmp_path):
    history = History(tmp_path)
    history.record("song-b")
    assert history.completed() == {"song-b"}
    assert (tmp_path / ".localdeck" / "history.json").is_file()


def test_record_is_idempotent_and_sorts_completed_ids(tmp_path):
    history = History(tmp_path)
    for song_id in ("song-b", "song-a", "song-b"):
        history.record(song_id)
    payload = json.loads((tmp_path / ".localdeck" / "history.json").read_text())
    assert payload == {"version": 1, "completed": ["song-a", "song-b"]}


def test_corrupted_history_is_treated_as_empty(tmp_path):
    metadata = tmp_path / ".localdeck"
    metadata.mkdir()
    (metadata / "history.json").write_text("{not-json")
    assert History(tmp_path).completed() == set()


def test_replace_failure_preserves_previous_history(tmp_path, monkeypatch):
    history = History(tmp_path)
    history.record("kept")
    monkeypatch.setattr("localdeck.history.os.replace", _fail_replace)
    with pytest.raises(OSError):
        history.record("lost")
    assert history.completed() == {"kept"}


def test_history_rejects_metadata_symlink_outside_destination(tmp_path):
    root, outside = tmp_path / "music", tmp_path / "outside"
    _symlink_metadata(root, outside)
    with pytest.raises(OSError):
        History(root).record("song-a")
    assert not (outside / "history.json").exists()


def test_history_does_not_read_file_symlink_outside_destination(tmp_path):
    root, outside = tmp_path / "music", tmp_path / "outside.json"
    _symlink_history_file(root, outside)
    assert History(root).completed() == set()


def _fail_replace(source, target):
    raise OSError("replace failed")


def _symlink_metadata(root, outside):
    root.mkdir()
    outside.mkdir()
    (root / ".localdeck").symlink_to(outside, target_is_directory=True)


def _symlink_history_file(root, outside):
    (root / ".localdeck").mkdir(parents=True)
    outside.write_text('{"version": 1, "completed": ["outside"]}')
    (root / ".localdeck" / "history.json").symlink_to(outside)
