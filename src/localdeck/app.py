from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from localdeck.api import configure_error_handlers, router
from localdeck.security import LOOPBACK_HOSTS, SESSION_TOKEN, token_meta
from localdeck.services import Services, default_services

STATIC_ROOT = Path(__file__).parent / "static"


def _document(token: str) -> str:
    path = STATIC_ROOT / "index.html"
    html = path.read_text(encoding="utf-8") if path.exists() else "<html><head></head></html>"
    return html.replace("</head>", f"{token_meta(token)}</head>", 1)


def index(request: Request) -> HTMLResponse:
    return HTMLResponse(_document(request.app.state.session_token))


def _configure(app: FastAPI) -> None:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOOPBACK_HOSTS)
    configure_error_handlers(app)
    app.include_router(router)
    app.add_api_route("/", index, response_class=HTMLResponse)
    app.mount("/static", StaticFiles(directory=STATIC_ROOT, check_dir=False), name="static")


def create_app(services: Services | None = None) -> FastAPI:
    app = FastAPI()
    app.state.services, app.state.session_token = services or default_services(), SESSION_TOKEN
    _configure(app)
    return app
