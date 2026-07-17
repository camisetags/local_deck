import json
import os
from pathlib import Path

import pytest

from localdeck.history import History
from localdeck.models import Song
from localdeck.selection import incremental_candidates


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


def test_replace_failure_recovers_new_id_after_restart(tmp_path, monkeypatch):
    history = History(tmp_path)
    history.record("kept")
    _fail_history_replace(monkeypatch)
    history.record("recovered")
    assert History(tmp_path).completed() == {"kept", "recovered"}
    assert any((tmp_path / ".localdeck" / "history-receipts").iterdir())


def test_restart_incremental_skips_id_kept_in_receipt(tmp_path, monkeypatch):
    _fail_history_replace(monkeypatch)
    History(tmp_path).record("recovered")
    songs = [Song("recovered", "url", "Title", "Artist")]
    assert incremental_candidates(songs, History(tmp_path).completed()) == []


def test_history_rejects_receipt_directory_symlink(tmp_path):
    metadata, outside = tmp_path / ".localdeck", tmp_path / "outside"
    _symlink_receipts(metadata, outside)
    with pytest.raises(OSError):
        History(tmp_path).record("song-a")
    assert list(outside.iterdir()) == []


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


def _fail_history_replace(monkeypatch):
    replace = os.replace
    monkeypatch.setattr("localdeck.history.os.replace", _history_replace_failure(replace))


def _history_replace_failure(replace):
    def fail(source, target):
        if Path(target).name == "history.json":
            raise OSError("replace failed")
        return replace(source, target)

    return fail


def _symlink_metadata(root, outside):
    root.mkdir()
    outside.mkdir()
    (root / ".localdeck").symlink_to(outside, target_is_directory=True)


def _symlink_receipts(metadata, outside):
    metadata.mkdir()
    outside.mkdir()
    (metadata / "history-receipts").symlink_to(outside, target_is_directory=True)


def _symlink_history_file(root, outside):
    (root / ".localdeck").mkdir(parents=True)
    outside.write_text('{"version": 1, "completed": ["outside"]}')
    (root / ".localdeck" / "history.json").symlink_to(outside)
