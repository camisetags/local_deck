import asyncio
import errno
import json
from inspect import signature
from pathlib import Path
from threading import Event, Lock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from localdeck.app import create_app
from localdeck.chrome import list_profiles
from localdeck.destination import DestinationView, UnknownDestination
from localdeck.jobs import JOB_ERRORS, JobManager
from localdeck.library import NetworkUnavailable, ProviderAuthChanged, SessionExpired
from localdeck.media import DownloadCanceled, MediaDownloadError
from localdeck.models import ChromeProfile, PrerequisiteStatus, Song
from localdeck.services import RuntimeState, Services

LOCAL_ORIGIN = "http://127.0.0.1:8765"
SONGS = [
    Song("a", "https://example.test/a", "A", "Artist"),
    Song("b", "https://example.test/b", "B", "Artist"),
    Song("c", "https://example.test/c", "C", "Artist"),
]
DISK_ERROR = {
    "code": "disk_full",
    "message": "O destino está sem espaço. Libere espaço e tente novamente.",
}
TRACK_ERROR = {
    "code": "track_unavailable",
    "message": "A faixa não está disponível para baixar.",
}
CORRUPT_PROFILE_STATES = [
    {"profile": []},
    {"profile": {"info_cache": []}},
    {"profile": {"last_active_profiles": {}}},
]


class FakeLibrary:
    def __init__(self) -> None:
        self.result, self.error = SONGS, None

    def fetch(self, _profile):
        if self.error:
            raise self.error
        return self.result


class ConcurrentLibrary:
    def __init__(self):
        self.calls, self.lock = 0, Lock()
        self.started, self.release = Event(), Event()

    def fetch(self, profile):
        with self.lock:
            self.calls += 1
            call = self.calls
        self._wait_first(call)
        return [SONGS[0] if profile.key == "Default" else SONGS[1]]

    def _wait_first(self, call):
        if call != 1:
            return
        self.started.set()
        assert self.release.wait(1)


class FakeDestinations:
    def __init__(self, root: Path) -> None:
        self.root, self.error = root, None

    def choose(self):
        if self.error:
            raise self.error
        return DestinationView("destination", self.root.name)

    def resolve(self, destination_id):
        if destination_id != "destination":
            raise UnknownDestination("sensitive destination detail")
        return self.root


class FakeJobs:
    def __init__(self) -> None:
        self.started, self.canceled, self.retried, self.error = [], [], [], None

    async def start(self, songs, context):
        if self.error:
            raise self.error
        self.started.append(([song.id for song in songs], context))
        return "job-1"

    def cancel(self, job_id):
        self.canceled.append(job_id)

    async def retry_failed(self, job_id):
        self.retried.append(job_id)
        return "job-retry"

    async def events(self, job_id):
        payload = f'{{"id":"{job_id}","items":[{{"error":"secret path"}}],"terminal":true}}'
        yield f"data: {payload}\n\n"

    def snapshot(self, job_id):
        if job_id == "missing":
            raise KeyError("private job detail")
        return None


class NoSpaceDownloader:
    def download(self, *_args):
        raise OSError(errno.ENOSPC, "secret worker path")


class FailingDownloader:
    def __init__(self, error):
        self.error = error

    def download(self, *_args):
        raise self.error


class ApiBlockingDownloader:
    def __init__(self):
        self.calls, self.started = [], Event()

    def download(self, item, _profile, _root, _progress, cancel):
        self.calls.append(item.id)
        self.started.set()
        if not cancel.wait(1):
            raise TimeoutError("cancel was not signaled")
        raise DownloadCanceled("cancelado")


@pytest.fixture
def services(tmp_path):
    profile = ChromeProfile("Default", "Pessoal", tmp_path / "Chrome")
    return Services(
        lambda: (profile,), FakeLibrary(), FakeDestinations(tmp_path), FakeJobs(), ready
    )


@pytest.fixture
def client(services):
    return TestClient(create_app(services), base_url=LOCAL_ORIGIN)


@pytest.fixture
def auth_headers(client):
    return {"Origin": LOCAL_ORIGIN, "X-LocalDeck-Token": client.app.state.session_token}


def ready():
    return PrerequisiteStatus(True, True, True)


def load_library(client, auth_headers):
    return client.post("/api/library/load", headers=auth_headers, json={"profile_key": "Default"})


async def load_profile(client, headers, key):
    return await client.post("/api/library/load", headers=headers, json={"profile_key": key})


