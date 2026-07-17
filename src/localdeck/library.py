from collections.abc import Callable
from typing import Any, Protocol

from yt_dlp import YoutubeDL

from localdeck.models import ChromeProfile, Song

LIKED_MUSIC_URL = "https://music.youtube.com/playlist?list=LM"
_AUTH_CHANGED = ("po token", "visitor data", "authentication token", "authentication requirements", "oauth")
_SESSION_EXPIRED = ("sign in", "login", "cookie", "session", "not authenticated")
_NETWORK_DOWN = ("network", "timed out", "timeout", "unable to download", "http error 5", "dns")


class LibraryUnavailable(RuntimeError):
    pass


class SessionExpired(LibraryUnavailable):
    pass


class ProviderAuthChanged(LibraryUnavailable):
    pass


class NetworkUnavailable(LibraryUnavailable):
    pass


class MusicLibrary(Protocol):
    def fetch(self, profile: ChromeProfile) -> list[Song]: ...


def _list_options(profile: ChromeProfile) -> dict[str, Any]:
    return {
        "cookiesfrombrowser": ("chrome", str(profile.path), None, None),
        "extract_flat": True, "quiet": True, "ignoreerrors": True,
    }


def _first(item: dict[str, Any], keys: tuple[str, ...], default: Any) -> Any:
    return next((item[key] for key in keys if item.get(key)), default)


def _identity(item: dict[str, Any]) -> tuple[str, str]:
    song_id = str(item.get("id", ""))
    fallback = f"https://music.youtube.com/watch?v={song_id}"
    return song_id, str(_first(item, ("webpage_url", "url"), fallback))


def _display(item: dict[str, Any]) -> tuple[str, str]:
    title = str(_first(item, ("track", "title"), "Unknown title"))
    artist = str(_first(item, ("artist", "uploader", "channel"), "Unknown artist"))
    return title, artist


def _duration(item: dict[str, Any]) -> int | None:
    value = item.get("duration")
    return int(value) if value is not None else None


def _details(item: dict[str, Any]) -> tuple[str | None, str | None, int | None]:
    return item.get("album"), item.get("thumbnail"), _duration(item)


def map_song(item: dict[str, Any]) -> Song:
    return Song(*_identity(item), *_display(item), *_details(item))


def _error_type(error: Exception) -> type[LibraryUnavailable]:
    message = str(error).lower()
    if any(token in message for token in _AUTH_CHANGED):
        return ProviderAuthChanged
    if any(token in message for token in _SESSION_EXPIRED):
        return SessionExpired
    return NetworkUnavailable if any(token in message for token in _NETWORK_DOWN) else LibraryUnavailable


def _translated(error: Exception) -> LibraryUnavailable:
    messages = {ProviderAuthChanged: "Provider authentication changed",
                SessionExpired: "Chrome session expired", NetworkUnavailable: "Network unavailable"}
    error_type = _error_type(error)
    return error_type(messages.get(error_type, "Music library unavailable"))


class YtDlpLibrary:
    def __init__(self, factory: Callable[..., Any] = YoutubeDL) -> None:
        self._factory = factory

    def fetch(self, profile: ChromeProfile) -> list[Song]:
        try:
            with self._factory(_list_options(profile)) as ydl:
                info = ydl.extract_info(LIKED_MUSIC_URL, download=False)
            return [map_song(item) for item in info.get("entries", []) if item]
        except Exception as error:
            raise _translated(error) from None
