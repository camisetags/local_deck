import json
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parents[2]
STATIC = ROOT / "src/localdeck/static"
TOKEN = "e2e-local-token"
SONGS = [
    {"id": "after-dark", "title": "After Dark", "artist": "Mr.Kitty", "duration_seconds": 257},
    {"id": "midnight-city", "title": "Midnight City", "artist": "M83", "duration_seconds": 244},
    {"id": "intro", "title": "Intro", "artist": "The xx", "duration_seconds": 127},
]


@pytest.fixture
def page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        current = browser.new_page(viewport={"width": 1440, "height": 1000})
        current.set_default_timeout(5000)
        yield current
        browser.close()


def index_response():
    path = STATIC / "index.html"
    if not path.exists():
        return HTMLResponse("Interface ausente", status_code=404)
    token = f'<meta name="localdeck-token" content="{TOKEN}">'
    return HTMLResponse(path.read_text().replace("</head>", f"{token}</head>", 1))


def event_payload():
    item = {"song": SONGS[0], "state": "active", "progress": {"percent": 42.5}}
    snapshot = {"id": "job-1", "items": [item], "terminal": False}
    yield f"data: {json.dumps(snapshot)}\n\n"


def create_app(_fake_services):
    app = FastAPI()
    add_routes(app)
    if STATIC.exists():
        app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def add_routes(app):
    app.add_api_route("/", index_response, methods=["GET"])
    app.add_api_route("/api/status", status_response, methods=["GET"])
    app.add_api_route("/api/profiles", profiles_response, methods=["GET"])
    add_mutation_routes(app)


def add_mutation_routes(app):
    app.add_api_route("/api/library/load", library_response, methods=["POST"])
    app.add_api_route("/api/destinations/choose", destination_response, methods=["POST"])
    app.add_api_route("/api/jobs/incremental/preview", preview_response, methods=["POST"])
    add_job_routes(app)


def add_job_routes(app):
    app.add_api_route("/api/jobs/manual", job_response, methods=["POST"])
    app.add_api_route("/api/jobs/incremental", incremental_response, methods=["POST"])
    app.add_api_route("/api/jobs/{job_id}/cancel", job_response, methods=["POST"])
    app.add_api_route("/api/jobs/{job_id}/retry", job_response, methods=["POST"])
    app.add_api_route("/api/jobs/{job_id}/events", events_response, methods=["GET"])


def status_response():
    return {"python": True, "chrome": True, "ffmpeg": True, "library_loaded": False}


def profiles_response():
    return [{"key": "Default", "name": "Perfil principal"}]


def library_response(request: Request):
    return secured(request, {"songs": SONGS})


def destination_response(request: Request):
    return secured(request, {"id": "music", "name": "Músicas"})


def job_response(request: Request):
    return secured(request, {"job_id": "job-1"})


async def incremental_response(request: Request):
    if request.headers.get("x-localdeck-token") != TOKEN:
        return secured(request, {})
    body = await request.json()
    if body.get("confirmed") is not True:
        return JSONResponse({"error": {"message": "Confirmação obrigatória"}}, status_code=422)
    return {"job_id": "job-1"}


def preview_response(request: Request):
    return secured(request, {"count": 2, "ids": ["after-dark", "midnight-city"]})


def events_response(job_id: str):
    del job_id
    return StreamingResponse(event_payload(), media_type="text/event-stream")


def secured(request, payload):
    if request.headers.get("x-localdeck-token") == TOKEN:
        return payload
    return JSONResponse({"detail": "não autorizado"}, status_code=403)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_ready(url):
    for _ in range(50):
        if ready(url):
            return
        time.sleep(0.05)
    raise RuntimeError("Servidor E2E não iniciou")


def ready(url):
    try:
        return httpx.get(f"{url}/api/status").is_success
    except httpx.ConnectError:
        return False


@pytest.fixture
def fake_services():
    return object()


@pytest.fixture
def localdeck_server(fake_services):
    port = free_port()
    server, thread = start_server(fake_services, port)
    url = f"http://127.0.0.1:{port}"
    wait_ready(url)
    yield url
    stop_server(server, thread)


def server_config(fake_services, port):
    app = create_app(fake_services)
    return uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")


def start_server(fake_services, port):
    server = uvicorn.Server(server_config(fake_services, port))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    return server, thread


def stop_server(server, thread):
    server.should_exit = True
    thread.join(timeout=5)
