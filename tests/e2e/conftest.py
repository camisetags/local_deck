import asyncio
import json
import socket
import threading
import time
from contextlib import contextmanager
from dataclasses import asdict

import httpx
import pytest
import uvicorn
from playwright.sync_api import sync_playwright

from localdeck.app import create_app
from localdeck.destination import DestinationView, UnknownDestination
from localdeck.models import ChromeProfile, PrerequisiteStatus, Song
from localdeck.services import Services

SONGS = [
    Song(
        "after-dark",
        "https://example.test/after-dark",
        "After Dark",
        "Mr.Kitty",
        duration_seconds=257,
    ),
    Song(
        "midnight-city",
        "https://example.test/midnight-city",
        "Midnight City",
        "M83",
        duration_seconds=244,
    ),
    Song("intro", "https://example.test/intro", "Intro", "The xx", duration_seconds=127),
]


class FakeLibrary:
    def __init__(self):
        self.loaded_profiles = []
        self.delay = 0

    def fetch(self, profile):
        self.loaded_profiles.append(profile.key)
        if self.delay:
            time.sleep(self.delay)
        return SONGS


class FakeDestinations:
    def __init__(self, root):
        self.root = root

    def choose(self):
        return DestinationView("music", "Músicas")

    def resolve(self, destination_id):
        if destination_id != "music":
            raise UnknownDestination("destino desconhecido")
        return self.root


class FakeJobs:
    def __init__(self):
        self.canceled = threading.Event()
        self.release_cancel = threading.Event()
        self.cancel_calls = 0
        self.block_cancel = self.terminal_on_cancel = self.cancel_error = False
        self._init_start_state()
        self._init_retry_state()

    def _init_start_state(self):
        self.start_calls = 0
        self.start_started = threading.Event()
        self.release_start = threading.Event()
        self.block_start = False

    def _init_retry_state(self):
        self.retry_calls = 0
        self.retry_started = threading.Event()
        self.release_retry = threading.Event()
        self.block_retry = self.retry_error = False

    async def start(self, _songs, _context):
        self.start_calls += 1
        self.start_started.set()
        if self.block_start:
            await asyncio.to_thread(self.release_start.wait, 1)
        return "job-1"

    def cancel(self, _job_id):
        self.cancel_calls += 1
        self.canceled.set()
        if self.block_cancel:
            self.release_cancel.wait(timeout=1)
        if self.cancel_error:
            raise ValueError("cancel rejected")

    async def retry_failed(self, _job_id):
        self.retry_calls += 1
        self.retry_started.set()
        if self.block_retry:
            await asyncio.to_thread(self.release_retry.wait, 1)
        return self._retry_result()

    def _retry_result(self):
        if self.retry_error:
            raise ValueError("retry rejected")
        return "job-retry"

    def snapshot(self, job_id):
        if job_id not in {"job-1", "job-retry"}:
            raise KeyError(job_id)
        return None

    async def events(self, job_id):
        yield event_payload(job_id)
        for _ in range(100):
            if self.canceled.is_set():
                yield self.cancel_payload(job_id)
                return
            await asyncio.sleep(0.01)

    def cancel_payload(self, job_id):
        return terminal_event_payload(job_id) if self.terminal_on_cancel else event_payload(job_id)


def event_payload(job_id):
    item = {"song": asdict(SONGS[0]), "state": "active", "progress": {"percent": 42.5}}
    snapshot = {"id": job_id, "items": [item], "terminal": False}
    return f"data: {json.dumps(snapshot)}\n\n"


def terminal_event_payload(job_id):
    item = {"song": asdict(SONGS[0]), "state": "canceled", "progress": None}
    snapshot = {"id": job_id, "items": [item], "terminal": True}
    return f"data: {json.dumps(snapshot)}\n\n"


def browser_page(browser):
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    page.set_default_timeout(5000)
    return page


@pytest.fixture
def page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        try:
            yield browser_page(browser)
        finally:
            browser.close()


def ready_status():
    return PrerequisiteStatus(True, True, True, True)


def write_history(root):
    directory = root / ".localdeck"
    directory.mkdir()
    payload = {"version": 1, "completed": ["intro"]}
    (directory / "history.json").write_text(json.dumps(payload))


@pytest.fixture
def fake_services(tmp_path):
    write_history(tmp_path)
    return fake_service_set(tmp_path, e2e_profiles(tmp_path))


def e2e_profiles(root):
    recent = ChromeProfile("Default", "Perfil principal", root / "Chrome")
    alternate = ChromeProfile("Profile 2", "Perfil alternativo", root / "Chrome 2")
    return recent, alternate


def fake_service_set(root, profiles):
    return Services(
        lambda: profiles, FakeLibrary(), FakeDestinations(root), FakeJobs(), ready_status
    )


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def ready(url):
    try:
        return httpx.get(f"{url}/api/status").is_success
    except httpx.ConnectError:
        return False


def wait_ready(url):
    for _ in range(50):
        if ready(url):
            return
        time.sleep(0.05)
    raise RuntimeError("Servidor E2E não iniciou")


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


def start_endpoint(fake_services, port):
    server, thread = start_server(fake_services, port)
    url = f"http://127.0.0.1:{port}"
    wait_ready(url)
    return server, thread, url


@contextmanager
def running_server(fake_services, port):
    server, thread, url = start_endpoint(fake_services, port)
    try:
        yield url
    finally:
        stop_server(server, thread)


@pytest.fixture
def localdeck_server(fake_services):
    with running_server(fake_services, free_port()) as url:
        yield url
