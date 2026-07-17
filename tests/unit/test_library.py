from pathlib import Path

import pytest
from yt_dlp.utils import DownloadError

from localdeck.library import (
    LIKED_MUSIC_URL,
    LibraryUnavailable,
    NetworkUnavailable,
    ProviderAuthChanged,
    SessionExpired,
    YtDlpLibrary,
)
from localdeck.models import ChromeProfile


PROFILE = ChromeProfile("Profile 2", "Música", Path("/chrome/Profile 2"))
ENTRY = {
    "id": "abc",
    "url": "https://youtu.be/abc",
    "track": "Midnight City",
    "artist": "M83",
    "album": "Hurry Up, We're Dreaming",
    "duration": 244,
}
FALLBACK = {
    "id": "xyz",
    "webpage_url": "https://youtu.be/xyz",
    "title": "Song",
    "uploader": "Uploader",
    "thumbnail": "cover.jpg",
}
EXPECTED_OPTIONS = {
    "cookiesfrombrowser": ("chrome", str(PROFILE.path), None, None),
    "extract_flat": True,
    "quiet": True,
    "ignoreerrors": False,
}
EXPECTED_FALLBACK_DISPLAY = ("Song", "Uploader", "cover.jpg")


class FakeYdl:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.options = result, error, None

    def __call__(self, options):
        self.options = options
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def extract_info(self, url, download):
        self.call = (url, download)
        if self.error:
            raise self.error
        return self.result


class SuppressedPlaylistYdl(FakeYdl):
    def extract_info(self, url, download):
        self.call = (url, download)
        if self.options.get("ignoreerrors"):
            return {"entries": [ENTRY, None]}
        raise self.error


def test_library_maps_available_metadata() -> None:
    fake = FakeYdl({"entries": [ENTRY]})
    song = YtDlpLibrary(fake).fetch(PROFILE)[0]
    assert (song.title, song.artist) == ("Midnight City", "M83")
    assert (song.album, song.duration_seconds) == ("Hurry Up, We're Dreaming", 244)


def test_library_uses_liked_music_and_chrome_profile() -> None:
    fake = FakeYdl({"entries": []})
    YtDlpLibrary(fake).fetch(PROFILE)
    assert fake.call == (LIKED_MUSIC_URL, False)
    assert fake.options == EXPECTED_OPTIONS


def test_library_keeps_all_entries_and_skips_null_items() -> None:
    songs = YtDlpLibrary(FakeYdl({"entries": [ENTRY, None, FALLBACK]})).fetch(PROFILE)
    assert [song.id for song in songs] == ["abc", "xyz"]
    assert _song_display(songs[1]) == EXPECTED_FALLBACK_DISPLAY


def _song_display(song):
    return song.title, song.artist, song.thumbnail_url


def test_library_maps_missing_metadata() -> None:
    item = {"id": "empty", "url": "https://youtu.be/empty"}
    song = YtDlpLibrary(FakeYdl({"entries": [item]})).fetch(PROFILE)[0]
    assert (song.title, song.artist, song.album) == ("Unknown title", "Unknown artist", None)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Sign in to confirm your age; cookies expired", SessionExpired),
        ("YouTube requires a PO Token for this client", ProviderAuthChanged),
        ("Provider changed its authentication requirements", ProviderAuthChanged),
        ("Unable to download webpage: timed out", NetworkUnavailable),
        ("HTTP Error 503: Service Unavailable", NetworkUnavailable),
        ("Extractor returned an invalid response", LibraryUnavailable),
    ],
)
def test_library_classifies_failures_without_leaking_details(message, expected) -> None:
    library = YtDlpLibrary(FakeYdl(error=RuntimeError(message)))
    with pytest.raises(expected) as caught:
        library.fetch(PROFILE)
    assert message not in str(caught.value)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Sign in again; cookie expired", SessionExpired),
        ("Provider requires a PO Token", ProviderAuthChanged),
        ("Unable to download webpage: timeout", NetworkUnavailable),
    ],
)
def test_library_does_not_accept_partial_playlist_after_main_failure(message, expected):
    error = DownloadError("playlist failed", (RuntimeError, RuntimeError(message), None))
    with pytest.raises(expected):
        YtDlpLibrary(SuppressedPlaylistYdl(error=error)).fetch(PROFILE)


@pytest.mark.parametrize(
    ("attribute", "message", "expected"),
    [
        ("__cause__", "Sign in again; cookie expired", SessionExpired),
        ("__context__", "Unable to download webpage: timeout", NetworkUnavailable),
    ],
)
def test_library_classifies_linked_failures(attribute, message, expected):
    error = RuntimeError("outer failure")
    setattr(error, attribute, RuntimeError(message))
    with pytest.raises(expected):
        YtDlpLibrary(FakeYdl(error=error)).fetch(PROFILE)
