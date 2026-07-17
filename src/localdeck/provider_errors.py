from collections.abc import Callable

from yt_dlp.utils import DownloadError

_AUTH_CHANGED = (
    "po token",
    "visitor data",
    "authentication token",
    "authentication requirements",
    "oauth",
)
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


def exception_chain(error: Exception):
    pending, seen = [error], set()
    while pending:
        current = pending.pop()
        if _mark_unseen(current, seen):
            pending.extend(_linked_errors(current))
            yield current


def _mark_unseen(error: Exception, seen: set[int]) -> bool:
    marker = id(error)
    if marker in seen:
        return False
    seen.add(marker)
    return True


def _linked_errors(error: Exception) -> list[Exception]:
    linked = [error.__cause__, error.__context__]
    if isinstance(error, DownloadError) and isinstance(error.exc_info, tuple):
        linked.append(error.exc_info[1])
    return [item for item in linked if isinstance(item, Exception)]


def classified_error(error: Exception) -> LibraryUnavailable | None:
    messages = tuple(str(item).lower() for item in exception_chain(error))
    if _contains(messages, _AUTH_CHANGED):
        return ProviderAuthChanged("Provider authentication changed")
    if _contains(messages, _SESSION_EXPIRED):
        return SessionExpired("Chrome session expired")
    return _network_error(messages)


def _contains(messages: tuple[str, ...], tokens: tuple[str, ...]) -> bool:
    return any(token in message for message in messages for token in tokens)


def _network_error(messages: tuple[str, ...]) -> NetworkUnavailable | None:
    if _contains(messages, _NETWORK_DOWN):
        return NetworkUnavailable("Network unavailable")
    return None


def translated_error(error: Exception, fallback: Callable[[str], Exception]) -> Exception:
    return classified_error(error) or fallback("Provider operation unavailable")
