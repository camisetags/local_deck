import asyncio
import errno
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from threading import Event
from uuid import uuid4

from localdeck.history import History
from localdeck.identity import read_localdeck_id
from localdeck.media import DownloadCanceled, MediaDownloader
from localdeck.models import ChromeProfile, JobItemState, ProgressEvent, Song
from localdeck.provider_errors import (
    NetworkUnavailable,
    ProviderAuthChanged,
    SessionExpired,
    exception_chain,
)

JOB_ERRORS = {
    "session_expired": {
        "code": "session_expired",
        "message": "Sua sessão expirou. Escolha outro perfil ou entre novamente no YouTube Music.",
    },
    "provider_auth_changed": {
        "code": "provider_auth_changed",
        "message": "O acesso mudou. Escolha outro perfil ou entre novamente no YouTube Music.",
    },
    "network_unavailable": {
        "code": "network_unavailable",
        "message": "A rede está indisponível. Tente novamente.",
    },
    "disk_full": {
        "code": "disk_full",
        "message": "O destino está sem espaço. Libere espaço e tente novamente.",
    },
    "track_unavailable": {
        "code": "track_unavailable",
        "message": "A faixa não está disponível para baixar.",
    },
}
_JOB_ERROR_CODES = {
    SessionExpired: "session_expired",
    ProviderAuthChanged: "provider_auth_changed",
    NetworkUnavailable: "network_unavailable",
}


@dataclass(frozen=True, slots=True)
class DownloadContext:
    profile: ChromeProfile
    root: Path
    history: History


@dataclass(slots=True)
class JobItem:
    song: Song
    state: JobItemState = JobItemState.QUEUED
    progress: ProgressEvent | None = None
    error: dict[str, str] | None = None


@dataclass(frozen=True, slots=True)
class JobSnapshot:
    id: str
    items: tuple[JobItem, ...]
    terminal: bool


@dataclass(slots=True)
class _Job:
    id: str
    context: DownloadContext
    items: list[JobItem]
    cancel: Event
    done: asyncio.Event
    task: asyncio.Task[None] | None = None
    subscribers: set[asyncio.Queue[JobSnapshot]] = field(default_factory=set)


def encode_sse(snapshot: JobSnapshot) -> str:
    payload = json.dumps(asdict(snapshot), ensure_ascii=False)
    return f"data: {payload}\n\n"


def classify_job_error(error: Exception) -> dict[str, str]:
    return JOB_ERRORS[_job_error_code(error)].copy()


def _job_error_code(error: Exception) -> str:
    errors = tuple(exception_chain(error))
    if any(_is_disk_full(item) for item in errors):
        return "disk_full"
    return _provider_error_code(errors)


def _provider_error_code(errors: tuple[Exception, ...]) -> str:
    return next(
        (code for kind, code in _JOB_ERROR_CODES.items() if _has_kind(errors, kind)),
        "track_unavailable",
    )


def _is_disk_full(error: Exception) -> bool:
    return isinstance(error, OSError) and error.errno == errno.ENOSPC


def _has_kind(errors: tuple[Exception, ...], kind: type[Exception]) -> bool:
    return any(isinstance(error, kind) for error in errors)


