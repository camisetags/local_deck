from collections.abc import Callable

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


def classified_error(error: Exception) -> LibraryUnavailable | None:
    message = str(error).lower()
    if any(token in message for token in _AUTH_CHANGED):
        return ProviderAuthChanged("Provider authentication changed")
    if any(token in message for token in _SESSION_EXPIRED):
        return SessionExpired("Chrome session expired")
    return _network_error(message)


def _network_error(message: str) -> NetworkUnavailable | None:
    if any(token in message for token in _NETWORK_DOWN):
        return NetworkUnavailable("Network unavailable")
    return None


def translated_error(error: Exception, fallback: Callable[[str], Exception]) -> Exception:
    return classified_error(error) or fallback("Provider operation unavailable")
