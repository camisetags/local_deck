from hmac import compare_digest
from secrets import token_urlsafe
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

LOOPBACK_HOSTS = ["127.0.0.1", "localhost"]
SESSION_TOKEN = token_urlsafe(32)


def _local_origin(origin: str) -> bool:
    parsed = urlsplit(origin)
    host_ok = parsed.hostname in LOOPBACK_HOSTS
    clean = not parsed.username and not parsed.password and not parsed.path.strip("/")
    return parsed.scheme == "http" and host_ok and clean and not parsed.query


def validate_mutation(request: Request, token: str) -> None:
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    origin = request.headers.get("origin", "")
    supplied = request.headers.get("x-localdeck-token", "")
    if not _local_origin(origin) or not compare_digest(supplied, token):
        raise HTTPException(403, "ação local não autorizada")


def authorize(request: Request) -> None:
    validate_mutation(request, request.app.state.session_token)


def token_meta(token: str) -> str:
    return f'<meta name="localdeck-token" content="{token}">'