class JobManager:
    def __init__(self, downloader=None, heartbeat_seconds: float = 15.0) -> None:
        self._downloader = downloader or MediaDownloader()
        self._jobs: dict[str, _Job] = {}
        self._admission = asyncio.Lock()
        self._serial = asyncio.Lock()
        self._heartbeat_seconds = heartbeat_seconds

    async def start(self, songs: list[Song], context: DownloadContext) -> str:
        async with self._admission:
            self._ensure_idle()
            return self._register(self._create_job(songs, context))

    def _ensure_idle(self) -> None:
        if any(not job.done.is_set() for job in self._jobs.values()):
            raise ValueError("já existe um job em andamento")

    def _register(self, job: _Job) -> str:
        self._jobs[job.id] = job
        job.task = asyncio.create_task(self._run(job))
        return job.id

    def _create_job(self, songs, context) -> _Job:
        identifier = uuid4().hex
        items = [JobItem(song) for song in songs]
        return _Job(identifier, context, items, Event(), asyncio.Event())

    def snapshot(self, job_id: str) -> JobSnapshot:
        job = self._jobs[job_id]
        items = tuple(replace(item) for item in job.items)
        return JobSnapshot(job.id, items, job.done.is_set())

    async def wait(self, job_id: str) -> JobSnapshot:
        await self._jobs[job_id].done.wait()
        return self.snapshot(job_id)

    def cancel(self, job_id: str) -> None:
        job = self._jobs[job_id]
        job.cancel.set()
        self._cancel_queued(job)

    def _cancel_queued(self, job: _Job) -> None:
        for item in job.items:
            if item.state is JobItemState.QUEUED:
                item.state = JobItemState.CANCELED
        self._publish(job)

    async def retry_failed(self, job_id: str) -> str:
        job = self._jobs[job_id]
        if not job.done.is_set():
            raise ValueError("o job precisa estar terminado")
        songs = [item.song for item in job.items if item.state is JobItemState.FAILED]
        return await self._retry(songs, job.context)

    async def _retry(self, songs, context) -> str:
        if not songs:
            raise ValueError("o job terminado não possui falhas")
        return await self.start(songs, context)

    async def _run(self, job: _Job) -> None:
        for item in job.items:
            if job.cancel.is_set():
                break
            await self._run_item(job, item)
        self._finish(job)

    def _finish(self, job: _Job) -> None:
        job.done.set()
        self._publish(job)

    async def _run_item(self, job: _Job, item: JobItem) -> None:
        async with self._serial:
            if job.cancel.is_set():
                return
            self._set_state(job, item, JobItemState.ACTIVE)
            await self._execute(job, item)

    async def _execute(self, job: _Job, item: JobItem) -> None:
        try:
            path = await self._download_item(job, item)
        except Exception as error:
            self._handle_error(job, item, error)
        else:
            self._finish_published(job, item, path)

    async def _download_item(self, job: _Job, item: JobItem) -> Path:
        callback = self._progress_callback(job, item)
        return await asyncio.to_thread(self._download, job, item, callback)

    def _finish_published(self, job: _Job, item: JobItem, path: Path) -> None:
        try:
            self._success(job, item, path)
        except Exception as error:
            self._fail(job, item, error)

    def _progress_callback(self, job: _Job, item: JobItem) -> Callable:
        loop = asyncio.get_running_loop()
        return lambda event: loop.call_soon_threadsafe(self._progress, job, item, event)

    def _progress(self, job: _Job, item: JobItem, event: ProgressEvent) -> None:
        if item.state is not JobItemState.ACTIVE:
            return
        item.progress = event
        self._publish(job)

    def _download(self, job: _Job, item: JobItem, callback) -> Path:
        context = job.context
        return self._downloader.download(
            item.song, context.profile, context.root, callback, job.cancel
        )

    def _success(self, job: _Job, item: JobItem, path: Path) -> None:
        self._complete(job, item, path)

    def _handle_error(self, job: _Job, item: JobItem, error: Exception) -> None:
        canceled = any(isinstance(item, DownloadCanceled) for item in exception_chain(error))
        if job.cancel.is_set() or canceled:
            self._set_state(job, item, JobItemState.CANCELED)
            return
        self._fail(job, item, error)

    def _complete(self, job: _Job, item: JobItem, path: Path) -> None:
        try:
            job.context.history.record(item.song.id)
        except OSError:
            if not _matches_output(path, job.context.root, item.song.id):
                raise
        self._set_state(job, item, JobItemState.COMPLETED)

    def _fail(self, job: _Job, item: JobItem, error: Exception) -> None:
        item.error = classify_job_error(error)
        self._set_state(job, item, JobItemState.FAILED)

    def _set_state(self, job: _Job, item: JobItem, state: JobItemState) -> None:
        item.state = state
        self._publish(job)

    def _publish(self, job: _Job) -> None:
        snapshot = self.snapshot(job.id)
        for queue in tuple(job.subscribers):
            queue.put_nowait(snapshot)

    def _subscribe(self, job: _Job) -> asyncio.Queue[JobSnapshot]:
        queue: asyncio.Queue[JobSnapshot] = asyncio.Queue()
        job.subscribers.add(queue)
        return queue

    async def events(self, job_id: str) -> AsyncIterator[str]:
        job, queue = self._job_subscription(job_id)
        try:
            async for event in self._stream(job, queue):
                yield event
        finally:
            job.subscribers.discard(queue)

    def _job_subscription(self, job_id: str):
        job = self._jobs[job_id]
        return job, self._subscribe(job)

    async def _stream(self, job, queue) -> AsyncIterator[str]:
        snapshot = self.snapshot(job.id)
        yield encode_sse(snapshot)
        if snapshot.terminal:
            return
        async for event in self._updates(job, queue):
            yield event

    async def _updates(self, job, queue) -> AsyncIterator[str]:
        while True:
            snapshot = await self._next_snapshot(queue)
            yield ": heartbeat\n\n" if snapshot is None else encode_sse(snapshot)
            if snapshot is not None and snapshot.terminal:
                return

    async def _next_snapshot(self, queue) -> JobSnapshot | None:
        try:
            return await asyncio.wait_for(queue.get(), self._heartbeat_seconds)
        except TimeoutError:
            return None


def _matches_output(path: Path, root: Path, song_id: str) -> bool:
    resolved = _resolved_output(path)
    if resolved is None or path.is_symlink():
        return False
    return resolved.parent == root.resolve() and read_localdeck_id(resolved) == song_id


def _resolved_output(path: Path) -> Path | None:
    try:
        return path.resolve(strict=True)
    except OSError:
        return None