async def finish_latest(latest, stale, library):
    try:
        response = await latest
    finally:
        library.release.set()
    return await stale, response


async def finish_api_out_of_order(app, headers, library):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=LOCAL_ORIGIN) as caller:
        stale = asyncio.create_task(load_profile(caller, headers, "Default"))
        assert await asyncio.to_thread(library.started.wait, 1)
        latest = asyncio.create_task(load_profile(caller, headers, "Profile 2"))
        return await finish_latest(latest, stale, library)


def add_alternate_profile(services, tmp_path):
    primary = services.profiles()[0]
    alternate = ChromeProfile("Profile 2", "Outro", tmp_path / "Chrome 2")
    services.profiles = lambda: (primary, alternate)
    return alternate


def write_history(root, ids):
    directory = root / ".localdeck"
    directory.mkdir()
    (directory / "history.json").write_text(json.dumps({"version": 1, "completed": ids}))


def post_incremental(client, headers, body):
    return client.post("/api/jobs/incremental", headers=headers, json=body)


def post_manual(client, headers):
    body = {"destination_id": "destination", "ids": ["a"]}
    return client.post("/api/jobs/manual", headers=headers, json=body)


def error_result(disk, track):
    codes = disk.json()["error"]["code"], track.json()["error"]["code"]
    return codes, "secret" in disk.text + track.text


def job_error(response):
    return response.status_code, response.json()["error"]["code"]


async def pending_api_cancel(services, root):
    downloader = install_blocking_jobs(services)
    services.state = RuntimeState(services.profiles()[0], SONGS)
    job_id = await services.jobs.start(SONGS[:2], services.context(root))
    assert await asyncio.to_thread(downloader.started.wait, 1)
    stream = await subscribed_stream(services.jobs, job_id)
    return downloader, job_id, stream, await pending_event(stream)


def install_blocking_jobs(services):
    downloader = ApiBlockingDownloader()
    services.jobs = JobManager(downloader)
    return downloader


async def subscribed_stream(jobs, job_id):
    stream = jobs.events(job_id)
    await anext(stream)
    return stream


async def pending_event(stream):
    asyncio.get_running_loop().set_debug(True)
    task = asyncio.create_task(anext(stream))
    await asyncio.sleep(0)
    return task


async def post_cancel(caller, headers, job_id):
    request = caller.post(f"/api/jobs/{job_id}/cancel", headers=headers)
    return await asyncio.wait_for(request, 2)


async def post_cancel_twice(app, headers, job_id):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=LOCAL_ORIGIN) as caller:
        first = await post_cancel(caller, headers, job_id)
        second = await post_cancel(caller, headers, job_id)
    return first, second


def assert_api_cancel(responses, event, snapshot, downloader):
    first, second = responses
    payload = json.loads(event.removeprefix("data: ").strip())
    states = [item.state.value for item in snapshot.items]
    result = first.status_code, second.status_code, payload["items"][1]["state"]
    assert result == (200, 200, "canceled")
    assert (states, downloader.calls) == (["canceled", "canceled"], ["a"])


async def cancel_result(services, job_id, update):
    snapshot = services.jobs.wait(job_id)
    event = asyncio.wait_for(update, 1)
    return await asyncio.gather(snapshot, event)


async def disk_failure(services, root):
    services.state = RuntimeState(services.profiles()[0], [SONGS[0]])
    services.jobs = JobManager(NoSpaceDownloader())
    job_id = await services.jobs.start([SONGS[0]], services.context(root))
    return job_id, await services.jobs.wait(job_id)


async def worker_failure(services, root, error):
    services.state = RuntimeState(services.profiles()[0], [SONGS[0]])
    services.jobs = JobManager(FailingDownloader(error))
    job_id = await services.jobs.start([SONGS[0]], services.context(root))
    return job_id, await services.jobs.wait(job_id)


def test_status_reports_prerequisites_and_library_state(client):
    assert client.get("/api/status").json() == {
        "python": True,
        "chrome": True,
        "ffmpeg": True,
        "library_loaded": False,
    }


def test_profiles_never_expose_filesystem_path(client):
    response = client.get("/api/profiles")
    assert response.json() == [{"key": "Default", "name": "Pessoal"}]
    assert "Chrome" not in response.text


def test_profile_error_is_safe_and_status_survives(client, services, tmp_path):
    services.profiles = lambda: list_profiles(tmp_path)
    profiles = client.get("/api/profiles")
    status = client.get("/api/status")
    result = profiles.status_code, profiles.json()["error"]["code"], status.json()["python"]
    assert result == (409, "profile_state_unavailable", True)
    assert str(tmp_path) not in profiles.text


