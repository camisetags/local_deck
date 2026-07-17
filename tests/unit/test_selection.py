import pytest

from localdeck.models import Song
from localdeck.selection import incremental_candidates, manual_candidates


SONGS = [
    Song("a", "https://youtu.be/a", "A", "Artist"),
    Song("b", "https://youtu.be/b", "B", "Artist"),
    Song("c", "https://youtu.be/c", "C", "Artist"),
]


def test_manual_uses_only_selected_new_songs() -> None:
    result = manual_candidates({"b", "c"}, SONGS, {"c"})
    assert [song.id for song in result] == ["b"]


def test_incremental_returns_only_songs_absent_from_history() -> None:
    result = incremental_candidates(SONGS, {"old", "a"})
    assert [song.id for song in result] == ["b", "c"]


@pytest.mark.parametrize(
    ("ids", "completed"),
    [(set(), set()), ({"a", "b", "c"}, {"a", "b", "c"}), ({"unknown"}, set())],
)
def test_manual_returns_empty_without_eligible_ids(ids: set[str], completed: set[str]) -> None:
    assert manual_candidates(ids, SONGS, completed) == []


def test_incremental_returns_empty_when_every_song_is_completed() -> None:
    assert incremental_candidates(SONGS, {"a", "b", "c"}) == []


def test_both_modes_preserve_library_order() -> None:
    assert [song.id for song in manual_candidates({"c", "a"}, SONGS, set())] == ["a", "c"]
    assert [song.id for song in incremental_candidates(SONGS, {"b"})] == ["a", "c"]