@pytest.mark.parametrize("state", CORRUPT_PROFILE_STATES)
def test_nested_profile_corruption_uses_safe_api_error(client, services, tmp_path, state):
    (tmp_path / "Local State").write_text(json.dumps(state))
    services.profiles = lambda: list_profiles(tmp_path)
    response = client.get("/api/profiles")
    result = response.status_code, response.json()["error"]["code"]
    assert result == (409, "profile_state_unavailable")
    assert str(tmp_path) not in response.text


def test_library_load_updates_state_after_success(client, auth_headers, services):
    response = load_library(client, auth_headers)
    assert response.json()["songs"][1]["id"] == "b"
    assert services.state.profile.key == "Default"
    assert services.state.songs == SONGS


def assert_latest_state(services, alternate):
    assert services.state.profile is alternate
    assert services.state.songs == [SONGS[1]]


@pytest.mark.asyncio
async def test_api_latest_profile_load_wins_out_of_order(client, auth_headers, services, tmp_path):
    alternate = add_alternate_profile(services, tmp_path)
    services.library = ConcurrentLibrary()
    stale, latest = await finish_api_out_of_order(client.app, auth_headers, services.library)
    assert (stale.status_code, latest.status_code) == (200, 200)
    assert (stale.json()["songs"][0]["id"], latest.json()["songs"][0]["id"]) == ("a", "b")
    assert_latest_state(services, alternate)


def test_empty_library_is_reported_as_loaded(client, auth_headers, services):
    services.library.result = []
    load_library(client, auth_headers)
    assert client.get("/api/status").json()["library_loaded"] is True


def test_library_failure_preserves_previous_runtime_state(client, auth_headers, services):
    services.state = RuntimeState(services.profiles()[0], [SONGS[0]])
    services.library.error = SessionExpired("private cookie detail")
    response = load_library(client, auth_headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_expired"
    assert services.state.songs == [SONGS[0]]


def test_provider_error_is_stable_and_redacted(client, auth_headers, services):
    services.library.error = ProviderAuthChanged("secret provider response")
    response = load_library(client, auth_headers)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "provider_auth_changed"
    assert "secret provider response" not in response.text


def test_manual_download_is_default_and_skips_history(client, auth_headers, services):
    services.state = RuntimeState(services.profiles()[0], SONGS)
    write_history(services.destinations.root, ["c"])
    body = {"destination_id": "destination", "ids": ["b", "c"]}
    response = client.post("/api/jobs/manual", headers=auth_headers, json=body)
    assert response.json() == {"job_id": "job-1"}
    assert services.jobs.started[0][0] == ["b"]


def test_empty_manual_starts_no_job(client, auth_headers, services):
    services.state = RuntimeState(services.profiles()[0], SONGS)
    write_history(services.destinations.root, ["b", "c"])
    body = {"destination_id": "destination", "ids": ["b", "c"]}
    response = client.post("/api/jobs/manual", headers=auth_headers, json=body)
    assert response.json() == {"job_id": None}
    assert services.jobs.started == []


def test_incremental_preview_does_not_start_job(client, auth_headers, services):
    services.state = RuntimeState(services.profiles()[0], SONGS)
    body = {"destination_id": "destination"}
    response = client.post("/api/jobs/incremental/preview", headers=auth_headers, json=body)
    assert response.json() == {"count": 3, "ids": ["a", "b", "c"]}
    assert services.jobs.started == []


def test_incremental_preview_requires_loaded_library(client, auth_headers):
    body = {"destination_id": "destination"}
    response = client.post("/api/jobs/incremental/preview", headers=auth_headers, json=body)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "library_not_loaded"


def test_incremental_requires_explicit_confirmation(client, auth_headers, services):
    services.state = RuntimeState(services.profiles()[0], SONGS)
    body = {"destination_id": "destination"}
    rejected = post_incremental(client, auth_headers, body)
    body["confirmed"] = True
    started = post_incremental(client, auth_headers, body)
    assert (rejected.status_code, started.json()) == (422, {"job_id": "job-1"})


def test_empty_incremental_starts_no_job(client, auth_headers, services):
    services.state = RuntimeState(services.profiles()[0], [SONGS[0]])
    write_history(services.destinations.root, ["a"])
    body = {"destination_id": "destination", "confirmed": True}
    response = post_incremental(client, auth_headers, body)
    assert (response.json(), services.jobs.started) == ({"job_id": None}, [])


def test_active_job_rejection_is_stable_for_both_start_endpoints(client, auth_headers, services):
    services.state = RuntimeState(services.profiles()[0], SONGS)
    services.jobs.error = ValueError("private active job detail")
    manual = post_manual(client, auth_headers)
    body = {"destination_id": "destination", "confirmed": True}
    incremental = post_incremental(client, auth_headers, body)
    assert {job_error(r) for r in (manual, incremental)} == {(409, "invalid_job_state")}


def test_cancel_retry_and_events_delegate_to_job_manager(client, auth_headers, services):
    cancel = client.post("/api/jobs/abc/cancel", headers=auth_headers)
    retry = client.post("/api/jobs/abc/retry", headers=auth_headers)
    events = client.get("/api/jobs/abc/events")
    payloads = cancel.json(), retry.json(), services.jobs.canceled, services.jobs.retried
    assert payloads == ({"status": "cancel_requested"}, {"job_id": "job-retry"}, ["abc"], ["abc"])
    assert events.headers["content-type"].startswith("text/event-stream")


@pytest.mark.asyncio
async def test_api_cancel_wakes_sse_on_loop(client, auth_headers, services):
    pending = await pending_api_cancel(services, services.destinations.root)
    downloader, job_id, stream, update = pending
    responses = await post_cancel_twice(client.app, auth_headers, job_id)
    snapshot, event = await cancel_result(services, job_id, update)
    await stream.aclose()
    assert_api_cancel(responses, event, snapshot, downloader)


def test_unknown_event_stream_is_rejected_before_streaming(client):
    response = client.get("/api/jobs/missing/events")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "job_not_found"
    assert "private job detail" not in response.text


def test_event_stream_redacts_job_error_details(client):
    response = client.get("/api/jobs/abc/events")
    payload = json.loads(response.text.removeprefix("data: ").strip())
    assert "secret path" not in response.text
    assert payload["items"][0]["error"] == TRACK_ERROR


@pytest.mark.asyncio
async def test_worker_disk_full_is_stable_in_snapshot_and_sse(client, services, tmp_path):
    job_id, snapshot = await disk_failure(services, tmp_path)
    response = client.get(f"/api/jobs/{job_id}/events")
    payload = json.loads(response.text.removeprefix("data: ").strip())
    assert (snapshot.items[0].error, payload["items"][0]["error"]) == (DISK_ERROR, DISK_ERROR)
    assert "secret worker path" not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error", "code"),
    [
        (SessionExpired("secret"), "session_expired"),
        (ProviderAuthChanged("secret"), "provider_auth_changed"),
        (NetworkUnavailable("secret"), "network_unavailable"),
    ],
)
async def test_provider_error_is_safe_in_sse(client, services, tmp_path, error, code):
    job_id, snapshot = await worker_failure(services, tmp_path, error)
    response = client.get(f"/api/jobs/{job_id}/events")
    payload = json.loads(response.text.removeprefix("data: ").strip())
    expected = JOB_ERRORS[code]
    assert (snapshot.items[0].error, payload["items"][0]["error"]) == (expected, expected)
    assert "secret" not in response.text


def test_absolute_destination_id_is_rejected_without_leak(client, auth_headers, services):
    services.state = RuntimeState(services.profiles()[0], SONGS)
    body = {"destination_id": "/private/tmp/music", "ids": ["a"]}
    response = client.post("/api/jobs/manual", headers=auth_headers, json=body)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "destination_not_authorized"
    assert "sensitive destination detail" not in response.text


def test_domain_io_errors_are_stable_and_redacted(client, auth_headers, services):
    services.destinations.error = OSError(errno.ENOSPC, "secret device path")
    disk = client.post("/api/destinations/choose", headers=auth_headers)
    services.jobs.error = MediaDownloadError("secret extractor path")
    services.state = RuntimeState(services.profiles()[0], SONGS)
    track = post_manual(client, auth_headers)
    assert error_result(disk, track) == (("disk_full", "track_unavailable"), False)


def test_default_composition_is_available_without_external_io():
    app = create_app()
    assert isinstance(app.state.services, Services)


def test_app_factory_has_explicit_service_contract():
    contract = signature(create_app)
    assert contract.parameters["services"].annotation == Services | None
    assert contract.return_annotation is FastAPI
